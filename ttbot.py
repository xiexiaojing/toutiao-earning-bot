#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""今日头条 Android 赚钱任务自动化：adb + 截图 OCR 驱动。

任务页是自绘 View，uiautomator dump 读不到文字，所以走「截图 -> 中文 OCR 定位 -> 坐标点击」。

用法：
  ttbot.py signin        # 签到（含续签看视频）
  ttbot.py box           # 开宝箱
  ttbot.py ads [n]       # 看广告赚钱，n 次，上限 5
  ttbot.py creator       # 创作中心发视频任务
  ttbot.py daily         # 签到 + 宝箱

配置全部走环境变量（也可写在 ~/.config/toutiao-bot/env，键值同 .env）：
  TTBOT_SERIAL    adb 设备序列号，默认 127.0.0.1:5555（配合 SSH 反向隧道）
  TTBOT_ADB       adb 可执行文件路径，默认找 PATH，找不到用 /opt/android-tools/platform-tools/adb
  TTBOT_HOME      截图/日志/状态目录，默认 ~/.local/share/toutiao-bot
  TTBOT_DINGTALK_WEBHOOK   钉钉机器人 webhook，留空则不通知
  TTBOT_DINGTALK_KEYWORD   机器人安全关键字（正文不含时会自动补在开头）

退出码：0 全部成功；1 设备不可达；2 有任务失败。
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

PKG = "com.ss.android.article.news"

CONFIG_DIR = Path(os.getenv("TTBOT_CONFIG_DIR", Path.home() / ".config" / "toutiao-bot"))
HOME = Path(os.getenv("TTBOT_HOME", Path.home() / ".local" / "share" / "toutiao-bot"))
SHOTS = HOME / "shots"
LOG = HOME / "ttbot.log"
STATE = HOME / "state.json"


def load_env_file():
    """读 ~/.config/toutiao-bot/env，补进 os.environ（已存在的环境变量优先）。"""
    p = CONFIG_DIR / "env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env_file()

SERIAL = os.getenv("TTBOT_SERIAL", "127.0.0.1:5555")
ADB = os.getenv("TTBOT_ADB") or shutil.which("adb") or "/opt/android-tools/platform-tools/adb"

# 头条和脉脉共用同一部手机，不能同时抢前台、改输入法。
# 锁的实现放在 ~/workspace/_shared/phone_lock.py，两个仓库各走自己的 sys.path。
# **默认等 10 分钟**：脉脉发一条只要几十秒，头条的定时任务没必要因为撞上一次就整个失败。
PHONE_LOCK_WAIT = float(os.getenv("TTBOT_LOCK_WAIT", "600"))
_SHARED = Path.home() / "workspace" / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))
from phone_lock import PhoneBusy, phone_lock  # noqa: E402

_ocr_engine = None


def log(msg):
    HOME.mkdir(parents=True, exist_ok=True)
    line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def notify(text, tag="ttbot"):
    try:
        import notify as _n
        return _n.send(text, tag=tag)
    except Exception as e:
        log("通知发送失败: %s" % str(e)[:120])
        return False


def adb(*args, timeout=30, binary=False):
    r = subprocess.run([ADB, "-s", SERIAL, *args], capture_output=True, timeout=timeout)
    if binary:
        return r.stdout
    return r.stdout.decode("utf-8", "replace")


def device_online():
    out = subprocess.run([ADB, "devices"], capture_output=True, timeout=15).stdout.decode("utf-8", "replace")
    for line in out.splitlines()[1:]:
        if line.startswith(SERIAL) and "\tdevice" in line:
            return True
    return False


def _pick_serial():
    """默认走隧道；隧道不在、又只插了一台 USB 机时改用那台。

    手机上 WiFi 地址会随路由器变，USB 序列号则固定；两者都不可用时
    保持默认值，让 ensure_device 报清楚是哪个设备找不到。
    """
    global SERIAL
    if os.getenv("TTBOT_SERIAL"):
        return
    try:
        out = subprocess.run([ADB, "devices"], capture_output=True, timeout=15).stdout.decode("utf-8", "replace")
    except Exception:
        return
    devs = [line.split("\t")[0] for line in out.splitlines()[1:] if "\tdevice" in line]
    if SERIAL in devs or len(devs) != 1:
        return
    log("隧道 %s 不在，改用 USB 设备 %s" % (SERIAL, devs[0]))
    SERIAL = devs[0]


def device_locked():
    out = adb("shell", "dumpsys", "trust")
    return "deviceLocked=1" in out


def ensure_device():
    """返回 (ok, err)。先 connect，再检查列表。"""
    _pick_serial()
    try:
        if ":" in SERIAL:
            out = adb("connect", SERIAL, timeout=15)
            log("adb connect %s -> %s" % (SERIAL, out.strip()))
    except Exception as e:
        return False, "adb connect 异常: %s" % str(e)[:120]
    for _ in range(2):
        if device_online():
            return True, ""
        time.sleep(2)
    return False, "设备 %s 不在 adb devices 列表（隧道断/手机休眠）" % SERIAL


