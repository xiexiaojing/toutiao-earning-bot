"""查「首发激励」页面：链接地址、页面内容、是否有对视频声明首发的入口。"""
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE / "mp_storage.json"),
                              viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.goto("https://mp.toutiao.com/profile_v4/", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    hrefs = []
    for a in page.query_selector_all("a"):
        try:
            t = (a.inner_text() or "").strip()
            if "首发" in t or "激励" in t:
                hrefs.append((t, a.get_attribute("href")))
        except Exception:
            pass
    print("=== 首发相关链接 ===", flush=True)
    for h in hrefs:
        print(h, flush=True)

    if hrefs:
        url = hrefs[0][1]
        if url and url.startswith("/"):
            url = "https://mp.toutiao.com" + url
        print(">>> goto", url, flush=True)
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(7000)
        print("URL:", page.url, flush=True)
        body = page.evaluate("document.body.innerText")
        print("=== BODY ===", flush=True)
        print(body[:3000], flush=True)
        for el in page.query_selector_all("button, [role=button], a"):
            try:
                t = (el.inner_text() or "").strip()
                if t and ("首发" in t or "声明" in t or "申请" in t):
                    print("BTN:", repr(t[:40]), el.evaluate("e=>e.tagName"), flush=True)
            except Exception:
                pass
        page.screenshot(path=str(SHOTS / "shoufa_page.png"), full_page=True)
        print("SHOT shoufa_page.png", flush=True)
    browser.close()
print("SHOUFA_DONE", flush=True)
