import socket
from threading import Thread

import uvicorn
from playwright.sync_api import sync_playwright

from app import app
from tests.test_cleaner import sample


def test_review_ui():
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome")
                page = browser.new_page()
                page.set_default_timeout(5000)
                page.goto(f"http://127.0.0.1:{port}")
                page.locator("#file").set_input_files({
                    "name": "test.xlsx", "mimeType": "application/octet-stream", "buffer": sample()
                })
                page.locator("#review").wait_for()
                page.locator("#review").press("Enter")
                check = page.get_by_role("checkbox", name="Apply Status · Row 2")
                check.wait_for()
                assert page.locator(".changed").inner_text() == "Interview"
                check.press("Space")
                assert page.locator("td").nth(4).inner_text() == "interview"
                page.locator("#undo").click()
                assert check.is_checked()
                with page.expect_download() as download:
                    page.locator("#download").click()
                assert download.value.suggested_filename == "test-clean.xlsx"
                for width in [390, 1440]:
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth") == width
                browser.close()
        finally:
            server.should_exit = True
            thread.join(5)
