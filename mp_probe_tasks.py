"""探创作中心任务：点左侧「成长指南」「创作训练营」，dump 任务列表。"""
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"


def dump(page, label):
    print(f"===== {label} =====", flush=True)
    print("URL:", page.url, flush=True)
    body = page.evaluate("document.body.innerText")
    print(body[:2500], flush=True)
    page.screenshot(path=str(SHOTS / f"task_{label}.png"), full_page=True)
    print(f"SHOT task_{label}.png", flush=True)


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE / "mp_storage.json"),
                              viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.goto("https://mp.toutiao.com/profile_v4/", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(6000)
    dump(page, "home")

    for label in ["成长指南", "创作训练营", "创作灵感"]:
        page.goto("https://mp.toutiao.com/profile_v4/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(4000)
        hit = False
        for el in page.query_selector_all("div, span, a, li"):
            try:
                if (el.inner_text() or "").strip() == label and el.is_visible():
                    el.click(); hit = True; break
            except Exception:
                pass
        print(f">>> click {label}: {hit}", flush=True)
        page.wait_for_timeout(7000)
        dump(page, label)

    browser.close()
print("TASKPROBE_DONE", flush=True)
