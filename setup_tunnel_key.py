#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把手机 Termux 的隧道公钥加进服务器 authorized_keys（一次性）。

用法：setup_tunnel_key.py <公钥文件或直接用管道>
  cat tunnel_key.pub | ./setup_tunnel_key.py -
"""
import os
import sys
from pathlib import Path

AUTH = Path(os.getenv("TTBOT_SSH_AUTH_KEYS", Path.home() / ".ssh" / "authorized_keys"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src = sys.argv[1]
    key = sys.stdin.read() if src == "-" else Path(src).read_text(encoding="utf-8")
    key = key.strip()
    if not key.startswith(("ssh-", "ecdsa-", "sk-")):
        print("不是公钥格式：%s" % key[:60])
        return 1
    AUTH.parent.mkdir(parents=True, exist_ok=True)
    existing = AUTH.read_text(encoding="utf-8") if AUTH.exists() else ""
    if key in existing:
        print("已存在，跳过")
        return 0
    with AUTH.open("a", encoding="utf-8") as f:
        if existing and not existing.endswith("\n"):
            f.write("\n")
        f.write(key + "\n")
    os.chmod(AUTH, 0o600)
    print("已写入 %s" % AUTH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
