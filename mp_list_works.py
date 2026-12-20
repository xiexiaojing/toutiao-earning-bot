"""抓作品管理全量列表（滚动加载），输出标题+时长+发布日期。"""
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"


def scroll_all(page):
    last = 0
    for _ in range(30):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1500)
        h = page.evaluate("document.body.scrollHeight")
        if h == last:
            break
        last = h


def extract(page):
    rows = []
    for card in page.query_selector_all("[class*=feed-card], [class*=card]"):
        try:
            if not card.is_visible():
                continue
            t = (card.inner_text() or "").strip()
            lines = [x.strip() for x in t.splitlines() if x.strip()]
            if len(lines) < 3:
                continue
            rows.append(lines)
        except Exception:
            pass
    return rows


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE / "mp_storage.json"),
                              viewport={"width": 1440, "height": 900})
    page = ctx.new_page()

    for tab, url in [
        ("小视频", "https://mp.toutiao.com/profile_v4/xigua/small-video"),
        ("视频", "https://mp.toutiao.com/profile_v4/xigua/video"),
        ("文章", "https://mp.toutiao.com/profile_v4/graphic/article"),
        ("微头条", "https://mp.toutiao.com/profile_v4/weitoutiao"),
    ]:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(6000)
            scroll_all(page)
            rows = extract(page)
            print(f"===== {tab} ({len(rows)} rows) =====", flush=True)
            seen = set()
            for r in rows:
                key = r[0][:20]
                if key in seen:
                    continue
                seen.add(key)
                print(" | ".join(r)[:220], flush=True)
        except Exception as ex:
            print(f"===== {tab} ERROR: {str(ex)[:100]} =====", flush=True)

    browser.close()
print("LIST_DONE", flush=True)
