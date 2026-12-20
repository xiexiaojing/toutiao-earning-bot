"""1) 抓小视频列表全文；2) 探任务中心候选 URL。"""
import re
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"


def scroll_all(page, n=25):
    last = 0
    for _ in range(n):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1200)
        h = page.evaluate("document.body.scrollHeight")
        if h == last:
            break
        last = h


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE / "mp_storage.json"),
                              viewport={"width": 1440, "height": 900})
    page = ctx.new_page()

    print("===== 小视频列表全文 =====", flush=True)
    page.goto("https://mp.toutiao.com/profile_v4/xigua/small-video",
              wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(6000)
    scroll_all(page)
    body = page.evaluate("document.body.innerText")
    lines = [x.strip() for x in body.splitlines() if x.strip()]
    start = 0
    for i, l in enumerate(lines):
        if "共" in l and "条内容" in l:
            start = i
            break
    for l in lines[start:]:
        print(l, flush=True)

    print("\n===== 任务中心候选 URL =====", flush=True)
    for path in [
        "/profile_v4/task-center",
        "/profile_v4/task_center",
        "/profile_v4/tasks",
        "/profile_v4/growth/task",
        "/profile_v4/creator-task",
        "/profile_v4/training",
        "/profile_v4/growth/guide",
        "/profile_v4/rights",
    ]:
        try:
            url = "https://mp.toutiao.com" + path
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4500)
            b = page.evaluate("document.body.innerText")
            hit = "任务" in b
            first = " / ".join([x.strip() for x in b.splitlines() if x.strip()][:12])
            print(f"{path} -> url={page.url} 任务={hit} | {first[:220]}", flush=True)
            if hit:
                page.screenshot(path=str(SHOTS / ("tc_" + path.strip("/").replace("/", "_") + ".png")))
        except Exception as ex:
            print(f"{path} -> ERR {str(ex)[:80]}", flush=True)

    browser.close()
print("PROBE2_DONE", flush=True)
