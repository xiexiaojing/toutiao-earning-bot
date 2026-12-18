#!/usr/bin/env python3
"""手动探测工具：截图 / OCR 定位 / 点击。先把界面结构摸清再写流程。"""
import json
import os
import random
import subprocess
import sys
import time

DEVICE = os.getenv("TTBOT_SERIAL", "127.0.0.1:5555")
OUT = os.getenv("TTBOT_PROBE_OUT", "/tmp/ttbot-probe")
PKG = "com.ss.android.article.news"
ADB = os.getenv("TTBOT_ADB", "adb")


def adb(*args, timeout=30):
    r = subprocess.run([ADB, "-s", DEVICE, *args], capture_output=True, timeout=timeout)
    return r.stdout


def shot(name):
    os.makedirs(OUT, exist_ok=True)
    p = f"{OUT}/{name}.png"
    with open(p, "wb") as f:
        f.write(adb("exec-out", "screencap", "-p"))
    return p


def ocr(path):
    """OCR 后端：优先 RapidOCR（服务器），回退 macOS Vision（本机）。

    两者都返回 [{"text", "x", "y", "score"}]，坐标是图片像素中心。
    """
    try:
        from rapidocr_onnxruntime import RapidOCR
        res, _ = RapidOCR()(str(path))
        return [{"text": t, "x": sum(pt[0] for pt in box) / len(box),
                 "y": sum(pt[1] for pt in box) / len(box), "score": float(s)}
                for box, t, s in (res or [])]
    except ImportError:
        pass
    import shutil
    tool = os.getenv("TTBOT_OCR_TOOL", os.path.expanduser("~/.codex/tools/ocr"))
    if not shutil.which(tool) and not os.path.exists(tool):
        raise RuntimeError("没有 OCR 后端：装 rapidocr_onnxruntime，或设 TTBOT_OCR_TOOL")
    r = subprocess.run([tool, str(path), "zh-Hans", "pos"], capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            out.append({"text": parts[2], "x": int(parts[0]), "y": int(parts[1]), "score": 1.0})
    return out


def find(items, sub, nth=0):
    hits = [i for i in items if sub in i["text"]]
    return hits[nth] if len(hits) > nth else None


def tap(x, y):
    x += random.randint(-8, 8)
    y += random.randint(-6, 6)
    adb("shell", "input", "tap", str(int(x)), str(int(y)))
    time.sleep(1.2)


def tap_text(name, sub, nth=0, wait=1.5):
    p = shot(name)
    items = ocr(p)
    hit = find(items, sub, nth)
    if not hit:
        print(f"  !! 没找到「{sub}」，屏幕文字：{[i['text'] for i in items][:25]}")
        return False
    print(f"  点「{hit['text']}」@({int(hit['x'])},{int(hit['y'])})")
    tap(hit["x"], hit["y"])
    time.sleep(wait)
    return True


def back():
    adb("shell", "input", "keyevent", "4")
    time.sleep(1.5)


def swipe(x1, y1, x2, y2, ms=400):
    adb("shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(ms))
    time.sleep(1.0)


def texts(items):
    return [i["text"] for i in items]
