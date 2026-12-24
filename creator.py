#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""头条「创作中心」每日激励任务自动化。

四个每日任务（0 点重置，审核通过后到账）：
  发日常微头条        0.1 元  图文，带图或额外编辑 10 字以上
  发优质笔记观点      0.2 元  ≥15 字，带图或定位
  发视频记录日常      0.2 元  视频 ≥5 秒
  拍音乐特效视频      0.3 元  视频 ≥5 秒且带音乐或特效

流程：创作中心点任务「去完成」→ 相册选视频 / 编辑器输入文案 → 配乐或定位
      → 一键发布 → 关掉「分享至」面板 → 回创作中心确认任务变成「已完成」或「审核中」。

只用 ttbot 的公共能力（adb / 截图 / OCR / 点击），不重复实现。
中文输入走 ADBKeyboard 广播：`input text` 不支持非 ASCII。

坐标按 1080x2340、density 440 标定（2026-12-19 按头条当前版本重新走了一遍）。
"""
import base64
import contextlib
import os
import random
import time
from pathlib import Path

from ttbot import PKG, adb, back, find, log, ocr, shot, swipe, tap

# 1080x2340 固定坐标；换机型要重标
XY = {
    "tab_mine": (968, 2184),
    "creator_entry": (233, 920),
    "splash_skip": (984, 105),
    "album": (866, 1710),
    # 相册第一格（推入的那条排第一；左边第一格是「拍摄」）
    "first_video": (535, 600),
    "publish_btn": (934, 2113),
    "share_close": (1000, 1498),
    "note_editor_input": (400, 396),
    "note_publish": (945, 142),
    "add_location": (160, 1060),
    "music_pick": (570, 160),
    "music_first": (400, 860),
    "music_close": (1000, 624),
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

# 微头条文案池：和笔记分开轮换，避免同一天两条内容重复
MICRO_POOL = [
    "今天读到一句话很有用：写清楚验收标准，比写成什么样更重要。",
    "调试时最贵的一步不是改代码，是先把现象描述准确。",
    "把需求拆成能验证的小步，返工次数会少很多。",
    "工具再多，最后都要落到一个能重复执行的检查清单上。",
    "给 AI 派活和给人派活一样：交代目标、交代边界、交代怎么验收。",
    "文档写得糙，最先被坑的是三个月后的自己。",
]

# 位置列表：第一行「天津市」，第二行「天津市·和平区」，取第二行（2026-12-20 坐标实测）
LOCATION_ROW_Y = 394


def _tap_xy(name):
    x, y = XY[name]
    tap(x, y)


def _dump(tag, tries=1, delay=1.5):
    """截图 + OCR。App 刚启动时第一张常常是 0 字节，允许重试。"""
    for i in range(tries):
        items = ocr(shot(tag))
        if items:
            return items
        if i < tries - 1:
            time.sleep(delay)
    return []


def _tap_text(items, sub, nth=0, what=""):
    hit = find(items, sub, nth)
    if not hit:
        log("  没找到「%s」%s" % (sub, what))
        return False
    tap(hit["x"], hit["y"])
    return True


ADB_IME = "com.android.adbkeyboard/.AdbIME"

# 是否允许临时切走机主的输入法。**默认不切**（2026-12-21 机主要求）：ADBKeyBoard
# 一旦设成默认输入法，她自己就打不了字，而且旧版代码切了不还。
# 只有显式 TT_ALLOW_IME_SWITCH=1 才切一次，且 pid 级兜底保证退出时还回去。
ALLOW_IME_SWITCH = os.getenv("TT_ALLOW_IME_SWITCH") == "1"


def _current_ime():
    return adb("shell", "settings", "get", "secure", "default_input_method").strip()


def _set_ime(ime):
    return "selected" in adb("shell", "ime", "set", ime)


@contextlib.contextmanager
def adb_keyboard():
    """临时借用 ADBKeyBoard 打中文，退出时原样还回去。

    不允许切换时不做任何事——中文压根打不进去，让上层直接失败并说明原因，
    而不是静默把机主的键盘改掉。
    """
    if not ALLOW_IME_SWITCH:
        log("  TT_ALLOW_IME_SWITCH 未开启：不切输入法。中文输入会失败。")
        yield False
        return
    previous = _current_ime()
    adb("shell", "ime", "enable", ADB_IME)
    if not _set_ime(ADB_IME):
        raise RuntimeError("切不到 ADBKeyBoard：%s" % ADB_IME)
    try:
        yield True
    finally:
        if previous and previous != ADB_IME:
            if _set_ime(previous):
                log("  输入法已还回去：%s" % previous)
            else:
                log("  切回 %s 失败，请在设置里手动选回" % previous)


def input_text(text):
    """用 ADBKeyboard 输入中文。调用方负责用 adb_keyboard() 包住。

    长中文串走 ADB_INPUT_TEXT 会被截断或整条丢掉（2026-12-20 实测 59 字一条没进去），
    改用 ADB_INPUT_B64；短串 TEXT 正常，但统一走 B64 省得两套路径各坏一次。
    """
    b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
    adb("shell", "am", "broadcast", "-a", "ADB_INPUT_B64", "--es", "msg", b64)
    time.sleep(1.5)


def _typed(items, text):
    """编辑器里是否已出现文案：按三段锚点判断，容忍 OCR 单字误识。"""
    flat = " ".join(i["text"] for i in items).replace(" ", "")
    if "说点什么" in flat:
        return False
    n = len(text)
    anchors = [text[:6], text[n // 2:n // 2 + 6], text[-6:]]
    hits = sum(1 for a in anchors if a and a in flat)
    return hits >= 2


def clear_text():
    adb("shell", "am", "broadcast", "-a", "ADB_CLEAR_TEXT")
    time.sleep(0.8)


def _foreground():
    out = adb("shell", "dumpsys", "window")
    for line in out.splitlines():
        if "mCurrentFocus" in line:
            return line
    return ""


def _restart_app():
    """清栈启动头条，停在主界面。

    只 force-stop 再 start 不够：Android 会把上次的任务栈（比如「豆包」聊天页）原样恢复，
    结果前台根本不是主界面，「我的」和底部导航都不在。用 CLEAR_TASK 起，再轮询前台。

    前台迟迟不切时**重新拉一次**，不要按返回键：返回只是把当前前台（微信、桌面或其他
    App）越退越远，头条还是起不来。2026-12-21 就是连退三次失败。
    """
    for attempt in range(3):
        adb("shell", "am", "force-stop", PKG)
        time.sleep(1.5)
        adb("shell", "am", "start", "--activity-clear-task", "-n", "%s/.activity.MainActivity" % PKG)
        for _ in range(6):
            time.sleep(1.5)
            if "activity.MainActivity" in _foreground():
                return True
        log("  第 %d 次拉起没进主界面：%s" % (attempt + 1, _foreground()[-90:]))
    return False


def dismiss_popups(attempts=3):
    """关掉开屏广告和运营弹窗（跳过广告 / 我知道了 / 直接退出）。"""
    items = _dump("creator_popup", tries=4, delay=2.0)
    for _ in range(attempts):
        texts = " ".join(i["text"] for i in items)
        hit = False
        for label in ("跳过广告", "我知道了", "直接退出"):
            if label in texts and _tap_text(items, label):
                hit = True
                time.sleep(1.5)
                items = _dump("creator_popup_after", tries=2, delay=1.5)
                break
        if not hit:
            break
    return items


def open_creator():
    """重启 App → 我的 → 创作中心。开屏广告会挡住，先关掉。"""
    if not _restart_app():
        log("  头条没回到主界面")
        return False
    dismiss_popups()
    _tap_xy("tab_mine")
    time.sleep(2.5)
    for _ in range(3):
        items = _dump("creator_mine", tries=2, delay=2.0)
        if items:
            break
        time.sleep(3.0)
    if not _tap_text(items, "创作中心"):
        _tap_xy("creator_entry")
    time.sleep(4.0)
    for _ in range(3):
        items = _dump("creator_home", tries=2, delay=2.0)
        if "激励任务" in " ".join(i["text"] for i in items):
            return True
        log("  创作中心还在加载，重试")
        time.sleep(4.0)
    return False


def scroll_to_task(items, keyword="发视频记录日常", tries=4):
    """把任务行滚到屏幕内，返回 (items, 是否找到)。"""
    for _ in range(tries):
        got = find(items, keyword)
        if got and 300 < got["y"] < 2000:
            return items, True
        swipe(540, 1800, 540, 900, 600)
        time.sleep(1.8)
        items = _dump("creator_task")
    return items, bool(find(items, keyword))


def task_row(items, keyword):
    row = find(items, keyword)
    if not row:
        return None, ""
    near = [i for i in items if abs(i["y"] - row["y"]) < 90]
    return row, " ".join(i["text"] for i in near)


def task_done(items, keyword="发视频记录日常"):
    """任务行附近是不是「已完成」或「审核中」。"""
    row, joined = task_row(items, keyword)
    if not row:
        return None
    if "已完成" in joined or "审核中" in joined:
        return True
    if "去完成" in joined:
        return False
    return None


def tap_task_start(items, keyword):
    """点该任务行右侧的「去完成」。

    页面上同时有多行「去完成」，必须按任务行的 y 就近取，不能取第一个。
    """
    row, _ = task_row(items, keyword)
    if not row:
        log("  没找到任务行「%s」" % keyword)
        return False
    cands = [i for i in items if "去完成" in i["text"] and abs(i["y"] - row["y"]) < 130]
    if cands:
        tap(cands[0]["x"], cands[0]["y"])
        return True
    if find(items, "去完成"):
        log("  「%s」行附近没有「去完成」，可能已经完成" % keyword)
    return False


def push_video(path):
    """推到手机相册，改 mtime 并触发媒体扫描。

    头条相册按拍摄时间排序，直接 push 的新文件会排在后面；
    touch 一次让 datetaken 变成现在，重新扫描后就排第一格。
    """
    remote = "/sdcard/Movies/%s" % Path(path).name
    log("  推视频 %s -> %s" % (Path(path).name, remote))
    adb("push", str(path), remote, timeout=600)
    adb("shell", "touch", remote)
    adb("shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
        "-d", "file://%s" % remote)
    time.sleep(2)
    return remote


def open_album():
    """相机页 -> 相册。相册按时间倒序，第一格就是刚推入的技术视频。"""
    items = dismiss_popups()
    if not _tap_text(items, "相册"):
        _tap_xy("album")
    time.sleep(2.5)
    dismiss_popups()
    time.sleep(1.0)
    return _dump("creator_album")


def pick_first_video():
    """相册第一格 -> 预览页。

    不点中间靠下的格子：那可能是手机主人自己的视频。
    第一行中间格是「最新一条」，左边第一格是「拍摄」入口。
    """
    _tap_xy("first_video")
    time.sleep(3.5)
    return _dump("creator_preview")


# 家里人视频的特征词：预览页出现这些就中止，不发布
PRIVATE_HINTS = ("宝贝", "萌娃", "宝宝", "女儿", "孩子", "娃")


def looks_private(items):
    joined = " ".join(i["text"] for i in items)
    return [h for h in PRIVATE_HINTS if h in joined]


def publish_and_wait(items, seconds=300):
    """点一键发布 → 等合成/上传完成，出现「发布成功」即算提交。

    一分钟左右的视频合成加上传实测要 2~4 分钟，窗口给到 5 分钟。
    """
    if not _tap_text(items, "一键发布") and not _tap_text(items, "发布"):
        _tap_xy("publish_btn")
    time.sleep(6.0)

    deadline = time.time() + seconds
    last = ""
    while time.time() < deadline:
        items = _dump("creator_upload")
        texts = " ".join(i["text"] for i in items)
        if "发布成功" in texts or "分享至" in texts:
            log("  上传完成")
            return True, items
        pct = [i["text"] for i in items if "%" in i["text"]]
        cur = (pct[0] if pct else "") + (" 合成中" if "合成中" in texts else "")
        if cur and cur != last:
            log("  还在合成/上传… %s" % cur)
            last = cur
        time.sleep(8)
    return False, _dump("creator_upload_timeout")


def close_share(items):
    if find(items, "分享至"):
        _tap_xy("share_close")
        time.sleep(1.5)
        return _dump("creator_after_share", tries=2, delay=1.5)
    return items


def verify_task(state, keyword, state_key, items=None):
    """确认任务状态。

    发布成功后「分享至」面板就盖在创作中心上，关掉面板这一页本身就是创作中心，
    直接读它，不用重启 App——重启会落到推荐流或第三方页，看不到任务行。
    """
    if items is not None:
        texts = " ".join(i["text"] for i in items)
        if "激励任务" not in texts:
            time.sleep(2.0)
            items = _dump("creator_verify", tries=2, delay=2.0)
            texts = " ".join(i["text"] for i in items)
        if "激励任务" in texts:
            items, found = scroll_to_task(items, keyword, tries=3)
            done = task_done(items, keyword) if found else None
            log("  任务「%s」状态：%s" % (keyword, {True: "已完成/审核中", False: "仍待完成", None: "无法判断"}[done]))
            if done:
                state[state_key] = time.strftime("%Y-%m-%d")
            return done
        log("  当前页不是创作中心，重启确认")
    if not open_creator():
        log("  创作中心打不开，无法确认任务状态")
        return None
    items = _dump("creator_verify")
    items, found = scroll_to_task(items, keyword, tries=3)
    done = task_done(items, keyword) if found else None
    log("  任务「%s」状态：%s" % (keyword, {True: "已完成/审核中", False: "仍待完成", None: "无法判断"}[done]))
    if done:
        state[state_key] = time.strftime("%Y-%m-%d")
    return done


def _prepare_video_task(keyword, state, state_key, video_idx_key):
    """三个视频任务的公共前半段：找任务 → 推视频 → 去完成 → 选片 → 私密校验。

    返回 (items, already_done)。items 为 None 表示没法继续；already_done 为 True
    表示今天已经做过，调用方按成功处理。
    """
    items = _dump("creator_home")
    items, found = scroll_to_task(items, keyword)
    if not found:
        log("  没找到「%s」任务行" % keyword)
        return None, False

    if task_done(items, keyword):
        log("  今天已完成，跳过")
        state[state_key] = time.strftime("%Y-%m-%d")
        return None, True

    pool = video_pool()
    if not pool:
        log("  视频池为空：配 TTBOT_VIDEO_POOL 指向竖屏 mp4 目录")
        return None, False
    idx = state.get(video_idx_key, 0) % len(pool)
    video = pool[idx]
    state[video_idx_key] = (idx + 1) % len(pool)
    log("  用第 %d/%d 条：%s" % (idx + 1, len(pool), video.name))

    # 先推视频再进相机页：相机页的相册列表在进入时才加载，后推会拿到旧顺序
    push_video(video)

    if not tap_task_start(items, keyword):
        return None, False
    time.sleep(3.0)

    open_album()
    items = pick_first_video()
    if not items:
        log("  预览页没出来")
        return None, False
    log("  预览页：%s" % [i["text"] for i in items][:12])
    hints = looks_private(items)
    if hints:
        log("  预览页命中私密特征词 %s，中止发布（预期是技术视频 %s）" % (hints, video.name))
        back()
        return None, False
    return items, False


def cmd_creator_video(state):
    """发视频记录日常（0.2 元）。"""
    log("=== 创作中心：发视频记录日常 ===")
    keyword = "发视频记录日常"
    if not open_creator():
        log("  创作中心打不开")
        return False

    items, already = _prepare_video_task(keyword, state, "creator_video_done", "creator_video_idx")
    if already:
        return True
    if items is None:
        return False

    ok, items = publish_and_wait(items)
    if not ok:
        log("  上传超时，屏幕：%s" % [i["text"] for i in items][:15])
        return False
    items = close_share(items)
    return bool(verify_task(state, keyword, "creator_video_done", items))


def cmd_creator_music(state):
    """拍音乐特效视频（0.3 元）：相册选视频 + 配乐。"""
    log("=== 创作中心：拍音乐特效视频 ===")
    keyword = "拍音乐特效视频"
    if not open_creator():
        log("  创作中心打不开")
        return False

    items, already = _prepare_video_task(keyword, state, "creator_music_done", "creator_music_idx")
    if already:
        return True
    if items is None:
        return False

    if not _tap_text(items, "选择配乐"):
        log("  预览页没有「选择配乐」按钮，屏幕：%s" % [i["text"] for i in items][:12])
        return False
    time.sleep(4.0)
    items = _dump("creator_music_panel")
    # 配乐面板：第一行是「@xxx创作的原声」，点它
    if "创作的原声" in " ".join(i["text"] for i in items):
        _tap_text(items, "创作的原声")
    else:
        _tap_xy("music_first")
    time.sleep(5.0)
    items = _dump("creator_music_selected")
    if "配乐" in " ".join(i["text"] for i in items):
        _tap_xy("music_close")
        time.sleep(2.0)
        items = _dump("creator_preview2")
    log("  配乐已选")

    ok, items = publish_and_wait(items)
    if not ok:
        log("  上传超时")
        return False
    items = close_share(items)
    return bool(verify_task(state, keyword, "creator_music_done", items))


def _compose_text_post(keyword, state, state_key, idx_key, user_text, need_location=True):
    """笔记观点和微头条共用：任务行 → 编辑器 → 输文案 → 加定位 → 发布 → 确认。

    两条任务进的是同一个编辑器，只是顶部横幅文案不同（笔记 ≥15 字 + 图或定位，
    微头条 带图或额外编辑 10 字以上），所以流程完全一样。
    """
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
        state[state_key] = time.strftime("%Y-%m-%d")
        return True

    idx = state.get(idx_key, 0) % len(user_text)
    text = user_text[idx]
    state[idx_key] = (idx + 1) % len(user_text)
    log("  用第 %d/%d 条文案（%d 字）" % (idx + 1, len(user_text), len(text)))

    if not tap_task_start(items, keyword):
        return False
    time.sleep(3.0)
    dismiss_popups()

    # 点输入区输入文案：编辑器偶发不接管输入焦点，广播后没效果就重点再输
    items = _dump("creator_note_editor")
    if not _tap_text(items, "说点什么"):
        _tap_xy("note_editor_input")
    time.sleep(2.0)
    entered = False
    with adb_keyboard() as can_type:
        if not can_type:
            log("  不允许切输入法（TT_ALLOW_IME_SWITCH 未设为 1），输入中文会失败")
            return False
        for attempt in range(3):
            # ADB_CLEAR_TEXT 会把输入框焦点弄丢，清完必须再点一次才收得到广播
            clear_text()
            _tap_text(items, "说点什么") or _tap_xy("note_editor_input")
            time.sleep(2.0)
            input_text(text)
            time.sleep(1.5)
            items = _dump("creator_note_typed")
            if _typed(items, text):
                entered = True
                break
            log("  文案没输进去（第 %d 次），重新点输入区" % (attempt + 1))
            if "说点什么" in " ".join(i["text"] for i in items):
                _tap_text(items, "说点什么") or _tap_xy("note_editor_input")
                time.sleep(2.0)
    if not entered:
        log("  文案没输进去，屏幕：%s" % [i["text"] for i in items][:15])
        return False
    log("  文案已输入")

    if need_location:
        # 添加位置（满足「带图或定位」）：点行右端箭头进列表，第一行是城市、第二行「天津市·和平区」
        loc_row = find(items, "添加位置")
        if loc_row:
            tap(980, loc_row["y"])
        else:
            _tap_xy("add_location")
        time.sleep(3.0)
        items = _dump("creator_note_location")
        for _ in range(4):
            if "正在加载" not in " ".join(i["text"] for i in items):
                break
            time.sleep(3.0)
            items = _dump("creator_note_location")
        if find(items, "所在位置"):
            tap(300, LOCATION_ROW_Y)
        time.sleep(3.0)
        items = _dump("creator_note_pub")
        loc_row = find(items, "添加位置")
        # 选上之后，右侧会出现「天津市·和平区 ×」这类文字
        picked = any(loc_row and abs(i["y"] - loc_row["y"]) < 40 and i["x"] > 500 for i in items)
        if not picked:
            log("  位置没选上，屏幕：%s" % [i["text"] for i in items][:15])
            return False

    # 发布
    if not _tap_text(items, "发布"):
        _tap_xy("note_publish")
    time.sleep(6.0)
    items = _dump("creator_note_result")
    texts = " ".join(i["text"] for i in items)
    if "发布成功" not in texts and "分享至" not in texts:
        log("  发布结果不明，屏幕：%s" % [i["text"] for i in items][:15])
        return False
    log("  已提交")
    items = close_share(items)

    return bool(verify_task(state, keyword, state_key, items))


def cmd_creator_note(state):
    """发优质笔记观点（0.2 元）：≥15 字 + 定位。"""
    log("=== 创作中心：发优质笔记观点 ===")
    return _compose_text_post("发优质笔记观点", state, "creator_note_done",
                             "creator_note_idx", NOTE_POOL)


def cmd_creator_micro(state):
    """发日常微头条（0.1 元）：带图或额外编辑 10 字以上。"""
    log("=== 创作中心：发日常微头条 ===")
    return _compose_text_post("发日常微头条", state, "creator_micro_done",
                             "creator_micro_idx", MICRO_POOL)


def cmd_creator(state):
    """按顺序跑创作中心四个每日任务。"""
    results = {}
    for name, fn in (("video", cmd_creator_video),
                     ("note", cmd_creator_note),
                     ("micro", cmd_creator_micro),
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


def cmd_creator_today(state, names):
    """只跑指定任务（补做某几项时用）。"""
    fns = {"video": cmd_creator_video, "note": cmd_creator_note,
           "micro": cmd_creator_micro, "music": cmd_creator_music}
    results = {}
    for name in names:
        try:
            results[name] = fns[name](state)
        except Exception as e:
            log("%s 异常：%s" % (name, str(e)[:150]))
            results[name] = False
        time.sleep(random.uniform(4, 8))
    log("=== 创作中心汇总（%s）===" % ",".join(names))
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
