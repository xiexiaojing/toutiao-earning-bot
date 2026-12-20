"""头条号视频上传：上传本地视频，等表单出现，dump 全部表单结构。
默认只探查不发布；加 --publish 才点发布。
用法:
  ./venv/bin/python mp_publish_video.py --file media/shasha_video.mp4 --title "标题" [--publish]
"""
import argparse, json, os, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path("/opt/toutiao-bot")
STORAGE = BASE / "mp_storage.json"
SHOTS = BASE / "shots"
SHOTS.mkdir(exist_ok=True)

def dump_form(page, tag):
    info = {"url": page.url, "title": page.title()}
    info["body"] = page.evaluate("document.body.innerText.slice(0,4000)")
    fields = []
    for sel in ["input", "textarea", "[contenteditable=true]"]:
        for i, e in enumerate(page.query_selector_all(sel)):
            try:
                fields.append({
                    "sel": sel, "idx": i,
                    "type": e.get_attribute("type"),
                    "placeholder": e.get_attribute("placeholder"),
                    "class": (e.get_attribute("class") or "")[:80],
                    "value": (e.input_value() if sel != "[contenteditable=true]" else e.inner_text())[:120],
                    "visible": e.is_visible(),
                })
            except Exception as ex:
                fields.append({"sel": sel, "idx": i, "err": str(ex)[:80]})
    info["fields"] = fields
    hits = []
    for kw in ["首发", "原创", "同步", "合集", "声明", "投放", "广告", "自制", "转载", "定时", "仅"]:
        for el in page.query_selector_all("label, span, div, p, input[type=checkbox], input[type=radio]"):
            try:
                t = (el.inner_text() or "").strip()
                if kw in t and len(t) < 40 and el.is_visible():
                    hits.append({"kw": kw, "text": t, "tag": el.evaluate("e=>e.tagName")})
            except Exception:
                pass
    seen = set(); uniq = []
    for h in hits:
        k = (h["kw"], h["text"])
        if k not in seen:
            seen.add(k); uniq.append(h)
    info["keyword_hits"] = uniq
    print(json.dumps(info, ensure_ascii=False, indent=1)[:12000], flush=True)
    page.screenshot(path=str(SHOTS / f"{tag}.png"), full_page=False)
    print(f"SHOT {SHOTS / (tag + '.png')}", flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--desc", default="")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--wait", type=int, default=420, help="等上传+转码的最长秒数")
    args = ap.parse_args()

    f = Path(args.file)
    if not f.exists():
        sys.exit(f"file not found: {f}")
    print(f"FILE {f} size={f.stat().st_size}", flush=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"], headless=True)
        ctx = browser.new_context(storage_state=str(STORAGE), viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.goto("https://mp.toutiao.com/profile_v4/xigua/upload-video", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(6000)
        print("URL:", page.url, flush=True)

        fi = page.query_selector("input[type=file]")
        if not fi:
            dump_form(page, "no_file_input")
            sys.exit("no file input")
        print(">>> uploading", flush=True)
        t0 = time.time()
        fi.set_input_files(str(f))
        page.wait_for_timeout(3000)

        # 等表单元素出现（标题输入框）
        title_sel = None
        deadline = time.time() + args.wait
        while time.time() < deadline:
            page.wait_for_timeout(5000)
            el = page.query_selector("textarea[placeholder*='标题']") or page.query_selector("input[placeholder*='标题']") or page.query_selector("textarea")
            txt = page.evaluate("document.body.innerText.slice(0,800)")
            pct = re.findall(r"(\d{1,3})\s*%", txt)
            print(f"[{int(time.time()-t0)}s] pct={pct[:3]} has_title_input={bool(el)}", flush=True)
            if el:
                title_sel = el
                break
            if "上传失败" in txt or "重新上传" in txt:
                print("UPLOAD FAILED", flush=True)
                break
        print(f">>> form ready after {int(time.time()-t0)}s", flush=True)
        dump_form(page, "after_upload")

        body = page.evaluate("document.body.innerText")
        if not args.publish:
            print("PROBE_ONLY (no --publish)", flush=True)
            browser.close()
            return

        # 填标题
        if args.title:
            t = page.query_selector("textarea[placeholder*='标题']") or page.query_selector("input[placeholder*='标题']")
            if t:
                t.click(); t.fill(args.title)
                print("TITLE SET", args.title, flush=True)
        if args.desc:
            d = page.query_selector("textarea[placeholder*='简介']") or page.query_selector("textarea[placeholder*='描述']")
            if d:
                d.click(); d.fill(args.desc)
                print("DESC SET", flush=True)

        dump_form(page, "before_publish")
        # 找发布按钮
        btn = None
        for el in page.query_selector_all("button, [role=button], div, span"):
            try:
                tt = (el.inner_text() or "").strip()
                if tt in ("发布", "立即发布") and el.is_visible():
                    btn = el
                    break
            except Exception:
                pass
        if not btn:
            print("NO PUBLISH BUTTON", flush=True)
            browser.close()
            return
        print(">>> clicking publish", flush=True)
        btn.click()
        page.wait_for_timeout(8000)
        dump_form(page, "after_publish")
        print("STATUS URL:", page.url, "TITLE:", page.title(), flush=True)
        browser.close()

if __name__ == "__main__":
    main()
