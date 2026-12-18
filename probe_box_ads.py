#!/usr/bin/env python3
"""探测 开宝箱 / 看广告赚钱领福利 / 现金收益页。"""
import sys
sys.path.insert(0, ".")
from tt import *  # noqa


def dump(tag):
    items = ocr(shot(tag))
    print(f"[{tag}]", texts(items))
    return items


def top():
    adb("shell", "am", "start", "-n", f"{PKG}/.activity.MainActivity")
    time.sleep(2.5)
    adb("shell", "input", "tap", "539", "2153")
    time.sleep(2.5)


# 1) 开宝箱（悬浮在任务页右下）
top()
items = dump("f00")
hit = find(items, "开宝箱")
if hit:
    tap(hit["x"], hit["y"]); time.sleep(3)
    dump("f01_box")
    time.sleep(40)
    dump("f02_box_after")

# 关弹窗回任务页
adb("shell", "input", "keyevent", "4"); time.sleep(1.5)
adb("shell", "input", "keyevent", "4"); time.sleep(1.5)

# 2) 看广告赚钱：滚到"看广告赚钱 领福利"
top()
for _ in range(2):
    swipe(540, 1800, 540, 800, 450)
items = dump("f10_mid")
hit = find(items, "领福利")
print("领福利 hit:", hit)
if hit:
    tap(hit["x"], hit["y"]); time.sleep(3)
    dump("f11_ad")
    time.sleep(40)
    dump("f12_ad_after")
