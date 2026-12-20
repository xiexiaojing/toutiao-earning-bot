#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""头条号网页端发布探测：登录后打开视频/图文发布页，dump 结构。

用法（服务器上）：
  PLAYWRIGHT_BROWSERS_PATH=/opt/toutiao-bot/pw-browsers \
  /opt/toutiao-bot/venv/bin/python mp_probe_publish.py video
  ... mp_probe_publish.py article

输出：
  - stdout: 页面可见文本、所有 input/textarea/button 的属性和位置
  - mp_probe_<kind>.png: 整页截图
"""
import json
import os
import sys
from pathlib import Path

BASE = Path("/opt/toutiao-bot")
STORAGE = BASE / "mp_storage.json"

URLS = {
    "video": "https://mp.toutiao.com/profile_v4/xigua/publish",
    "article": "https://mp.toutiao.com/profile_v4/graphic/publish",
    "weitoutiao": "https://mp.toutiao.com/profile_v4/weitoutiao/publish",
    "home": "https://mp.toutiao.com/profile_v4/",
}


def main():
    from playwright.sync_api import sync_playwright

    kind = sys.argv[1] if len(sys.argv) > 1 else "video"
    url = URLS.get(kind, URLS["video"])
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/toutiao-bot/pw-browsers")
    if not STORAGE.exists():
        print("NO_STORAGE: 先完成扫码登录")
        return 2

    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = b.new_context(
            storage_state=str(STORAGE),
            viewport={"width": 1600, "height": 1000}, locale="zh-CN",
            user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
        )
        pg = ctx.new_page()
        r = pg.goto(url, wait_until="domcontentloaded", timeout=45000)
        pg.wait_for_timeout(6000)
        print("URL:", pg.url)
        print("STATUS:", r.status if r else None)
        print("TITLE:", pg.title())
        body = pg.inner_text("body")
        print("--- BODY (first 3000) ---")
        print(body[:3000])

        print("--- INPUTS ---")
        for el in pg.query_selector_all("input, textarea, [contenteditable='true']"):
            try:
                if not el.is_visible():
                    continue
                box = el.bounding_box() or {}
                print(json.dumps({
                    "tag": el.evaluate("e => e.tagName"),
                    "type": el.get_attribute("type"),
                    "placeholder": el.get_attribute("placeholder"),
                    "class": (el.get_attribute("class") or "")[:80],
                    "name": el.get_attribute("name"),
                    "x": round(box.get("x", 0)), "y": round(box.get("y", 0)),
                    "w": round(box.get("width", 0)), "h": round(box.get("height", 0)),
                }, ensure_ascii=False))
            except Exception:
                pass

        print("--- BUTTONS ---")
        for el in pg.query_selector_all("button, [role='button'], a[class*='btn'], div[class*='btn']"):
            try:
                if not el.is_visible():
                    continue
                t = (el.inner_text() or "").strip()[:40]
                if not t:
                    continue
                box = el.bounding_box() or {}
                print(json.dumps({"text": t, "class": (el.get_attribute("class") or "")[:70],
                                  "x": round(box.get("x", 0)), "y": round(box.get("y", 0))},
                                 ensure_ascii=False))
            except Exception:
                pass

        print("--- FILE INPUTS ---")
        for el in pg.query_selector_all("input[type='file']"):
            try:
                print(json.dumps({"accept": el.get_attribute("accept"),
                                  "multiple": el.get_attribute("multiple"),
                                  "visible": el.is_visible()}))
            except Exception:
                pass

        print("--- SWITCHES / CHECKBOXES (首发/原创/同步) ---")
        for kw in ("首发", "原创", "同步", "抖音", "西瓜", "中视频", "自制", "转载"):
            hits = pg.query_selector_all("text=%s" % kw)
            for h in hits[:4]:
                try:
                    if h.is_visible():
                        box = h.bounding_box() or {}
                        print(json.dumps({"kw": kw, "text": (h.inner_text() or "")[:60],
                                          "tag": h.evaluate("e => e.tagName"),
                                          "x": round(box.get("x", 0)), "y": round(box.get("y", 0))},
                                         ensure_ascii=False))
                except Exception:
                    pass

        pg.screenshot(path=str(BASE / ("mp_probe_%s.png" % kind)), full_page=True)
        print("SCREENSHOT:", str(BASE / ("mp_probe_%s.png" % kind)))
        ctx.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
