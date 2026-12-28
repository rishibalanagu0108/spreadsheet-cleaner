from io import BytesIO
from fastapi.testclient import TestClient
from openpyxl import Workbook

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
