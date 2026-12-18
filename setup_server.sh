#!/usr/bin/env bash
# 服务器侧安装：adb + 中文 OCR + systemd 定时任务
#
# 需要 root 或能写 /opt 的用户。装完把 ~/.config/toutiao-bot/env 里的
# TTBOT_DINGTALK_WEBHOOK / TTBOT_DINGTALK_KEYWORD 填上。
set -euo pipefail

PREFIX="${TTBOT_PREFIX:-/opt/toutiao-bot}"
ADBDIR="${TTBOT_ADBDIR:-/opt/android-tools}"

echo "== 1. 目录 =="
mkdir -p "$PREFIX" "$PREFIX/shots"

echo "== 2. Android platform-tools =="
if [ ! -x "$ADBDIR/platform-tools/adb" ]; then
  mkdir -p "$ADBDIR"
  cd "$ADBDIR"
  curl -fL --retry 3 -o pt.zip https://dl.google.com/android/repository/platform-tools-latest-linux.zip
  unzip -oq pt.zip
fi
"$ADBDIR/platform-tools/adb" version | head -1

echo "== 3. Python venv + RapidOCR =="
[ -d "$PREFIX/venv" ] || python3 -m venv "$PREFIX/venv"
"$PREFIX/venv/bin/pip" install -q rapidocr_onnxruntime pillow
"$PREFIX/venv/bin/python" -c 'from rapidocr_onnxruntime import RapidOCR; print("rapidocr ok")'

echo "== 4. 配置目录 =="
mkdir -p ~/.config/toutiao-bot
if [ ! -f ~/.config/toutiao-bot/env ]; then
  cat > ~/.config/toutiao-bot/env <<'EOF'
# 钉钉自定义机器人 webhook（留空则不通知）
TTBOT_DINGTALK_WEBHOOK=
# 机器人安全关键字（正文不含时自动补在开头）
TTBOT_DINGTALK_KEYWORD=通知
TTBOT_SERIAL=127.0.0.1:5555
EOF
  chmod 600 ~/.config/toutiao-bot/env
  echo "已生成 ~/.config/toutiao-bot/env，记得填 webhook"
fi

echo "== 5. adb 授权密钥（从已授权过的机器拷，或连上后手机上点允许） =="
echo "   ~/.android/adbkey 没有时，第一次 adb connect 会在手机弹授权框。"

echo "== 6. systemd =="
for f in "$PREFIX"/tunnel/*.service "$PREFIX"/tunnel/*.timer; do
  [ -f "$f" ] && cp "$f" /etc/systemd/system/
done
systemctl daemon-reload
for t in toutiao-daily toutiao-ads1 toutiao-ads2 toutiao-ads3; do
  [ -f "/etc/systemd/system/$t.timer" ] && systemctl enable --now "$t.timer" && echo "已启用 $t.timer"
done

echo "== 完成：systemctl list-timers | grep toutiao =="
