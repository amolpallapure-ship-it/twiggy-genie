"""Optional local browser integration check (requires playwright + chromium)."""
import os
from playwright.sync_api import sync_playwright
base=os.getenv("TEST_URL","http://127.0.0.1:8000")
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM","/usr/bin/chromium"),headless=True,args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1440,"height":900})
    errs=[];page.on("pageerror",lambda e:errs.append(str(e)))
    page.goto(base);page.locator("#demo").click();page.locator("#authDialog").wait_for(state="hidden")
    page.screenshot(path="/tmp/twiggy-home.png")
    page.locator("#message").fill("a vegetarian dinner under 350");page.locator("#send").click()
    page.locator(".approval").wait_for(timeout=30000)
    page.screenshot(path="/tmp/twiggy-cart.png")
    page.locator(".approval .primary").click()
    page.get_by_text("Order placed!",exact=False).wait_for(timeout=30000)
    assert not errs,errs
    page.screenshot(path="/tmp/twiggy-order.png")
    print("PASS: demo login, chat, tool trace, cart preview, confirmation, order placement in Chromium")
    browser.close()
