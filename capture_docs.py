"""Capture the actual web UI with synthetic inputs and real provider requests."""

from pathlib import Path
import os, threading, tempfile, uvicorn
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()
os.environ.update(ENABLE_EVAL_HOOKS="true", ENABLE_CHAOS_TESTING="true")
from gateway import create_app

out = Path("docs/images")
out.mkdir(exist_ok=True, parents=True)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as path:
    app = create_app(database_url="sqlite:///" + path + "/capture.db")
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=18951, log_level="error")
    )
    threading.Thread(target=server.run, daemon=True).start()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        page = b.new_page(viewport={"width": 1350, "height": 880})
        page.set_default_timeout(35000)
        page.goto("http://127.0.0.1:18951")
        page.wait_for_selector("#providers span")

        def snap(name):
            page.screenshot(path=str(out / (name + ".png")), full_page=True)

        snap("home")
        page.click("#demo")
        page.wait_for_selector("#tour button")
        page.click("nav button:text-is('Governance')")
        page.click("text=Inspect input")
        page.wait_for_function(
            "document.querySelector('#safe').textContent.includes('[PHONE]')"
        )
        snap("privacy")
        page.click("nav button:text-is('Refund agent')")
        page.click("text=Verify order with agent")
        page.click("#result button")
        page.wait_for_selector("#result .tag")
        assert "₹60" in page.locator("#result pre").first.inner_text()
        snap("refund")
        page.click("nav button:text-is('Overview')")
        page.click("text=Refresh")
        page.wait_for_selector(".plot div")
        snap("overview")
        page.click("nav button:text-is('Traces')")
        page.locator("summary").first.click()
        snap("trace")
        b.close()
    server.should_exit = True
