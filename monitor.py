"""
YouTube 监控脚本
- 检查 config.yaml 中的频道，下载新视频到 download_dir
- GeekLink 的「监控文件夹」功能会自动检测并处理新视频
- 下载完成后发送 macOS 桌面通知
"""

import re
import sys
import shutil
import time
import subprocess
import logging
from pathlib import Path

import yaml

# ──────────────────────────────────────────────
# 路径常量
# ──────────────────────────────────────────────
PROJECT_DIR = Path(__file__).parent
CONFIG_FILE = PROJECT_DIR / "config.yaml"
ARCHIVE_FILE = PROJECT_DIR / "downloaded.txt"
LOG_FILE = PROJECT_DIR / "logs" / "monitor.log"

# ──────────────────────────────────────────────
# 日志
# ──────────────────────────────────────────────
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# 工具函数
# ──────────────────────────────────────────────
def notify(message: str):
    """发送 macOS 桌面通知。"""
    script = f'display notification "{message}" with title "极客连字幕工厂"'
    try:
        subprocess.run(["osascript", "-e", script], check=False)
    except Exception as e:
        log.warning(f"通知发送失败: {e}")


# ──────────────────────────────────────────────
# 下载
# ──────────────────────────────────────────────
def download_channel(channel: dict, download_dir: Path, ytdlp: str, ffmpeg: str) -> list[Path]:
    """
    下载频道最新视频，返回本次新下载的文件路径列表。
    通过「下载前后目录快照对比」识别新文件。
    使用 --break-on-existing 遇到已下载的视频立即停止，避免翻历史。
    """
    before = set(download_dir.glob("*.mp4"))

    cmd = [
        ytdlp,
        "--download-archive", str(ARCHIVE_FILE),
        "--output", str(download_dir / "%(uploader)s_%(title).80s_%(id)s.%(ext)s"),
        "--format", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format", "mp4",
        "--ffmpeg-location", ffmpeg,
        "--break-on-existing",   # 遇到已下载过的视频就停，不再往前翻历史
        "--max-downloads", "5",  # 兜底：单次最多下 5 个，防止新频道一次下完整个历史
        "--no-warnings",
        "--no-progress",         # 不显示滚动进度条，只打关键事件行
        channel["url"],
    ]

    log.info(f"  运行 yt-dlp: {channel['url']}")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            log.info(f"  {line}")
    returncode = proc.wait()

    if returncode not in (0, 1, 101):  # 1 = 部分失败，101 = --max-downloads 触发，均正常
        log.warning(f"  yt-dlp 退出码 {returncode}")

    after = set(download_dir.glob("*.mp4"))
    # 过滤掉 yt-dlp 的中间文件（.f123.mp4 片段、.temp.mp4 临时文件）
    _tmp = re.compile(r'\.(f\d+|temp)\.mp4$')
    new_files = sorted(f for f in (after - before) if not _tmp.search(f.name))
    return new_files


# ──────────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────────
def run_once(config: dict):
    """检查一轮所有频道，下载新视频。"""
    download_dir = Path(config["download_dir"]).expanduser()
    download_dir.mkdir(parents=True, exist_ok=True)
    channels = config.get("channels", [])

    ytdlp  = config.get("ytdlp_path")  or shutil.which("yt-dlp")  or "yt-dlp"
    ffmpeg = config.get("ffmpeg_path") or shutil.which("ffmpeg")   or "ffmpeg"

    if not channels:
        log.warning("config.yaml 中没有配置任何频道")
        return

    all_new: list[Path] = []
    for ch in channels:
        log.info(f"检查频道: {ch['name']} ({ch['url']})")
        new_files = download_channel(ch, download_dir, ytdlp, ffmpeg)
        if new_files:
            log.info(f"  新视频 {len(new_files)} 个: {[f.name for f in new_files]}")
            all_new.extend(new_files)
        else:
            log.info("  无新视频")

    if all_new:
        log.info(f"共下载 {len(all_new)} 个新视频，GeekLink 监控文件夹将自动处理")
        notify(f"下载了 {len(all_new)} 个新视频，GeekLink 正在自动处理中")
    else:
        log.info("所有频道均无新视频")


def main():
    if not CONFIG_FILE.exists():
        log.error(f"配置文件不存在: {CONFIG_FILE}")
        sys.exit(1)

    log.info("=" * 50)
    log.info("YouTube 监控启动（持续运行模式）")

    while True:
        config = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8"))
        interval = int(config.get("check_interval_minutes", 15))

        log.info("-" * 40)
        run_once(config)
        log.info(f"下次检查在 {interval} 分钟后，如需修改请编辑 config.yaml")
        time.sleep(interval * 60)


if __name__ == "__main__":
    main()
