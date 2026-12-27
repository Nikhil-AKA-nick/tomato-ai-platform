"""Opt-in browser check using real model quota and an isolated synthetic team."""

import os, tempfile, threading, uvicorn
from playwright.sync_api import sync_playwright
from dotenv import load_dotenv

load_dotenv()
os.environ.update(
    ENABLE_EVAL_HOOKS="true", ENABLE_CHAOS_TESTING="true", EMBEDDINGS="on"
)
from gateway import create_app

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as path:
    app = create_app(database_url="sqlite:///" + path + "/lab.db")
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=18947, log_level="error")
    )
    threading.Thread(target=server.run, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        page.goto("http://127.0.0.1:18947")
        passed = []
        for b in page.locator("#checks button").all():
            b.click()
            page.wait_for_function(
                "!document.querySelector('#checks button').disabled", timeout=60000
            )
            status = page.locator("#evidence").inner_text().splitlines()[0]
            print(status.encode("ascii", "replace").decode(), flush=True)
            passed.append("Verified" in status)
        browser.close()
    server.should_exit = True
    assert len(passed) == 6 and all(passed)
