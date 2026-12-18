#!/usr/bin/env python3
"""探测：签到入口 / 开宝箱 / 看广告 / 看内容翻倍。"""
import sys
sys.path.insert(0, ".")
from tt import *  # noqa

adb("shell", "am", "start", "-n", f"{PKG}/.activity.MainActivity")
time.sleep(2.5)
adb("shell", "input", "tap", "539", "2153")
time.sleep(2.5)

items = ocr(shot("s00_task"))
print("任务页文字：", texts(items))

# 签到区：往下滚一屏
swipe(540, 1700, 540, 700, 500)
swipe(540, 1700, 540, 700, 500)
items = ocr(shot("s01_scroll2"))
print("滚后：", texts(items))
