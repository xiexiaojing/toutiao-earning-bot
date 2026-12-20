#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""头条号后台登录：常驻浏览器，持续导出干净二维码，扫完保存登录态。

用法（服务器上）：
  PLAYWRIGHT_BROWSERS_PATH=/opt/toutiao-bot/pw-browsers \
  /opt/toutiao-bot/venv/bin/python mp_login.py

行为：
  1. 持久 profile 打开 mp.toutiao.com 登录页，切扫码登录
  2. 二维码是 base64 data URI，直接解码写 qr_latest.png（不含灰色过期遮罩）
  3. 每 10 秒复查；出现「已失效/点击刷新」就点刷新
  4. 登录成功后保存 mp_storage.json（storage_state）并退出码 0
  5. 超时（默认 900 秒）退出码 3
"""
import base64
import os
import re
import sys
import time
from pathlib import Path

BASE = Path("/opt/toutiao-bot")
PROFILE = BASE / "mp_profile"
QR = BASE / "qr_latest.png"
STORAGE = BASE / "mp_storage.json"
LOG = BASE / "mp_login.log"
TIMEOUT = int(os.getenv("MP_LOGIN_TIMEOUT", "1800"))
# 头条的二维码约 5 分钟过期，点「刷新」不一定换新码（实测 src 不变）。
# 直接整页重载最稳：每次重载都会签发一张新码。
RELOAD_EVERY = int(os.getenv("MP_RELOAD_EVERY", "100"))

REFRESH_TEXTS = ("点击刷新", "二维码已失效", "已失效", "刷新二维码")


def log(msg):
    line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def dump_qr(page):
    """从页面里找出 base64 二维码并解码成 PNG，返回字节数。"""
    srcs = []
    for img in page.query_selector_all("img"):
        s = img.get_attribute("src") or ""
        if s.startswith("data:image/png;base64,") and len(s) > 2000:
            srcs.append(s)
    if not srcs:
        canvas = page.query_selector_all("canvas")
        for c in canvas:
            box = c.bounding_box()
            if box and box["width"] >= 80:
                c.screenshot(path=str(QR))
                return QR.stat().st_size
        return 0
    raw = base64.b64decode(srcs[-1].split(",", 1)[1])
    if QR.exists() and QR.read_bytes() == raw:
        return len(raw)
    QR.write_bytes(raw)
    return len(raw)


def maybe_refresh(page):
    for t in REFRESH_TEXTS:
        el = page.query_selector('text=%s' % t)
        if el and el.is_visible():
            try:
                el.click()
                page.wait_for_timeout(2000)
                return t
            except Exception:
                pass
    return None


def logged_in(page):
    url = page.url
    if "profile_v4" in url:
        return True
    try:
        body = page.inner_text("body")[:1500]
    except Exception:
        return False
    return ("作品管理" in body or "收益数据" in body or
            ("创作中心" in body and "登录" not in body[:200]))


def main():
    from playwright.sync_api import sync_playwright

    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/opt/toutiao-bot/pw-browsers")
    PROFILE.mkdir(parents=True, exist_ok=True)
    log("=== 启动登录流程 profile=%s ===" % PROFILE)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PROFILE), headless=True,
            viewport={"width": 1440, "height": 900}, locale="zh-CN",
            user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://mp.toutiao.com/auth/page/login", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(4000)

        if logged_in(page):
            log("已是登录态，直接保存")
            ctx.storage_state(path=str(STORAGE))
            ctx.close()
            return 0

        el = page.query_selector('text=扫码登录')
        if el and el.is_visible():
            el.click()
            page.wait_for_timeout(2500)
            log("切到扫码登录")

        start = time.time()
        last_log = -30
        last_qr_size = 0
        last_reload = start
        while time.time() - start < TIMEOUT:
            if logged_in(page):
                log("登录成功 url=%s" % page.url[:100])
                ctx.storage_state(path=str(STORAGE))
                log("已保存 %s (%d bytes)" % (STORAGE, STORAGE.stat().st_size))
                try:
                    page.goto("https://mp.toutiao.com/profile_v4/", wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(2500)
                    page.screenshot(path=str(BASE / "mp_home.png"), full_page=False)
                    log("首页截图 mp_home.png")
                except Exception as e:
                    log("首页截图失败 %s" % str(e)[:100])
                ctx.close()
                return 0

            # 每 RELOAD_EVERY 秒整页重载一次，拿一张全新的二维码
            if time.time() - last_reload >= RELOAD_EVERY:
                try:
                    page.goto("https://mp.toutiao.com/auth/page/login",
                              wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(3500)
                    el = page.query_selector('text=扫码登录')
                    if el and el.is_visible():
                        el.click()
                        page.wait_for_timeout(2000)
                    last_reload = time.time()
                    log("重载登录页，换新二维码")
                except Exception as e:
                    log("重载失败 %s" % str(e)[:120])

            n = dump_qr(page)
            if n:
                last_qr_size = n

            elapsed = int(time.time() - start)
            if elapsed - last_log >= 30:
                log("等扫码 %ds qr=%dB url=%s" % (elapsed, last_qr_size, page.url[:70]))
                last_log = elapsed
            page.wait_for_timeout(10000)

        log("超时 %d 秒未扫码" % TIMEOUT)
        ctx.close()
        return 3


if __name__ == "__main__":
    sys.exit(main())
