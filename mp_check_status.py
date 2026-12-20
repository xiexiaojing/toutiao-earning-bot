"""现查作品管理里最新几条的状态。"""
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"


def first_items(page, url, n=3):
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(6000)
    rows = page.query_selector_all("[class*=feed-card], [class*=item], [class*=card]")
    seen = []
    for r in rows:
        try:
            if not r.is_visible():
                continue
            t = (r.inner_text() or "").strip()
            if len(t) < 12 or len(t) > 400:
                continue
            seen.append(" | ".join(x.strip() for x in t.splitlines() if x.strip()))
            if len(seen) >= n:
                break
        except Exception:
            pass
    return seen


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE / "mp_storage.json"),
                              viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    print("=== 小视频列表 ===", flush=True)
    for s in first_items(page, "https://mp.toutiao.com/profile_v4/xigua/small-video"):
        print(s[:300], flush=True)
    page.screenshot(path=str(SHOTS / "status_now.png"), full_page=False)
    print("SHOT status_now.png", flush=True)
    browser.close()
print("CHECK_DONE", flush=True)
