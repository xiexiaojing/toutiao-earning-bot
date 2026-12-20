"""探查视频发布表单：上传后等「上传成功」，dump 全文、勾选项、按钮、封面区。"""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"; SHOTS.mkdir(exist_ok=True)
FILE = BASE / "media" / "shasha_video.mp4"

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE/"mp_storage.json"), viewport={"width":1440,"height":900})
    page = ctx.new_page()
    page.goto("https://mp.toutiao.com/profile_v4/xigua/upload-video", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    page.query_selector("input[type=file]").set_input_files(str(FILE))
    print("uploading...", flush=True)

    ready = False
    for i in range(120):
        page.wait_for_timeout(5000)
        try:
            if page.query_selector("text=上传成功"):
                ready = True; break
            txt = page.evaluate("document.body.innerText.slice(0,1500)")
            if "上传失败" in txt:
                print("UPLOAD FAILED", flush=True); break
        except Exception:
            pass
        if i % 6 == 5:
            print(f"still waiting {int((i+1)*5)}s", flush=True)
    print("READY" if ready else "NOT READY", flush=True)

    # 关弹窗
    for txt in ["我知道了", "知道了", "关闭"]:
        el = page.query_selector(f'text={txt}')
        if el and el.is_visible():
            el.click(); page.wait_for_timeout(600)
            print("dismiss:", txt, flush=True)
            break

    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1500)
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1500)

    body = page.evaluate("document.body.innerText")
    print("=== FULL BODY ===", flush=True)
    print(body, flush=True)

    print("=== VISIBLE INPUTS ===", flush=True)
    for i, e in enumerate(page.query_selector_all("input")):
        try:
            if not e.is_visible():
                continue
            print(json.dumps({
                "i": i, "type": e.get_attribute("type"),
                "ph": e.get_attribute("placeholder"),
                "cls": (e.get_attribute("class") or "")[:50],
                "val": e.input_value()[:80],
            }, ensure_ascii=False), flush=True)
        except Exception:
            pass

    print("=== ALL CHECKBOX(RADIO) with label text ===", flush=True)
    for i, e in enumerate(page.query_selector_all("input[type=checkbox], input[type=radio]")):
        try:
            print(json.dumps({
                "i": i, "type": e.get_attribute("type"),
                "checked": e.is_checked(), "vis": e.is_visible(),
                "wrap": (e.evaluate("e=>{let p=e.parentElement; for(let k=0;k<4&&p;k++){let t=(p.innerText||'').trim(); if(t) return t.slice(0,60); p=p.parentElement;} return '';}")),
            }, ensure_ascii=False), flush=True)
        except Exception as ex:
            print(i, "ERR", str(ex)[:50], flush=True)

    print("=== BUTTONS ===", flush=True)
    seen=set()
    for e in page.query_selector_all("button, [role=button]"):
        try:
            t=(e.inner_text() or "").strip()
            if t and t not in seen and e.is_visible():
                seen.add(t); print(repr(t), flush=True)
        except Exception:
            pass

    # 封面区
    print("=== COVER AREA ===", flush=True)
    for e in page.query_selector_all("text=封面"):
        try:
            if e.is_visible():
                print("cover text:", (e.inner_text() or "")[:50], flush=True)
                break
        except Exception:
            pass
    for i, e in enumerate(page.query_selector_all("input[type=file]")):
        print("file input", i, "visible=", e.is_visible(), flush=True)

    page.screenshot(path=str(SHOTS/"form_full.png"), full_page=True)
    print("FULL SHOT", flush=True)
    browser.close()
print("PROBE3_DONE", flush=True)
