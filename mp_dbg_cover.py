"""只调封面：上传视频后打开封面弹窗，dump 本地上传 tab 的 DOM，用 filechooser 方式传图。"""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"; SHOTS.mkdir(exist_ok=True)
COVER = BASE / "media" / "cover.jpg"

with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"], headless=True)
    ctx = browser.new_context(storage_state=str(BASE/"mp_storage.json"), viewport={"width":1440,"height":900})
    page = ctx.new_page()
    page.goto("https://mp.toutiao.com/profile_v4/xigua/upload-video", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    page.query_selector("input[type=file]").set_input_files(str(BASE/"media"/"shasha_video.mp4"))
    for i in range(140):
        page.wait_for_timeout(5000)
        if page.query_selector("text=上传成功"):
            break
    print("UPLOADED", flush=True)

    # 打开封面弹窗
    for el in page.query_selector_all("text=上传封面"):
        if el.is_visible():
            el.click(); break
    page.wait_for_timeout(2500)

    # 点本地上传
    for el in page.query_selector_all("text=本地上传"):
        if el.is_visible():
            el.click(); break
    page.wait_for_timeout(2000)

    # dump 弹窗结构
    print("=== ALL FILE INPUTS IN DOM ===", flush=True)
    for i, f in enumerate(page.query_selector_all("input[type=file]")):
        print(json.dumps({
            "i": i, "accept": f.get_attribute("accept"),
            "visible": f.is_visible(),
            "parent_html": f.evaluate("e => e.outerHTML.slice(0,200)"),
        }, ensure_ascii=False), flush=True)

    print("=== CLICKABLE UPLOAD AREA ===", flush=True)
    for el in page.query_selector_all("div, span"):
        try:
            t = (el.inner_text() or "").strip()
            if "点击上传" in t and el.is_visible():
                print("found:", repr(t[:60]), "tag:", el.evaluate("e=>e.tagName"), flush=True)
                break
        except Exception:
            pass

    # 方法一：filechooser 事件
    print(">>> trying expect_file_chooser on upload area", flush=True)
    try:
        with page.expect_file_chooser(timeout=10000) as fc_info:
            # 点「点击上传或将文件拖入此区域」区域
            area = None
            for el in page.query_selector_all("div"):
                try:
                    t = (el.inner_text() or "").strip()
                    if "点击上传" in t and el.is_visible() and len(t) < 120:
                        area = el
                except Exception:
                    pass
            if area:
                area.click()
                print("  clicked area", flush=True)
            else:
                print("  NO AREA", flush=True)
        chooser = fc_info.value
        chooser.set_files(str(COVER))
        print("  FILE CHOSEN via chooser", flush=True)
    except Exception as ex:
        print("  filechooser failed:", str(ex)[:120], flush=True)

    page.wait_for_timeout(4000)
    txt = page.evaluate("document.body.innerText")
    print("解析中" in txt and "STILL PARSING" or "PARSE OK", flush=True)
    page.screenshot(path=str(SHOTS/"dbg_cover.png"), full_page=False)
    print("SHOT dbg_cover.png", flush=True)
    browser.close()
print("DBG_DONE", flush=True)
