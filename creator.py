#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""头条「创作中心」每日激励任务自动化。

四个每日任务（0 点重置，审核通过后到账）：
  发日常微头条        0.1 元  图文，带图或额外编辑 10 字以上
  发优质笔记观点      0.2 元  ≥15 字，带图或定位
  发视频记录日常      0.2 元  视频 ≥5 秒
  拍音乐特效视频      0.3 元  视频 ≥5 秒且带音乐或特效

流程：创作中心点任务「去完成」→ 编辑器输入文案 / 相册选视频 → 配乐或定位
      → 发布 → 回到创作中心确认任务变成「已完成」或「审核中」。

只用 ttbot 的公共能力（adb / 截图 / OCR / 点击），不重复实现。
中文输入走 ADBKeyboard 广播：`input text` 不支持非 ASCII。
"""
import os
import random
import time
from pathlib import Path

from ttbot import PKG, adb, back, find, log, ocr, shot, swipe, tap

# 1080x2340 固定坐标；换机型要重标
XY = {
    "tab_mine": (968, 2184),
    "creator_entry": (166, 920),
    "publish_plus": (937, 162),
    "album": (858, 1894),
    "first_video": (178, 690),
    "publish_btn": (788, 2107),
    "label_ai": (542, 1466),
    "dialog_ok": (538, 2020),
    "share_close": (1002, 1498),
    "note_editor_input": (197, 400),
    "add_location": (166, 1071),
    "music_pick": (538, 165),
    "music_first": (428, 903),
    "music_close": (783, 165),
}

# 笔记观点文案池：从本机公众号文章里提炼的一句话观点，每条 ≥15 字
NOTE_POOL = [
    "做了这么多年开发，我发现一个规律：验收标准写得多清楚，事情就能做得多靠谱。模糊的“做好一点”从来不是标准。",
    "AI 出图最难的不是让它画出来，是确认它画对了，而且没有在下一版里被换错。提示词只是入口，验收动作才决定能不能交付。",
    "跟 AI 聊到第八轮，它每一步都改得对，合起来离你要的东西越来越远。这种会话基本救不回来，关掉重开，新会话经常好很多。",
    "CLI 像装了客户端，MCP 像标准服务接口，Skill 像老师傅的操作手册。把三层分工摆正，才知道一个任务该装什么、连什么、听谁的。",
    "两边只能传文件、连不上 git 的时候，git bundle 能把整个仓库打成一个可克隆的文件，分支、标签、完整历史都在。",
    "买了云服务器不等于上了云。虚拟化拿到了，托管和弹性没拿，机器就是在空转。",
    "AI 工具写代码时，我让它记错题、定期查作业。写错不可怕，不记才可怕——下次它还会犯同一个错。",
    "写代码和写文章有一个共同点：检查清单决定了你能走多远。清单越具体，返工越少。",
]

NOTE_LOCATION = "北京金澳国际公寓"


def _tap_xy(name):
    x, y = XY[name]
    tap(x, y)


def _dump(tag):
    return ocr(shot(tag))


def _tap_text(items, sub, nth=0, what=""):
    hit = find(items, sub, nth)
    if not hit:
        log("  没找到「%s」%s" % (sub, what))
        return False
    tap(hit["x"], hit["y"])
    return True


def input_text(text):
    """用 ADBKeyboard 输入中文（`input text` 只支持 ASCII）。"""
    adb("shell", "ime", "enable", "com.android.adbkeyboard/.AdbIME")
    adb("shell", "ime", "set", "com.android.adbkeyboard/.AdbIME")
    time.sleep(0.8)
    adb("shell", "am", "broadcast", "-a", "ADB_INPUT_TEXT", "--es", "msg", text)
    time.sleep(1.0)


def clear_text():
    adb("shell", "am", "broadcast", "-a", "ADB_CLEAR_TEXT")
    time.sleep(0.8)


def dismiss_popups():
    """关掉发布页常见的两个运营弹窗（收益权益提示 / 活动引导）。"""
    items = _dump("creator_popup")
    texts = " ".join(i["text"] for i in items)
    if "发小视频可以赚收益" in texts or "我知道了" in texts:
        _tap_text(items, "我知道了")
        time.sleep(1.2)
        items = _dump("creator_popup2")
    if "直接退出" in " ".join(i["text"] for i in items):
        _tap_text(items, "直接退出")
        time.sleep(1.2)
        items = _dump("creator_popup3")
    return items


def open_creator():
    adb("shell", "am", "force-stop", PKG)
    time.sleep(1.5)
    adb("shell", "am", "start", "-n", "%s/.activity.MainActivity" % PKG)
    time.sleep(4.0)
    _tap_xy("tab_mine")
    time.sleep(2.5)
    items = _dump("creator_mine")
    if not _tap_text(items, "创作中心"):
        return False
    time.sleep(4.0)
    return True


def scroll_to_task(items, keyword="发视频记录日常", tries=4):
    """把任务行滚到屏幕内，返回 (items, 是否找到)。"""
    for _ in range(tries):
        got = find(items, keyword)
        if got and 300 < got["y"] < 2000:
            return items, True
        swipe(540, 1700, 540, 1000, 700)
        time.sleep(1.8)
        items = _dump("creator_task")
    return items, bool(find(items, keyword))


def task_done(items, keyword="发视频记录日常"):
    """任务行附近是不是「已完成」或「审核中」。"""
    row = find(items, keyword)
    if not row:
        return None
    near = [i for i in items if abs(i["y"] - row["y"]) < 90]
    joined = " ".join(i["text"] for i in near)
    if "已完成" in joined or "审核中" in joined:
        return True
    if "去完成" in joined:
        return False
    return None


def push_video(path):
    """推进手机相册并触发媒体扫描，返回远端文件名。"""
    remote = "/sdcard/Movies/%s" % Path(path).name
    log("  推视频 %s -> %s" % (Path(path).name, remote))
    adb("push", str(path), remote, timeout=600)
    adb("shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
        "-d", "file://%s" % remote)
    time.sleep(2)
    return remote


def pick_video():
    """相机页 -> 相册 -> 选第一格（刚推入的那条）-> 预览页。

    相册按时间倒序，push_video 刚扫进去的视频排在第一格。
    不点中间格：那可能是手机主人自己的视频。
    """
    items = dismiss_popups()
    if not _tap_text(items, "相册"):
        _tap_xy("album")
    time.sleep(2.5)
    dismiss_popups()
    time.sleep(1.0)
    items = _dump("creator_album")
    # 第一格缩略图的位置：相册网格左上角，时长标签在 (287,1150) 附近
    first = find(items, "00:") or find(items, "0:")
    if first and first["y"] > 1400:
        tap(first["x"], first["y"] - 380)
    else:
        _tap_xy("first_video")
    time.sleep(3.5)
    return _dump("creator_preview")


# 家里人视频的特征词：预览页出现这些就中止，不发布
PRIVATE_HINTS = ("宝贝", "萌娃", "宝宝", "女儿", "孩子", "娃")


def looks_private(items):
    joined = " ".join(i["text"] for i in items)
    return [h for h in PRIVATE_HINTS if h in joined]


def publish_and_wait(items, seconds=90):
    """点一键发布 → 标注来源 → 等上传完成。返回 (ok, items)。"""
    if not _tap_text(items, "一键发布"):
        _tap_xy("publish_btn")
    time.sleep(4.0)
    items = _dump("creator_source")
    joined = " ".join(i["text"] for i in items)
    if "信息来源" in joined or "含AI生成内容" in joined:
        _tap_text(items, "含AI生成内容")
        time.sleep(2.0)
        items = _dump("creator_publishing")

    deadline = time.time() + seconds
    while time.time() < deadline:
        items = _dump("creator_upload")
        texts = " ".join(i["text"] for i in items)
        if "分享至" in texts or "发布成功" in texts:
            log("  上传完成")
            return True, items
        if "发布中" in texts or "%" in texts:
            log("  还在上传…")
        time.sleep(8)
    return False, _dump("creator_upload_timeout")


def verify_task(state, keyword, state_key):
    """回创作中心确认任务状态。"""
    if not open_creator():
        log("  创作中心打不开，无法确认任务状态")
        return None
    items = _dump("creator_verify")
    items, found = scroll_to_task(items, keyword, tries=2)
    done = task_done(items, keyword) if found else None
    log("  任务「%s」状态：%s" % (keyword, {True: "已完成/审核中", False: "仍待完成", None: "无法判断"}[done]))
    if done:
        state[state_key] = time.strftime("%Y-%m-%d")
    return done


def cmd_creator_video(state):
    """发视频记录日常（0.2 元）。"""
    log("=== 创作中心：发视频记录日常 ===")
    keyword = "发视频记录日常"
    if not open_creator():
        log("  创作中心打不开")
        return False
    items = _dump("creator_home")
    items, found = scroll_to_task(items, keyword)
    if not found:
        log("  没找到「%s」任务行" % keyword)
        return False

    if task_done(items, keyword):
        log("  今天已发过，跳过")
        state["creator_video_done"] = time.strftime("%Y-%m-%d")
        return True

    pool = video_pool()
    if not pool:
        log("  视频池为空：配 TTBOT_VIDEO_POOL 指向竖屏 mp4 目录")
        return False
    idx = state.get("creator_video_idx", 0) % len(pool)
    video = pool[idx]
    state["creator_video_idx"] = (idx + 1) % len(pool)
    log("  用第 %d/%d 条：%s" % (idx + 1, len(pool), video.name))

    if not _tap_text(items, "去完成", what="（发视频任务）"):
        return False
    time.sleep(3.0)

    push_video(video)
    items = pick_video()
    if not items:
        log("  预览页没出来")
        return False
    log("  预览页：%s" % [i["text"] for i in items][:12])
    hints = looks_private(items)
    if hints:
        log("  预览页命中私密特征词 %s，中止发布（预期是技术视频 %s）" % (hints, video.name))
        back()
        return False

    ok, items = publish_and_wait(items)
    if not ok:
        log("  上传超时，屏幕：%s" % [i["text"] for i in items][:15])
        return False

    if find(items, "分享至"):
        _tap_xy("share_close")
        time.sleep(1.5)

    return bool(verify_task(state, keyword, "creator_video_done"))


def cmd_creator_music(state):
    """拍音乐特效视频（0.3 元）：相册选视频 + 配乐。"""
    log("=== 创作中心：拍音乐特效视频 ===")
    keyword = "拍音乐特效视频"
    if not open_creator():
        log("  创作中心打不开")
        return False
    items = _dump("creator_home")
    items, found = scroll_to_task(items, keyword)
    if not found:
        log("  没找到「%s」任务行" % keyword)
        return False

    if task_done(items, keyword):
        log("  今天已完成，跳过")
        state["creator_music_done"] = time.strftime("%Y-%m-%d")
        return True

    pool = video_pool()
    if not pool:
        log("  视频池为空")
        return False
    idx = state.get("creator_music_idx", 0) % len(pool)
    video = pool[idx]
    state["creator_music_idx"] = (idx + 1) % len(pool)
    log("  用第 %d/%d 条：%s" % (idx + 1, len(pool), video.name))

    if not _tap_text(items, "去完成", what="（音乐视频任务）"):
        return False
    time.sleep(3.0)

    push_video(video)
    items = pick_video()
    if not items:
        log("  预览页没出来")
        return False
    log("  预览页：%s" % [i["text"] for i in items][:12])
    hints = looks_private(items)
    if hints:
        log("  预览页命中私密特征词 %s，中止发布（预期是技术视频 %s）" % (hints, video.name))
        back()
        return False

    # 点「选择配乐」，选第一条，关闭面板
    if not _tap_text(items, "选择配乐"):
        log("  预览页没有「选择配乐」按钮，屏幕：%s" % [i["text"] for i in items][:12])
        return False
    time.sleep(3.0)
    items = _dump("creator_music_panel")
    if not _tap_text(items, "创作的原声"):
        hit = find(items, "配乐")
        if hit:
            tap(hit["x"], hit["y"] + 130)
    time.sleep(5.0)
    items = _dump("creator_music_selected")
    if find(items, "音量") or "旁白" in " ".join(i["text"] for i in items):
        # 配乐面板还开着，关掉
        hit = find(items, "×")
        if hit:
            tap(hit["x"], hit["y"])
        else:
            _tap_xy("music_close")
        time.sleep(2.0)
        items = _dump("creator_preview2")
    log("  配乐已选")

    ok, items = publish_and_wait(items)
    if not ok:
        log("  上传超时")
        return False
    if find(items, "分享至"):
        _tap_xy("share_close")
        time.sleep(1.5)

    return bool(verify_task(state, keyword, "creator_music_done"))


def cmd_creator_note(state):
    """发优质笔记观点（0.2 元）：≥15 字 + 定位。"""
    log("=== 创作中心：发优质笔记观点 ===")
    keyword = "发优质笔记观点"
    if not open_creator():
        log("  创作中心打不开")
        return False
    items = _dump("creator_home")
    items, found = scroll_to_task(items, keyword)
    if not found:
        log("  没找到「%s」任务行" % keyword)
        return False

    if task_done(items, keyword):
        log("  今天已完成，跳过")
        state["creator_note_done"] = time.strftime("%Y-%m-%d")
        return True

    idx = state.get("creator_note_idx", 0) % len(NOTE_POOL)
    text = NOTE_POOL[idx]
    state["creator_note_idx"] = (idx + 1) % len(NOTE_POOL)
    log("  用第 %d/%d 条文案（%d 字）" % (idx + 1, len(NOTE_POOL), len(text)))

    if not _tap_text(items, "去完成", what="（笔记任务）"):
        return False
    time.sleep(3.0)
    dismiss_popups()

    # 点输入区，清空原有内容，输入文案
    items = _dump("creator_note_editor")
    if not _tap_text(items, "说点什么") and not _tap_text(items, "做了这么多年"):
        _tap_xy("note_editor_input")
    time.sleep(1.5)
    clear_text()
    input_text(text)
    time.sleep(1.0)
    items = _dump("creator_note_typed")
    joined = " ".join(i["text"] for i in items)
    if text[:8] not in joined:
        log("  文案没输进去，屏幕：%s" % [i["text"] for i in items][:15])
        return False
    log("  文案已输入")

    # 添加位置（满足「带图或定位」）
    if not _tap_text(items, "添加位置"):
        log("  没找到「添加位置」")
        return False
    time.sleep(3.0)
    items = _dump("creator_note_location")
    if "正在加载" in " ".join(i["text"] for i in items):
        time.sleep(4.0)
        items = _dump("creator_note_location2")
    if not _tap_text(items, NOTE_LOCATION):
        # 退回到第一个地点行
        for i in items:
            if 300 < i["y"] < 900 and i["y"] != 282:
                tap(i["x"], i["y"])
                break
    time.sleep(3.0)
    items = _dump("creator_note_pub")
    if NOTE_LOCATION not in " ".join(i["text"] for i in items):
        log("  位置没选上，屏幕：%s" % [i["text"] for i in items][:15])

    # 发布
    if not _tap_text(items, "发布", what="（笔记发布按钮）"):
        return False
    time.sleep(6.0)
    items = _dump("creator_note_result")
    texts = " ".join(i["text"] for i in items)
    if "发布成功" not in texts and "分享至" not in texts and "审核" not in texts:
        log("  发布结果不明，屏幕：%s" % [i["text"] for i in items][:15])
        return False
    log("  笔记已提交")

    if find(items, "分享至"):
        _tap_xy("share_close")
        time.sleep(2.0)

    return bool(verify_task(state, keyword, "creator_note_done"))


def cmd_creator(state):
    """按顺序跑创作中心三个可自动化的每日任务。"""
    results = {}
    for name, fn in (("video", cmd_creator_video),
                     ("note", cmd_creator_note),
                     ("music", cmd_creator_music)):
        try:
            results[name] = fn(state)
        except Exception as e:
            log("%s 异常：%s" % (name, str(e)[:150]))
            results[name] = False
        time.sleep(random.uniform(4, 8))

    log("=== 创作中心汇总 ===")
    for k, v in results.items():
        log("  %s: %s" % (k, "成功" if v else "失败"))
    return all(results.values())


def video_pool():
    """视频池：只放技术视频，不放手机主人自己的家庭视频。

    顺序：TTBOT_VIDEO_POOL（如设了非空值就只用它）> $TTBOT_HOME/videos-tech。
    旧的 $TTBOT_HOME/videos 混有生活视频，不再作为默认。
    """
    env = os.getenv("TTBOT_VIDEO_POOL", "").strip()
    if env:
        dirs = [Path(p).expanduser() for p in env.split(os.pathsep) if p.strip()]
    else:
        dirs = [Path(os.getenv("TTBOT_HOME", Path.home() / ".local/share/toutiao-bot")) / "videos-tech"]
    seen, out = set(), []
    for d in dirs:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.mp4")) + sorted(d.glob("*.MP4")):
            if p.resolve() in seen or p.stat().st_size < 100 * 1024:
                continue
            seen.add(p.resolve())
            out.append(p)
    return out