def wake():
    """唤醒并尝试滑开锁屏；有机主密码的机器滑不开，留给调用方报错。

    右上角「免打扰/勿扰」浮层会吃掉第一次滑动，所以滑两次再判定。
    """
    adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
    adb("shell", "svc", "power", "stayon", "true")
    time.sleep(1.0)
    if not device_locked():
        return True
    adb("shell", "wm", "dismiss-keyguard")
    for _ in range(2):
        adb("shell", "input", "swipe", "540", "1900", "540", "500", "300")
        time.sleep(1.5)
        if not device_locked():
            return True
    return False


def shot(name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    p = SHOTS / ("%s_%s.png" % (time.strftime("%H%M%S"), name))
    data = adb("exec-out", "screencap", "-p", timeout=60, binary=True)
    if not data.startswith(b"\x89PNG"):
        log("截图无效（%s）：%d bytes" % (name, len(data)))
        return None
    p.write_bytes(data)
    for old in sorted(SHOTS.glob("*.png"))[:-120]:
        old.unlink(missing_ok=True)
    return p


def ocr(path):
    """OCR 后端：优先 RapidOCR（服务器），回退 macOS Vision（本机）。"""
    global _ocr_engine
    if not path:
        return []
    try:
        if _ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_engine = RapidOCR()
        res, _ = _ocr_engine(str(path))
        out = []
        for box, text, score in res or []:
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            out.append({"text": text, "x": sum(xs) / len(xs), "y": sum(ys) / len(ys), "score": float(score)})
        return out
    except ImportError:
        pass
    except Exception as e:
        log("OCR 失败(RapidOCR): %s" % str(e)[:120])
        return []

    import shutil
    tool = os.getenv("TTBOT_OCR_TOOL", os.path.expanduser("~/.codex/tools/ocr"))
    if not shutil.which(tool) and not os.path.exists(tool):
        log("OCR 没有可用后端：装 rapidocr_onnxruntime，或设 TTBOT_OCR_TOOL")
        return []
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
    time.sleep(random.uniform(1.0, 2.0))


def back():
    adb("shell", "input", "keyevent", "4")
    time.sleep(1.5)


def swipe(x1, y1, x2, y2, ms=400):
    adb("shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(ms))
    time.sleep(random.uniform(0.8, 1.4))


# 以下坐标按 1080x2340 屏幕写死；换机型需要重新标定
def open_task_page():
    adb("shell", "am", "force-stop", PKG)
    time.sleep(1.5)
    adb("shell", "am", "start", "-n", "%s/.activity.MainActivity" % PKG)
    time.sleep(3.0)
    adb("shell", "input", "tap", "539", "2153")
    time.sleep(3.0)
    items = ocr(shot("taskpage"))
    joined = " ".join(i["text"] for i in items)
    if "开宝箱" in joined or "去签到" in joined or "任务" in joined:
        return True
    log("任务页未识别：%s" % joined[:120])
    return False


def wait_ad(seconds=40, tag="ad"):
    time.sleep(seconds)
    items = ocr(shot(tag))
    log("  广告后屏幕：%s" % [i["text"] for i in items][:18])
    return items


def close_ad(items):
    for kw in ("领取", "关闭", "跳过", "我知道了"):
        hit = find(items, kw)
        if hit:
            tap(hit["x"], hit["y"])
            time.sleep(1.5)
            return kw
    back()
    return None


def cmd_signin(state):
    log("=== 签到 ===")
    if not open_task_page():
        return False
    for _ in range(10):
        swipe(540, 1900, 540, 800, 400)
    items = ocr(shot("sign_bottom"))
    log("  底部：%s" % [i["text"] for i in items][:20])
    hit = find(items, "去签到") or find(items, "已签到")
    if not hit:
        log("  没找到签到按钮")
        return False
    if "已签到" in hit["text"]:
        log("  今天已签到，跳过")
        state["signin"] = True
        return True
    tap(hit["x"], hit["y"])
    time.sleep(2.5)
    items = ocr(shot("sign_popup"))
    log("  签到弹窗：%s" % [i["text"] for i in items][:20])
    hit = find(items, "看视频立即续签")
    if hit:
        log("  续签看视频")
        tap(hit["x"], hit["y"])
        time.sleep(3)
        items = wait_ad(40, "sign_ad")
        close_ad(items)
        time.sleep(2)
    else:
        close_ad(items)
    state["signin"] = True
    log("  签到流程完成")
    return True


def cmd_box(state):
    log("=== 开宝箱 ===")
    if not open_task_page():
        return False
    items = ocr(shot("box_entry"))
    hit = None
    for kw in ("开宝箱得金币", "开宝箱"):
        hit = find(items, kw)
        if hit:
            break
    if not hit:
        log("  没找到宝箱入口")
        return False
    tap(hit["x"], hit["y"])
    time.sleep(3)
    items = ocr(shot("box_result"))
    log("  宝箱结果：%s" % [i["text"] for i in items][:18])
    if any("恭喜" in i["text"] for i in items):
        hit = find(items, "看视频再领")
        if hit:
            tap(hit["x"], hit["y"])
            time.sleep(3)
            items = wait_ad(40, "box_ad")
            close_ad(items)
    close_ad(items)
    state["box"] = True
    return True


def cmd_ads(state, count=1):
    log("=== 看广告赚钱（%d 次）===" % count)
    done = 0
    for i in range(count):
        if i > 0:
            gap = random.uniform(180, 480)
            log("  等下一条广告 %.0f 秒" % gap)
            time.sleep(gap)
        if not open_task_page():
            log("  第 %d 次：任务页打不开" % (i + 1))
            break
        for _ in range(3):
            swipe(540, 1800, 540, 800, 450)
        items = ocr(shot("ads_entry"))
        hit = find(items, "领福利") or find(items, "看广告赚钱") or find(items, "去领取")
        if not hit:
            log("  第 %d 次：没找到广告入口；屏幕：%s" % (i + 1, [x["text"] for x in items][:20]))
            break
        tap(hit["x"], hit["y"])
        time.sleep(3)
        items = wait_ad(42, "ads_watch")
        kw = close_ad(items)
        log("  第 %d 次完成（关闭方式 %s）" % (i + 1, kw))
        done += 1
        state["ads_done"] = state.get("ads_done", 0) + 1
    log("  广告完成 %d/%d" % (done, count))
    return done > 0


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(s):
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "daily"
    state = load_state()
    ok, err = ensure_device()
    if not ok:
        log("设备不可达：%s" % err)
        notify("[通知] 头条赚钱任务失败｜设备不可达\n%s\n时间：%s" % (err, time.strftime("%Y-%m-%d %H:%M")),
               tag="ttbot-offline")
        print(json.dumps({"status": "offline", "error": err}, ensure_ascii=False))
        return 1

    # 整段 adb 操作都在锁里：脉脉发帖时要等它跑完，不能抢前台。
    try:
        lock = phone_lock("ttbot", wait=PHONE_LOCK_WAIT)
        lock.__enter__()
    except PhoneBusy as e:
        log("手机被占用：%s" % e)
        notify("[通知] 头条赚钱任务｜跳过\n%s\n时间：%s" % (str(e), time.strftime("%Y-%m-%d %H:%M")),
               tag="ttbot-busy")
        print(json.dumps({"status": "busy", "error": str(e)[:200]}, ensure_ascii=False))
        return 1

    try:
        if not wake():
            err = "手机停在机主密码锁屏，adb 滑不开；需手动解锁或放宽锁屏"
            log(err)
            notify("[通知] 头条赚钱任务失败｜手机锁屏未解锁\n%s\n设备：%s\n时间：%s"
                   % (err, SERIAL, time.strftime("%Y-%m-%d %H:%M")), tag="ttbot-locked")
            print(json.dumps({"status": "locked", "error": err}, ensure_ascii=False))
            return 1
        results = {}
        try:
            if cmd in ("signin", "daily"):
                results["signin"] = cmd_signin(state)
            if cmd in ("box", "daily"):
                results["box"] = cmd_box(state)
            if cmd == "ads":
                n = 1
                if len(sys.argv) > 2:
                    try:
                        n = max(1, min(5, int(sys.argv[2])))
                    except ValueError:
                        pass
                results["ads"] = cmd_ads(state, n)
            if cmd == "creator":
                import creator
                results["creator"] = creator.cmd_creator(state)
            if cmd not in ("signin", "box", "daily", "ads", "creator"):
                log("未知命令：%s" % cmd)
                return 2
        except Exception as e:
            log("执行异常：%s" % str(e)[:200])
            results["exception"] = str(e)[:200]
        finally:
            save_state(state)
    finally:
        lock.__exit__(None, None, None)

    ok_all = all(v is True for v in results.values()) and "exception" not in results
    lines = ["[通知] 头条赚钱任务｜%s｜%s" % ("成功" if ok_all else "部分失败", time.strftime("%Y-%m-%d %H:%M"))]
    for k, v in results.items():
        lines.append("%s: %s" % (k, "成功" if v is True else ("失败" if v is False else v)))
    lines.append("累计广告次数：%s" % state.get("ads_done", 0))
    notify("\n".join(lines), tag="ttbot-result")
    print(json.dumps({"status": "ok" if ok_all else "partial", "results": results}, ensure_ascii=False))
    return 0 if ok_all else 2


if __name__ == "__main__":
    sys.exit(main())
