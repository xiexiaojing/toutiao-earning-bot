#!/bin/bash
# 服务器上：重启头条号扫码登录进程
cd /opt/toutiao-bot || exit 1
pkill -f "[m]p_login.py" 2>/dev/null
sleep 1
rm -f qr_latest.png mp_login.log mp_storage.json
nohup env PLAYWRIGHT_BROWSERS_PATH=/opt/toutiao-bot/pw-browsers \
  ./venv/bin/python mp_login.py > mp_login.out 2>&1 &
sleep 25
echo "--- log ---"
tail -5 mp_login.log
echo "--- qr ---"
ls -l qr_latest.png 2>/dev/null || echo "no qr yet"
echo "--- proc ---"
pgrep -f "[m]p_login.py" | head -2 || echo "not running"
