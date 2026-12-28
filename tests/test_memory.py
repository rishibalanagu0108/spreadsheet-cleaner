from base64 import b64encode
from io import BytesIO
import json

import httpx
from openpyxl import load_workbook
import pytest

import memory
from tests.test_cleaner import client, sample


@pytest.fixture
def mcp(monkeypatch, tmp_path):
    monkeypatch.setattr(memory, "DB", tmp_path / "rules.db")
    monkeypatch.setattr(memory, "KEY", "test-only")
    saved = []
    def post(url, **kwargs):
        assert kwargs["headers"]["Authorization"] == "Bearer test-only"
        params = kwargs["json"]["params"]
        if params["name"] == "add_memories":
            args = params["arguments"]
            assert args["infer"] is False
            assert "Acme" not in args["text"]
            saved.append({"memory": args["text"], "event": "ADD"})
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "result": {"content": [{"text": json.dumps({"results": saved})}]}
        })
    monkeypatch.setattr(httpx, "post", post)
    return saved


def approve():
    return client.post("/export", json={
        "file": b64encode(sample()).decode(), "sheet": "Sheet", "source": "Jobs",
        "edits": [{"row": 2, "col": 2, "value": "Interview booked", "remember": True}]
    })


def test_reuse(mcp):
    assert approve().headers["X-Rule-Status"] == "Synced"
    assert approve().headers["X-Rule-Status"] == "Synced"
    assert len(mcp) == 1
    book = load_workbook(BytesIO(sample()))
    book.active.insert_rows(2)
    book.active["B2"] = "interview scheduled"
    output = BytesIO()
    book.save(output)
    edits = client.post("/review?sheet=Sheet&source=Jobs", content=output.getvalue()).json()
    assert edits[0]["after"] == "Interview"
    assert edits[1]["row"] == 3 and edits[1]["after"] == "Interview booked"
    assert edits[1]["reason"] == "RecallDesk rule"
    assert client.post("/review?sheet=Sheet&source=Other", content=sample()).json()[0]["after"] == "Interview"


@pytest.mark.parametrize("failure", ["denied", "offline", "unconfirmed"])
def test_export_and_retry(mcp, monkeypatch, failure):
    original = httpx.post
    def reject(url, **kwargs):
        if failure == "offline":
            raise httpx.ConnectError("Offline")
        text = "Agent permission denied" if failure == "denied" else '{"results":[]}'
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "result": {"isError": failure == "denied", "content": [{"text": text}]}
        })
    monkeypatch.setattr(httpx, "post", reject)
    result = approve()
    assert result.headers["X-Rule-Status"].startswith("Local only")
    assert load_workbook(BytesIO(result.content)).active["B2"].value == "Interview booked"
    assert client.post("/review?sheet=Sheet&source=Jobs", content=sample()).json()[0]["reason"] == "Local rule"
    monkeypatch.setattr(httpx, "post", original)
    for _ in range(2):
        assert client.post("/retry?source=Jobs&sheet=Sheet").json()["status"] == "Synced"
    assert len(mcp) == 1
