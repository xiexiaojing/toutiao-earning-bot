#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""钉钉 text 机器人通知（独立实现，不依赖任何内部仓库）。

webhook 和关键字都从环境变量取，也可写在 TTBOT_CONFIG_DIR/env：
  TTBOT_DINGTALK_WEBHOOK   机器人 webhook 完整地址
  TTBOT_DINGTALK_KEYWORD   安全关键字，正文不含时自动加在开头

**发送方和关键字必须读同一处**：钉钉自定义机器人开了「安全关键字」后，正文不含关键字会
返回 errcode 310000，消息被静默丢弃，看起来像「没触发任务」。
"""
import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path

DEDUPE_FILE = Path(os.getenv("TTBOT_HOME", Path.home() / ".local" / "share" / "toutiao-bot")) / "dingtalk_dedupe.json"
DEDUPE_WINDOW = 60


def webhook():
    return (os.getenv("TTBOT_DINGTALK_WEBHOOK") or "").strip()


def keyword():
    return (os.getenv("TTBOT_DINGTALK_KEYWORD") or "通知").strip()


def _dedup_ok(key):
    try:
        data = json.loads(DEDUPE_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    now = time.time()
    data = {k: v for k, v in data.items() if now - v < DEDUPE_WINDOW}
    if key in data:
        return False
    data[key] = now
    try:
        DEDUPE_FILE.parent.mkdir(parents=True, exist_ok=True)
        DEDUPE_FILE.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass
    return True


def send(text, tag=""):
    """发一条钉钉 text 消息；任何失败都吞掉并返回 False，不影响主流程。"""
    hook = webhook()
    if not hook:
        return False
    content = str(text).strip()
    kw = keyword()
    if kw and kw not in content:
        content = "[%s] %s" % (kw, content)
    content = content[:1800]
    if not _dedup_ok(hashlib.md5(content.encode("utf-8")).hexdigest()):
        return True
    body = {"msgtype": "text", "text": {"content": content}}
    try:
        req = urllib.request.Request(
            hook,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=10) as r:
            out = r.read().decode("utf-8", "replace")
        ok = '"errcode":0' in out.replace(" ", "")
        if not ok:
            print("[notify][%s] 返回 %s" % (tag, out[:160]))
        return ok
    except Exception as e:
        print("[notify][%s] 发送失败：%s" % (tag, str(e)[:120]))
        return False


if __name__ == "__main__":
    import sys
    msg = sys.argv[1] if len(sys.argv) > 1 else "通知道具自检"
    print("OK" if send(msg, tag="selfcheck") else "FAIL（TTBOT_DINGTALK_WEBHOOK 未配置或发送失败）")
