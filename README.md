# YouTube Channel Monitor

自动监控 YouTube 频道，有新视频时立即下载到本地，并发送 macOS 桌面通知。

---

## 功能

- 持续运行，按设定间隔（默认 15 分钟）检查所有配置的频道
- 只下载新视频，已下载过的自动跳过
- 每次最多下载 5 个，防止新频道一次拉取全部历史
- 下载完成后发送 macOS 桌面通知
- 日志写入 `logs/monitor.log`

---

## 前置要求

安装 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 和 [ffmpeg](https://ffmpeg.org/)：

**macOS（Homebrew）**
```bash
brew install yt-dlp ffmpeg
```

**Ubuntu / Debian**
```bash
sudo apt install ffmpeg
pip install yt-dlp
```

**Windows**
```bash
winget install yt-dlp ffmpeg
```

安装完成后确认可以运行：
```bash
yt-dlp --version
ffmpeg -version
```

---

## 快速开始

**1. 克隆仓库**
```bash
git clone https://github.com/your-username/youtube-monitor.git
cd youtube-monitor
```

**2. 安装 Python 依赖**

需要 Python 3.10+。

```bash
pip install pyyaml
```

或使用虚拟环境：
```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install pyyaml
```

**3. 编辑配置文件**

复制示例配置并按需修改：
```bash
cp config.yaml.example config.yaml
```

打开 `config.yaml`，至少修改以下两项：

```yaml
# 视频下载到哪里
download_dir: /path/to/your/folder

# 要监控的频道列表
channels:
  - name: "频道名称"
    url: "https://www.youtube.com/@handle"
```

**4. 运行**

```bash
python monitor.py
```

程序会持续运行，按 `Ctrl+C` 停止。

---

## config.yaml 完整说明

```yaml
# 下载目录：新视频存放位置
download_dir: ~/Downloads/youtube

# 检查间隔（分钟）
check_interval_minutes: 15

# 工具路径（可选）：默认自动从 PATH 查找，通常不需要填
# ytdlp_path: /opt/homebrew/bin/yt-dlp
# ffmpeg_path: /opt/homebrew/bin/ffmpeg

channels:
  - name: "Peter Diamandis"
    url: "https://www.youtube.com/@peterdiamandis"

  - name: "Conor Harris"
    url: "https://www.youtube.com/@conorharris"

  # 继续添加更多频道：
  # - name: "频道名称"
  #   url: "https://www.youtube.com/@handle"
```

| 字段 | 必填 | 说明 |
|------|------|------|
| `download_dir` | 是 | 视频保存路径，支持 `~` |
| `check_interval_minutes` | 否 | 检查间隔，默认 15 分钟 |
| `ytdlp_path` | 否 | yt-dlp 可执行文件路径，默认从 PATH 自动查找 |
| `ffmpeg_path` | 否 | ffmpeg 可执行文件路径，默认从 PATH 自动查找 |
| `channels` | 是 | 频道列表，每项包含 `name`（显示用）和 `url` |

---

## 后台运行

**macOS / Linux**

```bash
nohup python monitor.py > /dev/null 2>&1 &
```

或者用 `screen` / `tmux` 保持会话。

**开机自启（macOS launchd）**

创建 `~/Library/LaunchAgents/com.youtube-monitor.plist`，内容参考：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.youtube-monitor</string>
  <key>ProgramArguments</key>
  <array>
    <string>/path/to/youtube-monitor/.venv/bin/python</string>
    <string>/path/to/youtube-monitor/monitor.py</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/path/to/youtube-monitor/logs/monitor.log</string>
  <key>StandardErrorPath</key>
  <string>/path/to/youtube-monitor/logs/monitor.log</string>
</dict>
</plist>
```

然后加载：
```bash
launchctl load ~/Library/LaunchAgents/com.youtube-monitor.plist
```

---

## 文件说明

```
youtube-monitor/
├── monitor.py        # 主程序
├── config.yaml       # 你的配置（不会提交到 Git）
├── config.yaml.example  # 配置模板
├── downloaded.txt    # 已下载视频记录（自动生成）
└── logs/
    └── monitor.log   # 运行日志（自动生成）
```

> `config.yaml` 和 `downloaded.txt` 已加入 `.gitignore`，不会上传到 GitHub。

---

## 常见问题

**Q: 提示找不到 yt-dlp / ffmpeg**

确认已安装并在 PATH 中：
```bash
which yt-dlp
which ffmpeg
```

如果不在 PATH 里，在 `config.yaml` 中填写完整路径：
```yaml
ytdlp_path: /opt/homebrew/bin/yt-dlp
ffmpeg_path: /opt/homebrew/bin/ffmpeg
```

**Q: 如何只监控新视频，不下载历史视频？**

首次运行前，先让程序记录当前所有视频但不下载：
```bash
yt-dlp --download-archive downloaded.txt --skip-download https://www.youtube.com/@handle
```

再启动 `monitor.py`，之后只会下载新发布的视频。

**Q: 通知只在 macOS 上有效吗？**

是的，桌面通知依赖 macOS 的 `osascript`。在 Linux / Windows 上程序正常运行，只是没有通知弹窗。
