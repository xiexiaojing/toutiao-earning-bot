"""在服务器上探查视频发布页：点击侧边栏「视频」看真实 URL 和表单结构。"""
import json, os, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
STORAGE = BASE / "mp_storage.json"
SHOTS = BASE / "shots"
SHOTS.mkdir(exist_ok=True)

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(STORAGE), viewport={"width": 1440, "height": 900})
    page = ctx.new_page()

    print(">>> goto profile_v4", flush=True)
    page.goto("https://mp.toutiao.com/profile_v4/", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    print("URL:", page.url, flush=True)

    # 点击侧边栏「视频」——可能在「创作」下面
    print(">>> click 创作 expand", flush=True)
    for txt in ["创作"]:
        el = page.query_selector(f'text={txt}')
        if el and el.is_visible():
            el.click()
            page.wait_for_timeout(1000)

    print(">>> click 视频", flush=True)
    # 找侧边栏里精确是「视频」的链接
    clicked = False
    for el in page.query_selector_all("a, div, span, li"):
        try:
            t = el.inner_text().strip()
            if t == "视频" and el.is_visible():
                el.click()
                clicked = True
                print("clicked 视频", flush=True)
                break
        except:
            pass
    if not clicked:
        print("NOT FOUND 视频", flush=True)

    page.wait_for_timeout(6000)
    url = page.url
    print("AFTER CLICK URL:", url, flush=True)
    print("TITLE:", page.title(), flush=True)

    body = page.evaluate("document.body.innerText.slice(0,3000)")
    print("BODY:", json.dumps(body[:1500], ensure_ascii=False), flush=True)

    # 找 textarea / input / contenteditable
    for sel in ["textarea", "input[type=text]", "[contenteditable=true]", "input[type=file]"]:
        els = page.query_selector_all(sel)
        print(f"--- {sel}: {len(els)} ---", flush=True)
        for i, e in enumerate(els[:5]):
            try:
                print(f"  [{i}] placeholder={e.get_attribute('placeholder')} class={e.get_attribute('class')}", flush=True)
            except:
                pass

    page.screenshot(path=str(SHOTS / "publish_clicked.png"), full_page=False)
    print("SHOT:", SHOTS / "publish_clicked.png", flush=True)

    # 再试直接导航
    for url_try in [
        "https://mp.toutiao.com/profile_v4/xigua/publish",
        "https://mp.toutiao.com/profile_v4/graphic/publish",
    ]:
        print(f">>> direct goto {url_try}", flush=True)
        page.goto(url_try, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(8000)
        print("  URL:", page.url, "TITLE:", page.title(), flush=True)
        b = page.evaluate("document.body.innerText.slice(0,200)")
        print("  BODY:", json.dumps(b, ensure_ascii=False)[:300], flush=True)
        n = len(page.query_selector_all("input, textarea, [contenteditable]"))
        print(f"  inputs={n}", flush=True)
        name = url_try.split("/")[-1]
        page.screenshot(path=str(SHOTS / f"direct_{name}.png"), full_page=False)
        print("  SHOT saved", flush=True)

    browser.close()
print("PROBE2_DONE", flush=True)
