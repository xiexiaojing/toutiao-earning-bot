# 今日头条 Android 赚钱任务自动化

用一台常开的安卓手机跑今日头条 App 的「做任务领金币」：签到、开宝箱、看广告赚钱，
外加创作中心的每日激励任务（发微头条 / 笔记观点 / 视频）。
自动化脚本放在云服务器上定时跑，通过 adb 驱动手机；手机装 Termux 把 adb 端口反向穿到
服务器，所以控制端不需要一直开着电脑。

今日头条的任务中心是自绘界面，`uiautomator dump` 读不到文字，所以一律走
**截图 → 中文 OCR 定位 → 坐标点击**，每一步截图留证。

## 结构

```
ttbot.py                主脚本：签到 / 宝箱 / 看广告，结果记账 + 钉钉通知
creator.py              创作中心每日任务：发视频 / 笔记观点 / 音乐视频
notify.py               钉钉 text 机器人通知（独立实现，无第三方依赖）
setup_server.sh         服务器侧一键安装：platform-tools + RapidOCR + systemd
setup_tunnel_key.py     把手机隧道公钥写进服务器 authorized_keys
tunnel/setup_phone.sh   手机 Termux 一次性引导：openssh + 密钥 + 反向隧道 + 开机保活
tunnel/*.service|timer  systemd 定时任务：08:19 签到+宝箱，12:47/17:33/21:13 各一条广告
probe*.py               手动探测脚本：先把界面结构和坐标摸清楚再写流程
```

## 创作中心每日任务

`python3 ttbot.py creator` 依次跑四个每日任务：

| 任务 | 奖励 | 条件 | 脚本动作 |
|---|---|---|---|
| 发视频记录日常 | 0.2 元 | 视频 ≥5 秒 | 推本地视频到相册（touch 重排序）→ 相册选第一格 → 一键发布 |
| 发优质笔记观点 | 0.2 元 | ≥15 字 + 图或定位 | ADBKeyboard（B64）输文案 → 添加位置（列表第二行）→ 发布 |
| 发日常微头条 | 0.1 元 | 带图或额外编辑 10 字以上 | 同笔记流程，文案取 `MICRO_POOL`（均 >10 字），加定位 |
| 拍音乐特效视频 | 0.3 元 | ≥5 秒 + 音乐/特效 | 相册选视频 → 选择配乐（第一条）→ 一键发布 |

奖励要审核通过才到账，脚本确认的是「已完成 / 审核中」两种状态，不等于钱已到账。

**中文输入**：`adb shell input text` 只支持 ASCII，中文走 ADBKeyboard 广播。
**长串必须用 `ADB_INPUT_B64`**（先 base64 再广播）：`ADB_INPUT_TEXT` 传几十个汉字会被
整条丢掉，2026-12-20 实测 59 字一条都没进去，换成 B64 一次成功。清空输入框用
`ADB_CLEAR_TEXT`，**它会弄丢输入框焦点**，清完要重新点一次输入框再广播。
这个 adb 版本没有 `input keycombination`。

**文案来源**：`creator.py` 里的 `NOTE_POOL`（笔记观点，≥15 字）和 `MICRO_POOL`（微头条，
>10 字），两组分开轮换，避免同一天两条内容一样。

**启动必须清栈**：`force-stop` 后再 `start` 会把上次的任务栈原样恢复——上次停在「豆包」
聊天页，前台就是豆包，`我的` 和底部导航都不在，创作中心永远打不开。`_restart_app()`
用 `--activity-clear-task` 起，并 `dumpsys window` 确认前台是 `activity.MainActivity`，
不是就继续返回。

**视频来源**：`TTBOT_VIDEO_POOL` 环境变量指向的目录（支持多个，用 `:` 分隔）。
不设时默认 `~/.local/share/toutiao-bot/videos-tech`，**只放技术视频**。
旧的 `videos/` 目录混着生活视频，不要用它配 `TTBOT_VIDEO_POOL`。

**只发技术视频**：头条相册按**拍摄时间**排序，不是按推入时间。`push_video()` 推完会
`touch` 一次并重新扫描媒体库，让 `datetaken` 变成当前时间，这条才会排到第一格；
不 touch 的话新推的视频会排在手机自己拍的片段后面，脚本就会点错。
脚本选第一行中间那一格（左边第一格是「拍摄」入口），不点中间靠下的格子。
预览页出现「宝贝 / 萌娃 / 宝宝 / 女儿 / 孩子 / 娃」任一特征词时中止发布并记日志。

