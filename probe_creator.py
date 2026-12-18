#!/usr/bin/env python3
"""探测：头条「创客中心」入口与任务结构。

用法：TTBOT_SERIAL=... python3 probe_creator.py
产出：/tmp/ttbot-probe/creator*.png 与 creator_map.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe import PKG, adb, ocr, shot, swipe, tap, texts, back  # noqa
import time

OUT = os.getenv("TTBOT_PROBE_OUT", "/tmp/ttbot-probe")

# 可能的入口关键词，按优先级
ENTRY_WORDS = ["创客中心", "创作者中心", "创作中心", "发布", "我的", "赚钱"]

def main():
    adb("shell", "am", "force-stop", PKG)
    time.sleep(1)
    adb("shell", "am", "start", "-n", f"{PKG}/.activity.MainActivity")
    time.sleep(4)

    pages = []
    # 先看首页底部导航有什么
    for i in range(3):
        p = shot(f"creator_home{i}")
        items = ocr(p)
        pages.append({"page": f"home{i}", "items": items})
        print(f"--- 首页第{i}屏 ---")
        for t in items:
            print(f"  ({int(t['x'])},{int(t['y'])}) {t['text']}")
        swipe(540, 1900, 540, 900, 500)

    # 找「我的」
    p = shot("creator_tab")
    items = ocr(p)
    hit = next((i for i in items if i["text"] in ("我的", "我")), None)
    if hit:
        print(f"点「我的」@({int(hit['x'])},{int(hit['y'])})")
        tap(hit["x"], hit["y"])
        time.sleep(2.5)
        p2 = shot("creator_mine")
        items2 = ocr(p2)
        pages.append({"page": "mine", "items": items2})
        print("--- 我的页面 ---")
        for t in items2:
            print(f"  ({int(t['x'])},{int(t['y'])}) {t['text']}")

        # 找创客中心
        for kw in ["创客中心", "创作者中心", "创作中心"]:
            h = next((i for i in items2 if kw in i["text"]), None)
            if h:
                print(f"找到「{h['text']}」，点击")
                tap(h["x"], h["y"])
                time.sleep(3)
                pages.append({"page": "creator", "items": ocr(shot("creator_center"))})
                break
    else:
        print("没找到「我的」标签")

    json.dump(pages, open(f"{OUT}/creator_map.json", "w"), ensure_ascii=False, indent=1)
    print(f"\n产出：{OUT}/creator_map.json")


if __name__ == "__main__":
    main()
