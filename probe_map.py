#!/usr/bin/env python3
"""探测：分步滚动首页任务列表，把整页结构映射出来。"""
import json
import sys
sys.path.insert(0, ".")
from tt import *  # noqa

adb("shell", "am", "start", "-n", f"{PKG}/.activity.MainActivity")
time.sleep(2.5)
adb("shell", "input", "tap", "539", "2153")
time.sleep(2.5)

pages = []
for i in range(8):
    p = shot(f"map{i}")
    items = ocr(p)
    pages.append(texts(items))
    print(f"--- 第{i}屏 ---")
    for t in items:
        print(f"  ({int(t['x'])},{int(t['y'])}) {t['text']}")
    swipe(540, 1900, 540, 800, 500)

json.dump(pages, open(f"{OUT}/map.json", "w"), ensure_ascii=False, indent=1)
print("done")