## 部署

### 1. 服务器

```bash
sudo TTBOT_PREFIX=/opt/toutiao-bot bash setup_server.sh
```

装完后编辑 `~/.config/toutiao-bot/env`，至少填上钉钉机器人：

```
TTBOT_DINGTALK_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=...
TTBOT_DINGTALK_KEYWORD=通知
```

钉钉自定义机器人如果开了「安全关键字」，正文必须含关键字，否则接口回 `errcode 310000`
且消息被静默丢弃 —— 看起来就像任务没触发。

### 2. 手机

先在手机上打开开发者选项里的 **USB 调试** 和 **USB 安装**（小米/红米在
「开发者选项 → USB 安装」，不开会被 MIUI 拦成 `INSTALL_FAILED_USER_RESTRICTED`）。

```bash
# 电脑上，USB 连着手机
adb devices                      # 确认能看见设备
adb -s <serial> tcpip 5555       # 让手机的 adbd 监听 5555
```

装 Termux（F-Droid 版），在里面：

```bash
export TTBOT_SERVER=user@your-server
bash setup_phone.sh
```

把脚本打印出来的公钥加到服务器：

```bash
cat tunnel_key.pub | ssh user@your-server 'python3 setup_tunnel_key.py -'
```

然后手机里 `bash ~/tunnel.sh >>~/tunnel.log 2>&1 &` 起隧道；服务器上
`adb connect 127.0.0.1:5555` 应能看到设备。想让隧道开机自启，装 Termux:Boot，
`setup_phone.sh` 已经写好 `~/.termux/boot/tunnel`。

### 3. 验证

```bash
python3 ttbot.py signin     # 手动跑一次签到
systemctl list-timers | grep toutiao
```

## 设计取舍

- **广告限速**：一天分三个时段各看一条，不是一次刷满十次。脚本里连跑多条时也是
  3~8 分钟随机间隔。
- **失败必须报出来**：设备不可达、某一步找不到按钮，都写进结果并推钉钉，退出码非 0；
  不会把失败算成「0 次」混进合计。
- **坐标是机型相关的**：`ttbot.py` 里 1080x2340 的固定坐标（任务入口、滑动距离）换机型要重标，
  用 `probe_map.py` 逐屏 OCR 把结构打出来再改。
- **验证码/风控不做绕过**：只做正常界面的点击和等待，遇到验证码直接失败并通知。
- **审核中算成功**：创作中心的任务提交后是「审核中」，审核通过才给钱。脚本把两种状态
  都算成功，但汇报里写明是「已完成」还是「审核中」，不把待审当已到账。
- **发布后不要重启 App 去确认**：发布成功的「分享至」面板盖着的就是创作中心，
  关掉面板读当前页；重启会落到推荐流或第三方页（2026-12-20 落到豆包页），任务行读不到。
- **视频合成要等**：一分钟左右的视频配乐合成加上传实测 1~4 分钟，等待窗口 5 分钟；
  窗口里只打进度变化，不刷屏。

## 和脉脉共用手机

同一部手机还跑脉脉的手机发帖（`~/workspace/小活/maimai-earning-bot`）。两边都会抢前台，
同时跑会互相打断。锁的实现在 `~/workspace/_shared/phone_lock.py`。

- **默认不碰机主的输入法**（2026-12-21 定）：`TT_ALLOW_IME_SWITCH` 不是 1 时不切，
  要输中文的笔记任务会直接失败。显式设 1 才临时借 ADBKeyBoard，退出时原样还回去。
- **头条默认等 10 分钟**（`TTBOT_LOCK_WAIT`）。脉脉发一条只要几十秒，头条的定时任务等得起。
- 等满 10 分钟还拿不到，就报「跳过」并钉钉通知，不会硬抢。返回码 1、`status: busy`。
- 锁是 PID 文件，持有进程死了会被自动接管，不需要手动清。

## 环境

- 服务器：Linux + Python 3.9+，apt/yum 均可；adb 用 Google 官方 platform-tools
- 手机：Android 10+，Termux（F-Droid 版，Google Play 版已停更）
- OCR：RapidOCR（onnxruntime），不依赖 paddlepaddle，服务器上装得动
