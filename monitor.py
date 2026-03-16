"""
YouTube 监控脚本
- 检查 config.yaml 中的频道，下载新视频到 download_dir
- 调用 GeekLink API 导入并触发语音识别+翻译（英文→中文）
- 完成后发送 macOS 桌面通知
"""

import os
import re
import sys
import json
import time
import subprocess
import logging
from datetime import datetime
from pathlib import Path

import requests
import yaml

# ──────────────────────────────────────────────
# 路径常量
# ──────────────────────────────────────────────
PROJECT_DIR = Path(__file__).parent
CONFIG_FILE = PROJECT_DIR / "config.yaml"
ARCHIVE_FILE = PROJECT_DIR / "downloaded.txt"
LOG_FILE = PROJECT_DIR / "logs" / "monitor.log"
PORT_FILE = Path.home() / ".geeklink" / "port"
YTDLP = "/opt/homebrew/bin/yt-dlp"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

# 固定翻译参数：英文 → 中文，base 模型，本地离线翻译
SPEECH_TRANSLATE_PARAMS = {
    "whisper_model": "base",
    "source_language": "en",
    "target_language": "zh-CN",
    "translator": "local",
    "quick_view_mode": False,
}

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
    title = "极客连字幕工厂"
    script = f'display notification "{message}" with title "{title}"'
    try:
        subprocess.run(["osascript", "-e", script], check=False)
    except Exception as e:
        log.warning(f"通知发送失败: {e}")


def get_geeklink_base() -> str | None:
    """从端口文件读取 GeekLink 服务地址。"""
    if not PORT_FILE.exists():
        return None
    try:
        port = int(PORT_FILE.read_text().strip())
        return f"http://127.0.0.1:{port}"
    except Exception:
        return None


def is_geeklink_online(base_url: str) -> bool:
    """检查 GeekLink 是否在线。"""
    try:
        resp = requests.get(f"{base_url}/api/check-update", timeout=3)
        return resp.status_code < 500
    except Exception:
        return False


# ──────────────────────────────────────────────
# 下载
# ──────────────────────────────────────────────
def download_channel(channel: dict, download_dir: Path, playlist_end: int) -> list[Path]:
    """
    下载频道最新视频，返回本次新下载的文件路径列表。
    通过「下载前后目录快照对比」识别新文件。
    """
    before = set(download_dir.glob("*.mp4"))

    cmd = [
        YTDLP,
        "--download-archive", str(ARCHIVE_FILE),
        "--output", str(download_dir / "%(uploader)s_%(title).80s_%(id)s.%(ext)s"),
        "--format", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format", "mp4",
        "--ffmpeg-location", FFMPEG,
        "--playlist-end", str(playlist_end),
        "--no-warnings",
        channel["url"],
    ]

    log.info(f"  运行 yt-dlp: {channel['url']}")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode not in (0, 1):  # 1 = 部分失败（如私有视频），仍继续
        log.warning(f"  yt-dlp 退出码 {result.returncode}: {result.stderr[:300]}")

    after = set(download_dir.glob("*.mp4"))
    # 过滤掉 yt-dlp 的中间文件（.f123.mp4 片段、.temp.mp4 临时文件）
    _tmp = re.compile(r'\.(f\d+|temp)\.mp4$')
    new_files = sorted(f for f in (after - before) if not _tmp.search(f.name))
    return new_files


# ──────────────────────────────────────────────
# GeekLink API
# ──────────────────────────────────────────────
def import_videos(base_url: str, video_paths: list[Path]) -> bool:
    """逐个把视频文件上传到 GeekLink（每次一个，避免超过 Flask 大小限制）。"""
    success = 0
    for p in video_paths:
        try:
            with open(p, "rb") as fh:
                resp = requests.post(
                    f"{base_url}/api/import",
                    files=[("files", (p.name, fh, "video/mp4"))],
                    timeout=300,
                )
            data = resp.json()
            if not data.get("ok"):
                log.error(f"  导入失败 {p.name}: {data}")
            else:
                log.info(f"  导入成功: {p.name}")
                success += 1
        except Exception as e:
            log.error(f"  导入异常 {p.name}: {e}")

    log.info(f"  共导入 {success}/{len(video_paths)} 个视频")
    return success > 0


