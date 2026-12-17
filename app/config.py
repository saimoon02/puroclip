"""Configuration, directory setup, and external tool discovery."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from typing import Any

import yt_dlp

BASE_DIR: Path = Path(__file__).resolve().parent.parent
STATIC_DIR: Path = BASE_DIR / "static"
TEMPLATES_DIR: Path = BASE_DIR / "templates"
DATA_DIR: Path = BASE_DIR / "data"
DB_PATH: Path = DATA_DIR / "puroclip.db"
DOWNLOADS_DIR: Path = BASE_DIR / "downloads"
TMP_DIR: Path = DOWNLOADS_DIR / "_tmp"

ALLOWED_CONVERT_EXTENSIONS: set[str] = {
    ".mp4",
    ".mov",
    ".mkv",
    ".webm",
    ".avi",
    ".flv",
    ".m4v",
    ".wmv",
    ".ts",
    ".mp3",
    ".wav",
    ".m4a",
    ".ogg",
    ".flac",
    ".aac",
}

MAX_CONVERT_UPLOAD_BYTES: int = 2 * 1024 * 1024 * 1024  # 2 GB
MAX_THUMBNAIL_BYTES: int = 5 * 1024 * 1024  # 5 MB
DOWNLOAD_TTL_SECONDS: int = max(300, int(os.environ.get("DOWNLOAD_TTL_SECONDS", "7200")))
MAX_CONCURRENT_JOBS: int = max(1, int(os.environ.get("MAX_CONCURRENT_JOBS", "4")))

_EXTRACTORS_COUNT: int | None = None


def ensure_directories() -> None:
    """Ensure required application directories exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)


def cleanup_stale_tmp() -> None:
    """Remove leftover temporary job folders from previous runs."""
    ensure_directories()
    for item in TMP_DIR.iterdir():
        try:
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)
        except OSError:
            pass


def cleanup_expired_downloads(ttl_seconds: int = DOWNLOAD_TTL_SECONDS) -> int:
    """Delete session download files and empty session dirs older than `ttl_seconds`."""
    ensure_directories()
    cutoff = time.time() - max(60, ttl_seconds)
    removed = 0
    for entry in list(DOWNLOADS_DIR.iterdir()):
        if entry.name == "_tmp":
            continue
        try:
            if entry.is_file():
                if entry.stat().st_mtime < cutoff:
                    entry.unlink(missing_ok=True)
                    removed += 1
            elif entry.is_dir():
                for child in list(entry.iterdir()):
                    try:
                        if child.is_file() and child.stat().st_mtime < cutoff:
                            child.unlink(missing_ok=True)
                            removed += 1
                    except OSError:
                        pass
                try:
                    if not any(entry.iterdir()) and entry.stat().st_mtime < cutoff:
                        entry.rmdir()
                except OSError:
                    pass
        except OSError:
            pass
    return removed


def get_ffmpeg_path() -> str | None:
    """Locate ffmpeg executable on PATH."""
    return shutil.which("ffmpeg")


def get_ffprobe_path() -> str | None:
    """Locate ffprobe executable on PATH."""
    return shutil.which("ffprobe")


def get_extractors_count() -> int:
    """Return cached count of supported yt-dlp extractors."""
    global _EXTRACTORS_COUNT
    if _EXTRACTORS_COUNT is None:
        _EXTRACTORS_COUNT = sum(1 for _ in yt_dlp.extractor.gen_extractor_classes())
    return _EXTRACTORS_COUNT


def get_tool_versions() -> dict[str, Any]:
    """Return runtime capability metadata for /api/health."""
    return {
        "yt_dlp_version": yt_dlp.version.__version__,
        "ffmpeg_available": get_ffmpeg_path() is not None,
        "ffprobe_available": get_ffprobe_path() is not None,
        "extractors_count": get_extractors_count(),
        "downloads_dir": str(DOWNLOADS_DIR),
    }


ensure_directories()
