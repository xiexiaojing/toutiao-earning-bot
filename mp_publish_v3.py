"""头条号视频发布 v3：修正封面流程（点「本地上传」tab → 传图 → 等解析 → 下一步）。"""
import argparse, json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"; SHOTS.mkdir(exist_ok=True)

def dismiss_popups(page):
    for txt in ["我知道了", "知道了"]:
        try:
            el = page.query_selector(f'text={txt}')
            if el and el.is_visible():
                el.click(); page.wait_for_timeout(600)
                return txt
        except Exception:
            pass
    return None

def do_cover(page, cover_path: Path):
    print(">>> 封面: 点 上传封面", flush=True)
    clicked = False
    for el in page.query_selector_all("text=上传封面"):
        try:
            if el.is_visible():
                el.click(); clicked = True; page.wait_for_timeout(2000); break
        except Exception:
            pass
    if not clicked:
        print("  上传封面 text not clickable", flush=True)
        return False

    # 等弹窗
    page.wait_for_timeout(1500)
    # 点「本地上传」tab
    tab_clicked = False
    for el in page.query_selector_all("text=本地上传"):
        try:
            if el.is_visible():
                el.click(); tab_clicked = True; page.wait_for_timeout(1500)
                print("  clicked 本地上传 tab", flush=True); break
        except Exception:
            pass
    if not tab_clicked:
        print("  本地上传 tab not found", flush=True)
        return False

    # 用 expect_file_chooser 点上传区域，让浏览器触发原生文件选择
    found = False
    try:
        with page.expect_file_chooser(timeout=12000) as fc_info:
            area = None
            for el in page.query_selector_all("div"):
                try:
                    t = (el.inner_text() or "").strip()
                    if "点击上传" in t and el.is_visible() and len(t) < 160:
                        area = el
                except Exception:
                    pass
            if area:
                area.click()
                print("  clicked upload area", flush=True)
        chooser = fc_info.value
        chooser.set_files(str(cover_path))
        found = True
        print("  cover file chosen via filechooser", flush=True)
    except Exception as ex:
        print("  filechooser failed:", str(ex)[:120], flush=True)

    # 兜底：直接找 accept 含 image 的 hidden input
    if not found:
        for i, f in enumerate(page.query_selector_all("input[type=file]")):
            try:
                accept = f.get_attribute("accept") or ""
                if "image" in accept:
                    f.set_input_files(str(cover_path))
                    found = True
                    print(f"  fallback: set cover on image input {i}", flush=True)
                    break
            except Exception as ex:
                print(f"  input {i} err: {str(ex)[:80]}", flush=True)
    if not found:
        return False

    # 等解析完成（「解析中」消失）
    for i in range(40):
        page.wait_for_timeout(1500)
        txt = page.evaluate("document.body.innerText")
        if "解析中" not in txt:
            print(f"  解析完成 ({i*1.5:.0f}s)", flush=True)
            break
    else:
        print("  解析超时", flush=True)

    page.wait_for_timeout(1000)
    page.screenshot(path=str(SHOTS/"cover_parsed.png"), full_page=False)

    # 点「下一步」
    for el in page.query_selector_all("button, [role=button], div, span"):
        try:
            t = el.inner_text().strip()
            if t in ("下一步",) and el.is_visible():
                el.click(); page.wait_for_timeout(2500)
                print("  点下一步", flush=True)
                break
        except Exception:
            pass
    # 下一步后可能有「确定」/「完成」
    page.wait_for_timeout(1500)
    for label in ("确定", "完成", "确认"):
        for el in page.query_selector_all("button, [role=button], div, span"):
            try:
                if el.inner_text().strip() == label and el.is_visible():
                    el.click(); page.wait_for_timeout(2000)
                    print("  点", label, flush=True)
                    break
            except Exception:
                pass
    # 「完成后无法继续编辑，是否确定完成？」二次确认
    page.wait_for_timeout(1000)
    for el in page.query_selector_all("button, [role=button], div, span"):
        try:
            if el.inner_text().strip() == "确定" and el.is_visible():
                el.click(); page.wait_for_timeout(2000)
                print("  二次确认 确定", flush=True)
                break
        except Exception:
            pass
    page.wait_for_timeout(2000)
    # 强制关闭残留弹窗/遮罩
    dismiss_popups(page)
    # 检查遮罩是否还在，如果在就点关闭按钮
    for _ in range(3):
        mask = page.query_selector(".Dialog-container .mask, .Dialog-container")
        if mask and mask.is_visible():
            # 点弹窗的 X 关闭
            for el in page.query_selector_all(".Dialog-container [class*=close], .Dialog-container svg, .Dialog-container .byte-icon-close"):
                try:
                    if el.is_visible():
                        el.click(); page.wait_for_timeout(1500)
                        print("  forced close dialog", flush=True)
                        break
                except Exception:
                    pass
            # 或者按 Escape
            page.keyboard.press("Escape")
            page.wait_for_timeout(1000)
        else:
            break
    page.wait_for_timeout(1500)
    # 再检查一次是否有弹窗残留
    mask = page.query_selector(".Dialog-container")
    if mask and mask.is_visible():
        print("  WARNING: dialog still present", flush=True)
    page.screenshot(path=str(SHOTS/"after_cover_step.png"), full_page=False)
    return True

