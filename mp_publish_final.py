"""头条号视频发布完整流程。
步骤：查首发激励说明 → 上传视频 → 等上传成功 → 填标题 → 传封面 → 作品声明 → 发布 → 验证。
用法:
  ./venv/bin/python mp_publish_final.py --file media/shasha_video.mp4 --cover media/cover.jpg \
      --title "傻人傻福打工人" [--publish]
"""
import argparse, json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
SHOTS = BASE / "shots"; SHOTS.mkdir(exist_ok=True)

def dismiss_popups(page):
    for txt in ["我知道了", "知道了", "关闭"]:
        try:
            el = page.query_selector(f'text={txt}')
            if el and el.is_visible():
                el.click(); page.wait_for_timeout(600)
                return txt
        except Exception:
            pass
    return None

def check_first_publish_program(page):
    print(">>> 查首发激励说明", flush=True)
    page.goto("https://mp.toutiao.com/profile_v4/growth/first-publish", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    print("URL:", page.url, flush=True)
    body = page.evaluate("document.body.innerText")
    print("=== FIRST-PUBLISH PAGE ===", flush=True)
    print(body[:3000], flush=True)
    page.screenshot(path=str(SHOTS/"first_publish_page.png"), full_page=False)
    # 也试侧边栏点击
    page.goto("https://mp.toutiao.com/profile_v4/", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(4000)
    for el in page.query_selector_all("a, div, span, li"):
        try:
            if el.inner_text().strip() == "首发激励" and el.is_visible():
                el.click(); page.wait_for_timeout(5000)
                print("clicked 首发激励 -> URL:", page.url, flush=True)
                b2 = page.evaluate("document.body.innerText")
                print(b2[:3000], flush=True)
                page.screenshot(path=str(SHOTS/"first_publish_clicked.png"), full_page=False)
                break
        except Exception:
            pass

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--cover", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--desc", default="")
    ap.add_argument("--declaration", default="AI生成", help="作品声明选项文本")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--probe-first", action="store_true")
    args = ap.parse_args()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
        ctx = browser.new_context(storage_state=str(BASE/"mp_storage.json"), viewport={"width":1440,"height":900})
        page = ctx.new_page()

        if args.probe_first:
            check_first_publish_program(page)

        print(">>> 打开视频发布页", flush=True)
        page.goto("https://mp.toutiao.com/profile_v4/xigua/upload-video", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(5000)
        fi = page.query_selector("input[type=file]")
        if not fi:
            sys.exit("no file input on upload page")
        print(">>> 上传视频", flush=True)
        fi.set_input_files(str(Path(args.file)))

        ready = False
        for i in range(140):
            page.wait_for_timeout(5000)
            try:
                if page.query_selector("text=上传成功"):
                    ready = True; break
                txt = page.evaluate("document.body.innerText.slice(0,1200)")
                if "上传失败" in txt:
                    print("UPLOAD FAILED", flush=True); break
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
        if not t:
            sys.exit("title input not found")
        t.click()
        t.fill("")
        t.type(args.title, delay=30)
        page.wait_for_timeout(800)
        print(">>> 标题:", t.input_value(), flush=True)

        # 封面：点「上传封面」触发文件选择
        print(">>> 上传封面", flush=True)
        cover_file_input = None
        for el in page.query_selector_all("text=上传封面"):
            try:
                if el.is_visible():
                    el.click(); page.wait_for_timeout(1500)
                    break
            except Exception:
                pass
        # 弹窗后找可见的 file input（可能有多个）
        for i, f in enumerate(page.query_selector_all("input[type=file]")):
            try:
                print(f"  file input [{i}] accept={f.get_attribute('accept')}", flush=True)
                f.set_input_files(str(Path(args.cover)))
                cover_file_input = f
                print(f"  set cover file on input {i}", flush=True)
                page.wait_for_timeout(3000)
                break
            except Exception as ex:
                print(f"  input {i} err: {str(ex)[:80]}", flush=True)
        page.wait_for_timeout(2500)
        dismiss_popups(page)
        page.screenshot(path=str(SHOTS/"after_cover.png"), full_page=False)
        print("  shot after_cover.png", flush=True)

        # 作品声明
        print(">>> 作品声明:", args.declaration, flush=True)
        decl_done = False
        for el in page.query_selector_all("label, span, div"):
            try:
                if el.inner_text().strip() == args.declaration and el.is_visible():
                    # 点最近的 checkbox 容器
                    el.click(); page.wait_for_timeout(600)
                    decl_done = True
                    print("  clicked declaration:", args.declaration, flush=True)
                    break
            except Exception:
                pass
        if not decl_done:
            print("  DECLARATION NOT FOUND", flush=True)

        # 生成图文：不勾

        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1500)
        body = page.evaluate("document.body.innerText")
        print("=== FORM STATE BEFORE PUBLISH ===", flush=True)
        print(body[-1500:], flush=True)
        page.screenshot(path=str(SHOTS/"before_publish_final.png"), full_page=True)

        if not args.publish:
            print("PROBE_ONLY", flush=True)
            browser.close()
            return

        # 点发布
        btn = None
        for el in page.query_selector_all("button, [role=button]"):
            try:
                if el.inner_text().strip() == "发布" and el.is_visible():
                    btn = el; break
            except Exception:
                pass
        if not btn:
            sys.exit("publish button not found")
        print(">>> 点击发布", flush=True)
        btn.click()
        page.wait_for_timeout(8000)
        print("AFTER PUBLISH URL:", page.url, flush=True)
        print("AFTER PUBLISH TITLE:", page.title(), flush=True)
        b = page.evaluate("document.body.innerText")
        print("=== AFTER PUBLISH BODY ===", flush=True)
        print(b[:2500], flush=True)
        page.screenshot(path=str(SHOTS/"after_publish_final.png"), full_page=False)
        print("SHOT after_publish_final.png", flush=True)

        # 等跳转或成功提示
        for i in range(12):
            page.wait_for_timeout(5000)
            u = page.url
            bb = page.evaluate("document.body.innerText")[:600]
            if "publish" not in u or "成功" in bb or "审核" in bb:
                print(f"[{int((i+1)*5)}s] url={u}", flush=True)
                print(bb[:400], flush=True)
                if "审核中" in bb or "发布成功" in bb or "作品管理" in u:
                    break
        page.screenshot(path=str(SHOTS/"publish_result.png"), full_page=False)
        print("SHOT publish_result.png", flush=True)
        browser.close()
    print("PUBLISH_DONE", flush=True)

if __name__ == "__main__":
    main()
