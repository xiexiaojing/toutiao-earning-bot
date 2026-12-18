#!/data/data/com.termux/files/usr/bin/bash
# 手机 Termux 一次性引导：装 openssh、生成隧道密钥、建反向隧道、设开机保活
#
# 用法（Termux 里）：
#   export TTBOT_SERVER=user@your-server.example.com
#   bash setup_phone.sh
#
# 作用：把手机的 adb 端口（127.0.0.1:5555）反向穿到服务器，服务器上
# `adb connect 127.0.0.1:5555` 就能驱动这台手机，Mac 可以关机。
set -e

SERVER="${TTBOT_SERVER:-}"
PORT="${TTBOT_TUNNEL_PORT:-5555}"
KEY="$HOME/.ssh/id_tunnel"

if [ -z "$SERVER" ]; then
  echo "缺环境变量 TTBOT_SERVER，例如：export TTBOT_SERVER=root@1.2.3.4"
  exit 1
fi

echo "== 1. 装 openssh =="
pkg install -y openssh

echo "== 2. 生成隧道密钥（专用、无密码） =="
mkdir -p "$HOME/.ssh" && chmod 700 "$HOME/.ssh"
if [ ! -f "$KEY" ]; then
  ssh-keygen -t ed25519 -N "" -f "$KEY" -C "termux-tunnel@$(date +%F)"
fi
echo "----- 把这行公钥加到服务器的 ~/.ssh/authorized_keys -----"
cat "$KEY.pub"
echo "----------------------------------------------------------"

echo "== 3. 隧道脚本 =="
cat > "$HOME/tunnel.sh" <<EOS
#!/data/data/com.termux/files/usr/bin/bash
# 反向隧道：服务器 127.0.0.1:$PORT -> 手机 127.0.0.1:5555
SERVER=$SERVER
PORT=$PORT
KEY=$KEY
while true; do
  echo "[\$(date '+%F %T')] 连接 \$SERVER"
  ssh -i "\$KEY" -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 \\
      -o ServerAliveCountMax=3 -R \$PORT:127.0.0.1:5555 "\$SERVER" -N
  echo "[\$(date '+%F %T')] 断开，10 秒后重连"
  sleep 10
done
EOS
chmod +x "$HOME/tunnel.sh"

echo "== 4. 开机自启（需装 Termux:Boot） =="
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/tunnel" <<'EOB'
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
bash $HOME/tunnel.sh >>$HOME/tunnel.log 2>&1 &
EOB
chmod +x "$HOME/.termux/boot/tunnel"

echo "== 完成。手动启动：bash ~/tunnel.sh >>~/tunnel.log 2>&1 & =="
echo "== 别忘了在手机开发者选项里打开 USB 调试，并先执行一次 adb tcpip 5555 =="
