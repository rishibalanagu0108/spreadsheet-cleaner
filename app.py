from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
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
