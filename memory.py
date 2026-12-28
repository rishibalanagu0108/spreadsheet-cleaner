from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from threading import Lock
from urllib.parse import urlsplit

import httpx

LOCK = Lock()
URL = os.getenv("RECALLDESK_MCP_URL", "https://recalldesk-api.duckdns.org/mcp/http")
KEY = os.getenv("RECALLDESK_API_KEY")
DB = Path(os.getenv("CLEANER_DB", "data/rules.db"))


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB)
    db.execute("""CREATE TABLE IF NOT EXISTS rules (
        source TEXT, sheet TEXT, column_name TEXT, original TEXT, replacement TEXT, synced INTEGER,
        PRIMARY KEY (source, sheet, column_name, original))""")
    return db


def call(tool, arguments):
    if not KEY:
        raise RuntimeError("RecallDesk key missing")
    if urlsplit(URL).scheme != "https":
        raise RuntimeError("RecallDesk requires HTTPS")
    response = httpx.post(URL, headers={
        "Authorization": "Bearer " + KEY,
        "Accept": "application/json, text/event-stream"
    }, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": tool, "arguments": arguments}}, timeout=8)
    response.raise_for_status()
    result = response.json()["result"]
    text = result["content"][0]["text"]
    if result.get("isError") or text.startswith("Error"):
        if "permission denied" in text.lower():
            raise PermissionError
        raise RuntimeError("MCP tool failed")
    return json.loads(text)["results"]


def encode(source, sheet, column, original, replacement):
    return "Spreadsheet Cleaner | " + json.dumps(
        [source, sheet, column, original, replacement], ensure_ascii=False, separators=(",", ":"))


def lookup(source, sheet):
    with closing(connect()) as db:
        rows = db.execute("SELECT column_name, original, replacement FROM rules WHERE source=? AND sheet=?",
                          (source, sheet)).fetchall()
    matches = set()
    if KEY:
        try:
            results = call("search_memory", {"query": f"Spreadsheet Cleaner | {source} | {sheet}"})
            matches = {item["memory"] for item in results}
        except (httpx.HTTPError, ValueError, KeyError, TypeError, RuntimeError, PermissionError):
            pass
    return {(col, before): (after, "RecallDesk rule" if encode(source, sheet, col, before, after) in matches
                            else "Local rule") for col, before, after in rows}


def store(source, sheet, rules):
    with LOCK, closing(connect()) as db:
        with db:
            for col, before, after in rules:
                db.execute("""INSERT INTO rules VALUES (?, ?, ?, ?, ?, 0)
                    ON CONFLICT(source,sheet,column_name,original) DO UPDATE SET
                    replacement=excluded.replacement, synced=0
                    WHERE rules.replacement != excluded.replacement""", (source, sheet, col, before, after))
        return sync(db, source, sheet)


def sync(db, source, sheet):
    pending = db.execute("""SELECT column_name, original, replacement FROM rules
        WHERE source=? AND sheet=? AND synced=0""", (source, sheet)).fetchall()
    if not pending:
        return "Synced"
    if not KEY:
        return "Local only - configure a RecallDesk key"
    for col, before, after in pending:
        text = encode(source, sheet, col, before, after)
        try:
            results = call("add_memories", {"text": text, "infer": False})
            if not any(item.get("event") == "ADD" and item.get("memory") == text for item in results):
                return "Local only - memory save unconfirmed"
        except PermissionError:
            return "Local only - write permission denied"
        except (httpx.HTTPError, ValueError, KeyError, TypeError, RuntimeError):
            return "Local only - RecallDesk unavailable"
        with db:
            db.execute("""UPDATE rules SET synced=1 WHERE source=? AND sheet=?
                AND column_name=? AND original=? AND replacement=?""", (source, sheet, col, before, after))
    return "Synced"
