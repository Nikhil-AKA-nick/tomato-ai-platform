import os, threading, time, uvicorn, tempfile, secrets
from playwright.sync_api import sync_playwright
from gateway import create_app

os.environ["ENABLE_EVAL_HOOKS"] = "true"
os.environ["ADMIN_PASSWORD"] = secrets.token_hex()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as path:
    app = create_app(
        {"groq": ("mock", "mock"), "gemini": ("mock", "mock")},
        database_url="sqlite:///" + path + "/test.db",
    )
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=18942, log_level="error")
    )
    threading.Thread(target=server.run, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("http://127.0.0.1:18942")
        page.wait_for_selector("#samples .passed")
        page.wait_for_selector("#providers span")
        for width in (390, 1200):
            page.set_viewport_size({"width": width, "height": 850})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if os.getenv("CAPTURE_PREVIEW"):
            page.screenshot(path="preview.png", full_page=True)
        page.click("#openLogin")
        page.fill("#password", "TomatoDemo")
        page.click("#signin button")
        page.wait_for_selector("#tour button")
        assert page.locator(".manual").is_visible()
        page.reload()
        page.click("#openLogin")
        page.fill("#password", os.environ["ADMIN_PASSWORD"])
        page.click("#signin button")
        page.click("text=Teams & keys")
        page.click("text=Create team + key")
        page.wait_for_selector("text=Copy this key now")
        page.evaluate(
            "renderAlerts([{id:selected,name:'Demo',spent:8,budget_inr:10,tokens:20,token_budget:20}])"
        )
        assert page.locator(".warning").count() == 2
        assert page.locator(".critical").count() == 1
        page.click(".critical button")
        page.wait_for_selector("#budget_inr")
        page.wait_for_selector(".warning", state="detached")
        for width in (1200, 390):
            page.set_viewport_size({"width": width, "height": 800})
            for i in range(8):
                page.locator("nav button").nth(i).click()
                assert page.locator("#view h1").is_visible()
        page.click("text=Governance")
        page.click("text=Inspect input")
        page.wait_for_function(
            "document.querySelector('#safe').textContent.includes('[PHONE]')"
        )
        page.click("text=provider_health")
        page.wait_for_function(
            "document.querySelector('#answer').textContent.includes('{')"
        )
        assert not errors, errors
        print("Login, creation and all 8 tabs passed at desktop and phone widths")
        browser.close()
    server.should_exit = True
