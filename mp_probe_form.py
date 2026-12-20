"""探查视频发布表单下半部分：首发、封面、各类开关。上传后滚动到底部 dump。"""
import json, os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"
SHOTS.mkdir(exist_ok=True)
FILE = BASE / "media" / "shasha_video.mp4"

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE/"mp_storage.json"), viewport={"width":1440,"height":900})
    page = ctx.new_page()
    page.goto("https://mp.toutiao.com/profile_v4/xigua/upload-video", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    page.query_selector("input[type=file]").set_input_files(str(FILE))

    # 等标题输入框
    for _ in range(60):
        page.wait_for_timeout(5000)
        if page.query_selector("textarea[placeholder*='标题'], input[placeholder*='标题']"):
            break
    else:
        sys.exit("form never appeared")
    print("FORM READY", flush=True)

    # 关掉弹窗
    for txt in ["我知道了", "知道了", "关闭"]:
        el = page.query_selector(f'text={txt}')
        if el and el.is_visible():
            el.click(); page.wait_for_timeout(800)
            print("dismissed popup:", txt, flush=True)
            break

    # 滚动到底
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(2000)
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(2000)

    # 完整 body
    body = page.evaluate("document.body.innerText")
    print("=== FULL BODY ===", flush=True)
    print(body, flush=True)

    # 所有 checkbox 及其 caption
    print("=== CHECKBOXES ===", flush=True)
    for i, e in enumerate(page.query_selector_all("input[type=checkbox]")):
        try:
            print(json.dumps({
                "idx": i,
                "value": e.get_attribute("value"),
                "checked": e.is_checked(),
                "visible": e.is_visible(),
                "cls": (e.get_attribute("class") or "")[:60],
                "parent_text": (e.evaluate("e=>e.closest('label')?.innerText || e.parentElement?.innerText || ''") or "")[:80],
            }, ensure_ascii=False), flush=True)
        except Exception as ex:
            print(i, "ERR", str(ex)[:60], flush=True)

    # radio (封面：单图/三图 etc)
    print("=== RADIOS ===", flush=True)
    for i, e in enumerate(page.query_selector_all("input[type=radio]")):
        try:
            print(json.dumps({
                "idx": i, "value": e.get_attribute("value"),
                "checked": e.is_checked(), "visible": e.is_visible(),
                "parent_text": (e.evaluate("e=>e.closest('label')?.innerText || e.parentElement?.innerText || ''") or "")[:80],
            }, ensure_ascii=False), flush=True)
        except Exception:
            pass

    # 所有按钮文本
    print("=== BUTTONS ===", flush=True)
    seen=set()
    for e in page.query_selector_all("button, [role=button]"):
        try:
            t=(e.inner_text() or "").strip()
            if t and t not in seen and e.is_visible():
                seen.add(t); print(repr(t), flush=True)
        except Exception:
            pass

    page.screenshot(path=str(SHOTS/"form_bottom.png"), full_page=True)
    print("BOTTOM SHOT saved", flush=True)

    # 标题/简介输入框
    page.evaluate("window.scrollTo(0,0)")
    page.wait_for_timeout(1000)
    for sel in ["textarea[placeholder*='标题']","input[placeholder*='标题']","textarea[placeholder*='简介']","textarea[placeholder*='描述']","input[placeholder*='简介']"]:
        e = page.query_selector(sel)
        if e:
            print("FOUND", sel, "placeholder=", e.get_attribute("placeholder"), "value=", (e.input_value() if 'input' in sel or 'textarea' in sel else ''), flush=True)
    browser.close()
print("FORM_PROBE_DONE", flush=True)
