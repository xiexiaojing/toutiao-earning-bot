"""从作品管理左侧栏点「首发激励」，看它落到哪个 URL、页面说什么。"""
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE / "mp_storage.json"),
                              viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.goto("https://mp.toutiao.com/profile_v4/xigua/small-video",
              wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(6000)
    hit = False
    for el in page.query_selector_all("div, span, a, li"):
        try:
            if (el.inner_text() or "").strip() == "首发激励" and el.is_visible():
                el.click()
                hit = True
                break
        except Exception:
            pass
    print("clicked:", hit, flush=True)
    page.wait_for_timeout(8000)
    print("URL:", page.url, flush=True)
    body = page.evaluate("document.body.innerText")
    print("=== BODY ===", flush=True)
    print(body[:4000], flush=True)
    page.screenshot(path=str(SHOTS / "shoufa_page.png"), full_page=True)
    print("SHOT shoufa_page.png", flush=True)
    browser.close()
print("SHOUFA2_DONE", flush=True)