def start_task(base_url: str) -> str | None:
    """启动语音识别+翻译任务，返回 task_id。"""
    try:
        resp = requests.post(
            f"{base_url}/api/task_start/speech_translate",
            json=SPEECH_TRANSLATE_PARAMS,
            timeout=30,
        )
        data = resp.json()
        if not data.get("ok"):
            log.error(f"  任务启动失败: {data}")
            return None
        task_id = data["task_id"]
        log.info(f"  任务已启动: {task_id}")
        return task_id
    except Exception as e:
        log.error(f"  任务启动异常: {e}")
        return None


def poll_task(base_url: str, task_id: str, timeout: int = 7200) -> str:
    """轮询任务状态直到完成，返回最终 status。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            data = requests.get(f"{base_url}/api/task/{task_id}", timeout=10).json()
            status = data.get("status", "")
            progress = data.get("progress", 0)
            log.info(f"  进度: {progress:.0f}% [{status}]")
            if status in ("finished", "error", "cancelled"):
                return status
        except Exception as e:
            log.warning(f"  轮询异常（重试）: {e}")
        time.sleep(15)
    return "timeout"


# ──────────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────────
def main():
    log.info("=" * 50)
    log.info("YouTube 监控脚本启动")

    # 读配置
    if not CONFIG_FILE.exists():
        log.error(f"配置文件不存在: {CONFIG_FILE}")
        sys.exit(1)
    config = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8"))

    download_dir = Path(config["download_dir"]).expanduser()
    download_dir.mkdir(parents=True, exist_ok=True)
    playlist_end = config.get("playlist_end", 5)
    channels = config.get("channels", [])

    if not channels:
        log.warning("config.yaml 中没有配置任何频道，退出")
        return

    # 检查 GeekLink
    base_url = get_geeklink_base()
    geeklink_online = bool(base_url and is_geeklink_online(base_url))
    if not geeklink_online:
        log.warning("⚠️  GeekLink 未运行，本次只下载视频，不触发处理")

    # 逐个频道下载新视频
    all_new: list[Path] = []
    for ch in channels:
        log.info(f"检查频道: {ch['name']} ({ch['url']})")
        new_files = download_channel(ch, download_dir, playlist_end)
        if new_files:
            log.info(f"  新视频 {len(new_files)} 个: {[f.name for f in new_files]}")
            all_new.extend(new_files)
        else:
            log.info("  无新视频")

    if not all_new:
        log.info("所有频道均无新视频，退出")
        return

    log.info(f"共 {len(all_new)} 个新视频")

    if not geeklink_online:
        notify(f"下载了 {len(all_new)} 个新视频，但 GeekLink 未运行，请手动处理")
        log.warning("GeekLink 未运行，跳过处理流程")
        return

    # 导入到 GeekLink
    log.info("导入到 GeekLink...")
    if not import_videos(base_url, all_new):
        notify("视频导入 GeekLink 失败，请检查日志")
        return

    # 启动任务
    log.info("启动语音识别 + 翻译任务...")
    task_id = start_task(base_url)
    if not task_id:
        notify("任务启动失败，请检查日志")
        return

    # 等待完成
    log.info("等待任务完成（每 15 秒轮询一次）...")
    status = poll_task(base_url, task_id)

    if status == "finished":
        log.info("✅ 全部处理完成")
        notify(f"{len(all_new)} 个视频处理完成，字幕已生成")
    else:
        log.error(f"❌ 任务异常: {status}")
        notify(f"处理异常（{status}），请查看日志")


if __name__ == "__main__":
    main()