def do_publish(page, title, cover_path, declaration, do_it):
    print(">>> 打开视频发布页", flush=True)
    page.goto("https://mp.toutiao.com/profile_v4/xigua/upload-video", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    fi = page.query_selector("input[type=file]")
    if not fi:
        sys.exit("no file input")
    fi.set_input_files(str(BASE/"media"/"shasha_video.mp4"))
    print(">>> 上传中...", flush=True)

    ready = False
    for i in range(140):
        page.wait_for_timeout(5000)
        try:
            if page.query_selector("text=上传成功"):
                ready = True; break
            if "上传失败" in page.evaluate("document.body.innerText.slice(0,1200)"):
                sys.exit("UPLOAD FAILED")
        except Exception:
            pass
        if i % 12 == 11:
            print(f"  ... {int((i+1)*5)}s", flush=True)
    if not ready:
        sys.exit("upload not ready")
    print(">>> 上传成功", flush=True)
    dismiss_popups(page)

    # 标题
    t = page.query_selector("input[placeholder*='0～30']")
    if t:
        t.click(); t.fill("")
        t.type(title, delay=30)
        print(">>> 标题:", t.input_value(), flush=True)

    # 封面
    cover_ok = do_cover(page, cover_path)
    print(">>> 封面完成:", cover_ok, flush=True)

    # 作品声明
    for el in page.query_selector_all("label, span, div"):
        try:
            if el.inner_text().strip() == declaration and el.is_visible():
                el.click(); page.wait_for_timeout(600)
                print(">>> 声明:", declaration, flush=True)
                break
        except Exception:
            pass

    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1500)
    body = page.evaluate("document.body.innerText")
    print("=== BODY BEFORE PUBLISH ===", flush=True)
    print(body[-1200:], flush=True)
    page.screenshot(path=str(SHOTS/"v3_before_publish.png"), full_page=True)

    if not do_it:
        print("PROBE_ONLY", flush=True)
        return

    # 发布前强制清理遮罩/弹窗
    for _ in range(5):
        mask = page.query_selector(".Dialog-container")
        if mask and mask.is_visible():
            print("  clearing dialog before publish", flush=True)
            page.keyboard.press("Escape")
            page.wait_for_timeout(1500)
            # 尝试点 X
            for el in page.query_selector_all(".Dialog-container [class*=close]"):
                try:
                    if el.is_visible():
                        el.click(); page.wait_for_timeout(1000)
                except Exception:
                    pass
        else:
            break
    # 用 JS 移除残留遮罩
    page.evaluate("""() => {
        document.querySelectorAll('.Dialog-container .mask, .byte-mask').forEach(e => e.remove());
        return true;
    }""")
    page.wait_for_timeout(500)

    btn = None
    for el in page.query_selector_all("button, [role=button]"):
        try:
            if el.inner_text().strip() == "发布" and el.is_visible():
                btn = el; break
        except Exception:
            pass
    if not btn:
        sys.exit("发布 button not found")
    print(">>> 点发布", flush=True)
    btn.click(force=True)
    page.wait_for_timeout(8000)
    print("URL:", page.url, "TITLE:", page.title(), flush=True)
    print(page.evaluate("document.body.innerText")[:2000], flush=True)
    page.screenshot(path=str(SHOTS/"v3_after_publish.png"), full_page=False)

    for i in range(15):
        page.wait_for_timeout(5000)
        u = page.url
        b = page.evaluate("document.body.innerText")[:800]
        if "审核" in b or "发布成功" in b or "作品管理" in u or "publish" not in u:
            print(f"[{int((i+1)*5)}s] url={u}", flush=True)
            print(b[:500], flush=True)
            break
    page.screenshot(path=str(SHOTS/"v3_result.png"), full_page=False)
    print("RESULT SHOT saved", flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="傻人傻福打工人")
    ap.add_argument("--cover", default=str(BASE/"media"/"cover.jpg"))
    ap.add_argument("--declaration", default="AI生成")
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox","--disable-dev-shm-usage"], headless=True)
        ctx = browser.new_context(storage_state=str(BASE/"mp_storage.json"), viewport={"width":1440,"height":900})
        page = ctx.new_page()
        do_publish(page, args.title, Path(args.cover), args.declaration, args.publish)
        browser.close()
    print("V3_DONE", flush=True)

if __name__ == "__main__":
    main()
