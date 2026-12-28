from datetime import date
from pydantic import Base64Bytes, BaseModel
from io import BytesIO
import re
import sqlite3
import memory
from pathlib import Path
from zipfile import ZipFile

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from openpyxl import load_workbook

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
static = Path(__file__).with_name("static")
app.mount("/static", StaticFiles(directory=static), name="static")
LIMIT = 10 * 1024 * 1024


@app.get("/")
def home():
    return FileResponse(static / "index.html")


async def workbook(request: Request):
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > LIMIT:
            raise HTTPException(413, "Choose a workbook under 10 MB.")
    return parse(data)


def parse(data):
    if len(data) > LIMIT:
        raise HTTPException(413, "Choose a workbook under 10 MB.")
    try:
        with ZipFile(BytesIO(data)) as archive:
            parts = archive.infolist()
            if len(parts) > 500 or sum(p.file_size for p in parts) > 50 * 1024 * 1024:
                raise HTTPException(413, "This workbook expands beyond the supported size.")
            if any(p.filename.startswith(("xl/drawings/", "xl/embeddings/", "xl/externalLinks/",
                                           "xl/pivot", "xl/vba", "xl/activeX/", "xl/charts/"))
                   for p in parts):
                raise HTTPException(422, "Choose a plain workbook without macros, drawings or linked objects.")
            if "xl/workbook.xml" not in archive.namelist():
                raise ValueError
        book = load_workbook(BytesIO(data), rich_text=True)
        if any(ws.merged_cells or ws.tables for ws in book):
            raise HTTPException(422, "Choose a workbook without merged cells or Excel tables.")
        if sum(ws.max_row * ws.max_column for ws in book) > 250000:
            raise HTTPException(413, "Choose a workbook with at most 250,000 cells.")
        return book
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "This file could not be opened. Choose a valid .xlsx workbook.") from exc


def table(book, sheet):
    if sheet not in book.sheetnames:
        raise HTTPException(422, "Choose a worksheet in this workbook.")
    ws = book[sheet]
    headers = [str(c.value or "").strip() for c in ws[1]]
    if not any(headers) or len(set(headers)) != len(headers) or "" in headers:
        raise HTTPException(422, "Row 1 must contain unique, non-empty column names.")
    return ws, headers


@app.post("/inspect")
async def inspect(request: Request, sheet: str = ""):
    book = await workbook(request)
    selected = sheet or book.sheetnames[0]
    ws, headers = table(book, selected)
    return {"sheets": book.sheetnames, "sheet": selected, "headers": headers, "rows": ws.max_row - 1}


def suggestions(ws, headers, rules=None):
    seen = {}
    changes = []
    for row in ws.iter_rows(min_row=2):
        values = tuple((cell.data_type, cell.value) for cell in row)
        if all(cell.value is None for cell in row):
            continue
        if values in seen:
            changes.append(dict(row=row[0].row, col=0, column="Entire row", before="Matches row " + str(seen[values]),
                                after="Remove row", reason="Exact duplicate", kind="duplicate"))
            continue
        seen[values] = row[0].row
        for cell, header in zip(row, headers):
            value = cell.value
            if cell.data_type != "s" or not isinstance(value, str):
                continue
            after = value.strip()
            reason = "Extra spaces"
            kind = "text"
            saved = (rules or {}).get((header, value))
            if saved:
                after, reason = saved
            elif header.casefold() == "status":
                standard = {"interview scheduled": "Interview", "interview": "Interview",
                            "applied": "Applied", "rejected": "Rejected"}
                if after.casefold() in standard:
                    after = standard[after.casefold()]
                    reason = "Standardize status"
            match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", after)
            if not saved and match and "date" in header.casefold():
                a, b, year = map(int, match.groups())
                if 1 <= a <= 12 and 1 <= b <= 12 and a != b and year > 0:
                    after = [date(year, a, b).isoformat(), date(year, b, a).isoformat()]
                    reason = "Choose date order"
                    kind = "date"
            if value != after:
                changes.append(dict(row=cell.row, col=cell.column, column=header, before=value,
                                    after=after, reason=reason, kind=kind))
    return changes


@app.post("/review")
async def review(request: Request, sheet: str, source: str = ""):
    book = await workbook(request)
    ws, headers = table(book, sheet)
    rules = memory.lookup(source.strip(), sheet) if source.strip() else {}
    return suggestions(ws, headers, rules)


class Edit(BaseModel):
    row: int
    col: int
    value: str
    remember: bool = False


class Export(BaseModel):
    file: Base64Bytes
    sheet: str
    edits: list[Edit]
    source: str = ""


@app.post("/export")
def export(payload: Export):
    book = parse(payload.file)
    ws, headers = table(book, payload.sheet)
    source = payload.source.strip()
    rules = memory.lookup(source, payload.sheet) if source else {}
    allowed = {(item["row"], item["col"]): item for item in suggestions(ws, headers, rules)}
    approved = {}
    remove = []
    try:
        for edit in payload.edits:
            position = (edit.row, edit.col)
            item = allowed.pop(position)
            value = edit.value
            if not isinstance(value, str) or not value or len(value) > 32767:
                raise ValueError
            if item["kind"] == "duplicate":
                if value != "Remove row":
                    raise ValueError
                remove.append(item["row"])
            else:
                cell = ws.cell(*position)
                if item["kind"] == "date":
                    if value not in item["after"]:
                        raise ValueError
                    cell.value = date.fromisoformat(value)
                else:
                    cell.value = value
                    cell.data_type = "s"
                    if edit.remember:
                        key = (item["column"], item["before"])
                        if not source or len(value) > 500 or len(item["before"]) > 500:
                            raise ValueError
                        if key in approved and approved[key] != value:
                            raise HTTPException(422, "Choose one replacement per saved rule.")
                        approved[key] = value
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(422, "Review the proposed edits again before export.") from exc
    if remove and any(cell.data_type == "f" for tab in book for row in tab for cell in row):
        raise HTTPException(422, "Skip duplicate removal in workbooks with formulas to preserve references.")
    for row in sorted(remove, reverse=True):
        ws.delete_rows(row)
    output = BytesIO()
    book.save(output)
    status = "No rules selected"
    if approved:
        try:
            status = memory.store(source, payload.sheet, [(col, before, after)
                                  for (col, before), after in approved.items()])
        except (sqlite3.Error, OSError):
            status = "Rules could not be saved"
    return Response(output.getvalue(), headers={"X-Rule-Status": status},
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.post("/retry")
def retry(source: str, sheet: str):
    return {"status": memory.store(source.strip(), sheet, [])}
