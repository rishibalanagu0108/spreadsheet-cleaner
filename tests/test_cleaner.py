from io import BytesIO
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
import json

from app import app

client = TestClient(app)


def sample():
    book = Workbook()
    book.active.append(["Company", "Status"])
    book.active.append(["Acme", "interview"])
    book.create_sheet("Other").append(["Name"])
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def test_inspect():
    response = client.post("/inspect", content=sample())
    assert response.json()["headers"] == ["Company", "Status"]
    assert response.json()["rows"] == 1
    assert client.post("/inspect?sheet=Other", content=sample()).json()["headers"] == ["Name"]


def test_invalid():
    assert client.post("/inspect", content=b"bad").status_code == 422
    assert client.post("/inspect?sheet=Missing", content=sample()).status_code == 422
    assert client.post("/inspect", content=b"x" * 10485761).status_code == 413


def test_review():
    book = Workbook()
    ws = book.active
    ws.append(["Name", "Status", "Date"])
    ws.append([" Acme ", "interview scheduled", "03/04/2026"])
    ws.append([" Acme ", "interview scheduled", "03/04/2026"])
    output = BytesIO()
    book.save(output)
    edits = client.post("/review?sheet=Sheet", content=output.getvalue()).json()
    assert [edit["after"] for edit in edits] == [
        "Acme", "Interview", ["2026-03-04", "2026-04-03"], "Remove row"
    ]


def export(data, edits):
    return client.post("/export", files={"file": ("test.xlsx", data)},
                       data={"sheet": "Sheet", "edits": json.dumps(edits)})


def test_export_round_trip():
    book = Workbook()
    ws = book.active
    ws.append(["Company", "Status", "Date"])
    ws.append([" Acme ", "interview", "03/04/2026"])
    ws.append([" Acme ", "interview", "03/04/2026"])
    book.create_sheet("Totals")["A1"] = "=COUNTA(Sheet!A:A)"
    output = BytesIO()
    book.save(output)
    data = output.getvalue()
    response = export(data, [{"row": 2, "col": 2, "value": "Interview"}])
    cleaned = load_workbook(BytesIO(response.content))
    assert cleaned.active["A2"].value == " Acme "
    assert cleaned.active["B2"].value == "Interview"
    assert cleaned.active["C2"].value == "03/04/2026"
    assert cleaned.active.max_row == 3
    assert cleaned["Totals"]["A1"].value == "=COUNTA(Sheet!A:A)"
    assert load_workbook(BytesIO(data)).active["B2"].value == "interview"
    assert export(data, [{"row": 3, "col": 0, "value": "Remove row"}]).status_code == 422
    assert export(data, [{"row": 2, "col": 3, "value": "2026-05-04"}]).status_code == 422


def test_explicit_duplicate_and_date():
    book = Workbook()
    book.active.append(["Date"])
    book.active.append(["03/04/2026"])
    book.active.append(["03/04/2026"])
    out = BytesIO()
    book.save(out)
    response = export(out.getvalue(), [{"row": 2, "col": 1, "value": "2026-04-03"},
                                      {"row": 3, "col": 0, "value": "Remove row"}])
    ws = load_workbook(BytesIO(response.content)).active
    assert ws.max_row == 2
    assert ws["A2"].value.isoformat().startswith("2026-04-03")
