"""yt-dlp media analysis, download orchestration, and subtitle extraction."""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yt_dlp

from app.config import DOWNLOADS_DIR, TMP_DIR, get_ffmpeg_path
from app.security import publish_file, sanitize_filename, validate_external_url
from app.task_manager import TaskManager

_FORMAT_ID_RE = re.compile(r"^[A-Za-z0-9_.+-]{1,64}$")
_VTT_TIMESTAMP_RE = re.compile(
    r"^\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}\s*-->\s*\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}"
)
_VTT_INLINE_TAG_RE = re.compile(r"<[^>]+>")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

_STANDARD_TIERS: list[tuple[int, str, str]] = [
    (2160, "MP4 4K (2160p)", "4K"),
    (1440, "MP4 2K (1440p)", "2K"),
    (1080, "MP4 1080p Full HD", "Full HD"),
    (720, "MP4 720p HD", "HD"),
    (480, "MP4 480p SD", "SD"),
    (360, "MP4 360p", "SD"),
]

_AUDIO_PRESETS: list[dict[str, Any]] = [
    {
        "id": "mp3_320",
        "label": "MP3 320 kbps (Alta calidad)",
        "badge": "MP3",
        "ext": "mp3",
        "kind": "audio",
        "height": None,
        "filesize_approx": None,
    },
    {
        "id": "mp3_192",
        "label": "MP3 192 kbps (Estándar)",
        "badge": "MP3",
        "ext": "mp3",
        "kind": "audio",
        "height": None,
        "filesize_approx": None,
    },
    {
        "id": "m4a",
        "label": "M4A Audio",
        "badge": "M4A",
        "ext": "m4a",
        "kind": "audio",
        "height": None,
        "filesize_approx": None,
    },
    {
        "id": "wav",
        "label": "WAV Sin compresión",
        "badge": "WAV",
        "ext": "wav",
        "kind": "audio",
        "height": None,
        "filesize_approx": None,
    },
]

_PLATFORM_PREFIXES: list[tuple[str, str]] = [
    ("youtube", "YouTube"),
    ("instagram", "Instagram"),
    ("tiktok", "TikTok"),
    ("facebook", "Facebook"),
    ("fb", "Facebook"),
    ("twitter", "X (Twitter)"),
    ("reddit", "Reddit"),
    ("vimeo", "Vimeo"),
    ("dailymotion", "Dailymotion"),
    ("pinterest", "Pinterest"),
    ("vk", "VK"),
    ("twitch", "Twitch"),
    ("soundcloud", "SoundCloud"),
    ("threads", "Threads"),
]

_PRIORITY_LANGS = ["es", "es-419", "es-es", "en", "en-us", "pt", "fr"]


class DownloadCancelledError(Exception):
    """Raised inside yt-dlp hooks when a user cancels a download."""


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text).strip()


def translate_ytdlp_error(exc: Exception) -> tuple[int, str]:
    """Map yt-dlp exceptions to clear, safe Spanish HTTP errors."""
    raw = _strip_ansi(str(exc))
    low = raw.lower()

    if "drm" in low or "widevine" in low or "fairplay" in low:
        return (422, "Este contenido está protegido con DRM y no se puede descargar.")

    if "confirm you're not a bot" in low or "not a bot" in low or "sign in to confirm" in low:
        return (
            422,
            "Esta plataforma limitó temporalmente la solicitud desde el servidor. Prueba otro enlace público o usa el convertidor integrado.",
        )

    if any(
        tok in low
        for tok in (
            "private video",
            "sign in",
            "login",
            "cookies",
            "members-only",
            "confirm your age",
            "authentication",
            "requires you to log in",
        )
    ):
        return (
            422,
            "Este contenido es privado o requiere iniciar sesión en la plataforma.",
        )

    if any(tok in low for tok in ("geo", "not available in your country", "blocked in your country")):
        return (422, "Este contenido está restringido por región en la plataforma original.")

    if any(
        tok in low
        for tok in (
            "unsupported url",
            "video unavailable",
            "http error 404",
            "not found",
            "has been removed",
            "no video formats found",
        )
    ):
        return (
            400,
            "No se encontró un video descargable en ese enlace. Verifica que la URL sea pública y válida.",
        )

    short_msg = raw.splitlines()[0][:240] if raw else "Error desconocido"
    return (422, f"No se pudo procesar el enlace: {short_msg}")


def _detect_platform(info: dict[str, Any]) -> str:
    key = str(info.get("extractor_key") or info.get("extractor") or "").lower()
    for prefix, label in _PLATFORM_PREFIXES:
        if key.startswith(prefix):
            return label
    raw_extractor = str(info.get("extractor") or "").split(":")[0].strip()
    return raw_extractor.capitalize() if raw_extractor else "Web"


def _format_duration(seconds: float | int | None) -> str | None:
    if seconds is None:
        return None
    try:
        total = int(round(float(seconds)))
    except (TypeError, ValueError):
        return None
    if total < 0:
        return None
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _format_speed(bps: float | None) -> str | None:
    if not bps or bps <= 0:
        return None
    if bps >= 1024 * 1024:
        return f"{bps / (1024 * 1024):.1f} MB/s"
    if bps >= 1024:
        return f"{bps / 1024:.0f} KB/s"
    return f"{bps:.0f} B/s"


def _format_eta(seconds: float | int | None) -> str | None:
    if seconds is None:
        return None
    try:
        secs = max(0, int(round(float(seconds))))
    except (TypeError, ValueError):
        return None
    if secs >= 3600:
        h, rem = divmod(secs, 3600)
        m, s = divmod(rem, 60)
        return f"{h}h {m:02d}m"
    if secs >= 60:
        m, s = divmod(secs, 60)
        return f"{m}m {s:02d}s"
    return f"{secs}s"


def _effective_short_res(fmt: dict[str, Any]) -> int:
    """Return short-edge resolution (handles both horizontal 16:9 and vertical 9:16)."""
    w = fmt.get("width")
    h = fmt.get("height")
    if isinstance(w, (int, float)) and isinstance(h, (int, float)) and w > 0 and h > 0:
        return int(min(w, h))
    if isinstance(h, (int, float)) and h > 0:
        return int(h)
    return 0


def _estimate_size(fmt: dict[str, Any]) -> int | None:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if isinstance(size, (int, float)) and size > 0:
        return int(size)
    return None


def curate_formats(info: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build SaveFrom-style curated presets and technical raw_formats table."""
    formats = info.get("formats") or []
    ffmpeg_ok = get_ffmpeg_path() is not None

    best_audio_size = 0
    video_candidates: list[tuple[int, dict[str, Any]]] = []
    raw_formats: list[dict[str, Any]] = []

    for fmt in formats:
        if not isinstance(fmt, dict):
            continue
        ext = str(fmt.get("ext") or "").lower()
        vcodec = str(fmt.get("vcodec") or "none")
        acodec = str(fmt.get("acodec") or "none")
        if ext in {"mhtml", "jpg", "jpeg", "png", "webp"} or vcodec == "images":
            continue

        has_video = vcodec != "none"
        has_audio = acodec != "none"
        if not has_video and not has_audio:
            continue

        size = _estimate_size(fmt)
        if has_audio and not has_video and size and size > best_audio_size:
            best_audio_size = size

        short_res = _effective_short_res(fmt)
        height = int(fmt.get("height") or 0)
        width = int(fmt.get("width") or 0)

        if has_video:
            video_candidates.append((short_res or height, fmt))

        resolution_label = fmt.get("resolution") or (
            f"{width}x{height}" if width and height else (f"{height}p" if height else "Audio")
        )
        format_id = str(fmt.get("format_id") or "")
        if not _FORMAT_ID_RE.fullmatch(format_id):
            continue
        raw_formats.append(
            {
                "format_id": format_id,
                "ext": ext or "mp4",
                "resolution": resolution_label,
                "height": height or None,
                "short_res": short_res or None,
                "fps": fmt.get("fps"),
                "vcodec": vcodec,
                "acodec": acodec,
                "has_video": has_video,
                "has_audio": has_audio,
                "filesize": size,
                "tbr": round(float(fmt["tbr"]), 1) if fmt.get("tbr") else None,
                "note": str(fmt.get("format_note") or ""),
            }
        )

    raw_formats.sort(
        key=lambda f: (
            1 if f["has_video"] else 0,
            f["short_res"] or 0,
            1 if f["has_audio"] else 0,
            f["tbr"] or 0,
        ),
        reverse=True,
    )

    presets: list[dict[str, Any]] = []
    max_res = max((res for res, _ in video_candidates), default=0)

    if video_candidates and max_res > 0:
        for tier_height, label, badge in _STANDARD_TIERS:
            # A lower stream must not be advertised as several higher resolutions.
            matching = [
                (res, f) for res, f in video_candidates if abs(res - tier_height) <= 20
            ]

            if not matching:
                continue

            # Pick the best matching stream to estimate size
            matching.sort(
                key=lambda item: (
                    item[0],
                    1 if str(item[1].get("ext", "")).lower() == "mp4" else 0,
                    item[1].get("tbr") or 0,
                ),
                reverse=True,
            )
            chosen_fmt = matching[0][1]
            vsize = _estimate_size(chosen_fmt)
            has_own_audio = str(chosen_fmt.get("acodec") or "none") != "none"
            approx = None
            if vsize:
                approx = vsize if has_own_audio else (vsize + best_audio_size)

            presets.append(
                {
                    "id": f"mp4_{tier_height}",
                    "label": label,
                    "badge": badge,
                    "ext": "mp4",
                    "kind": "video",
                    "height": tier_height,
                    "filesize_approx": approx,
                }
            )

    direct_video = not formats and info.get("url") and info.get("vcodec") != "none"
    if not presets and (video_candidates or direct_video):
        presets.append(
            {
                "id": "best_mp4",
                "label": "MP4 Mejor calidad disponible",
                "badge": "MP4",
                "ext": "mp4",
                "kind": "video",
                "height": max_res or None,
                "filesize_approx": _estimate_size(info),
            }
        )

    direct_audio = not formats and info.get("url") and info.get("acodec") != "none"
    if ffmpeg_ok and (any(f["has_audio"] for f in raw_formats) or direct_audio):
        presets.extend(dict(item) for item in _AUDIO_PRESETS)

    return presets, raw_formats


def extract_subtitles_list(info: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect available manual and automatic subtitles ordered by priority languages."""
    seen: set[tuple[str, bool]] = set()
    items: list[dict[str, Any]] = []

    for auto_flag, source_key in ((False, "subtitles"), (True, "automatic_captions")):
        sub_map = info.get(source_key) or {}
        if not isinstance(sub_map, dict):
            continue
        for lang, tracks in sub_map.items():
            if not lang or lang == "live_chat":
                continue
            key = (lang, auto_flag)
            if key in seen:
                continue
            seen.add(key)
            name = lang
            if isinstance(tracks, list) and tracks:
                first = tracks[0]
                if isinstance(first, dict) and first.get("name"):
                    name = str(first["name"])
            items.append({"lang": lang, "name": name, "auto": auto_flag})

    def _sort_key(item: dict[str, Any]) -> tuple[int, int, str]:
        lang_low = item["lang"].lower()
        try:
            prio = _PRIORITY_LANGS.index(lang_low)
        except ValueError:
            prio = len(_PRIORITY_LANGS)
        return (1 if item["auto"] else 0, prio, lang_low)

    items.sort(key=_sort_key)
    return items[:40]


def _proxy_thumbnail_url(raw_url: str | None) -> str | None:
    if not raw_url or not isinstance(raw_url, str):
        return None
    return f"/api/thumbnail?url={quote(raw_url, safe='')}"


def _apply_optional_proxy(opts: dict[str, Any]) -> dict[str, Any]:
    proxy_url = (os.environ.get("YTDLP_PROXY") or "").strip()
    if proxy_url:
        opts["proxy"] = proxy_url
    return opts


def analyze_url(url: str, allow_playlist: bool = False, *, _single_entry: bool = False) -> dict[str, Any]:
    """Inspect a public video or playlist URL using yt-dlp without downloading."""
    safe_url = validate_external_url(url)

    ydl_opts: dict[str, Any] = _apply_optional_proxy(
        {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": not allow_playlist,
            "extract_flat": "in_playlist" if allow_playlist else False,
            "socket_timeout": 20,
        }
    )

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(safe_url, download=False)

    if not info:
        raise ValueError("No se obtuvo información del enlace proporcionado.")

    if info.get("_type") == "playlist":
        raw_entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]
        if len(raw_entries) == 1 and raw_entries[0].get("formats"):
            info = raw_entries[0]
        elif len(raw_entries) == 1 and (raw_entries[0].get("webpage_url") or raw_entries[0].get("url")):
            single_url = raw_entries[0].get("webpage_url") or raw_entries[0].get("url")
            if _single_entry or single_url == safe_url:
                raise ValueError("No se pudo identificar un video individual en la lista.")
            return analyze_url(str(single_url), allow_playlist=False, _single_entry=True)
        else:
            entries_out: list[dict[str, Any]] = []
            for idx, entry in enumerate(raw_entries[:30], start=1):
                entry_url = entry.get("webpage_url") or entry.get("url")
                if entry_url and not str(entry_url).startswith("http"):
                    vid_id = entry.get("id")
                    if vid_id and "youtube" in str(info.get("extractor", "")).lower():
                        entry_url = f"https://www.youtube.com/watch?v={vid_id}"
                thumb = entry.get("thumbnail")
                if not thumb and isinstance(entry.get("thumbnails"), list) and entry["thumbnails"]:
                    thumb = entry["thumbnails"][-1].get("url")
                entries_out.append(
                    {
                        "index": idx,
                        "id": str(entry.get("id") or idx),
                        "title": str(entry.get("title") or f"Video {idx}"),
                        "url": entry_url or safe_url,
                        "duration_string": entry.get("duration_string")
                        or _format_duration(entry.get("duration")),
                        "thumbnail": _proxy_thumbnail_url(thumb),
                    }
                )
            return {
                "type": "playlist",
                "title": str(info.get("title") or "Lista de reproducción"),
                "platform": _detect_platform(info),
                "uploader": info.get("uploader") or info.get("channel"),
                "webpage_url": info.get("webpage_url") or safe_url,
                "entry_count": len(raw_entries),
                "entries": entries_out,
            }

    presets, raw_formats = curate_formats(info)
    subtitles = extract_subtitles_list(info)
    raw_thumb = info.get("thumbnail")
    if not raw_thumb and isinstance(info.get("thumbnails"), list) and info["thumbnails"]:
        raw_thumb = info["thumbnails"][-1].get("url")

    has_playlist_param = ("list=" in safe_url) and not allow_playlist

    return {
        "type": "video",
        "id": str(info.get("id") or ""),
        "title": str(info.get("title") or "Video sin título"),
        "platform": _detect_platform(info),
        "uploader": info.get("uploader") or info.get("channel") or info.get("creator"),
        "duration": info.get("duration"),
        "duration_string": info.get("duration_string") or _format_duration(info.get("duration")),
        "view_count": info.get("view_count"),
        "webpage_url": info.get("webpage_url") or safe_url,
        "thumbnail": _proxy_thumbnail_url(raw_thumb),
        "has_playlist_param": has_playlist_param,
        "presets": presets,
        "raw_formats": raw_formats,
        "subtitles": subtitles,
    }


def _preset_label(preset_id: str | None, format_id: str | None) -> str:
    if preset_id:
        for height, label, _ in _STANDARD_TIERS:
            if preset_id == f"mp4_{height}":
                return label
        if preset_id == "best_mp4":
            return "MP4 Mejor calidad"
        for item in _AUDIO_PRESETS:
            if item["id"] == preset_id:
                return str(item["label"])
    if format_id:
        return f"Formato {format_id}"
    return "MP4 Mejor calidad"


def build_ydl_download_options(
    preset_id: str | None,
    format_id: str | None,
    include_audio: bool,
    work_dir: Path,
    stem: str,
    progress_hook: Any,
    postprocessor_hook: Any,
) -> dict[str, Any]:
    """Construct validated yt-dlp options for the requested preset or format_id."""
    ffmpeg_path = get_ffmpeg_path()

    opts: dict[str, Any] = _apply_optional_proxy(
        {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "windowsfilenames": True,
            "outtmpl": str(work_dir / f"{stem}.%(ext)s"),
            "progress_hooks": [progress_hook],
            "postprocessor_hooks": [postprocessor_hook],
            "socket_timeout": 30,
            "retries": 3,
        }
    )
    if ffmpeg_path:
        opts["ffmpeg_location"] = ffmpeg_path

    if format_id:
        if not _FORMAT_ID_RE.match(format_id):
            raise ValueError("Identificador de formato inválido.")
        if include_audio:
            if not ffmpeg_path:
                raise ValueError("No se puede combinar audio en este momento. Desmarca la opción de audio.")
            opts["format"] = f"{format_id}+bestaudio"
            opts["merge_output_format"] = "mp4"
        else:
            opts["format"] = format_id
        return opts

    pid = preset_id or "best_mp4"

    if pid in {"mp3_320", "mp3_192", "m4a", "wav"}:
        if not ffmpeg_path:
            raise ValueError("El servicio de extracción de audio no está disponible en este momento.")
        codec_map = {
            "mp3_320": ("mp3", "320"),
            "mp3_192": ("mp3", "192"),
            "m4a": ("m4a", "0"),
            "wav": ("wav", "0"),
        }
        codec, quality = codec_map[pid]
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": codec,
                "preferredquality": quality,
            }
        ]
        return opts

    if pid.startswith("mp4_"):
        try:
            height = int(pid.split("_", 1)[1])
        except ValueError as exc:
            raise ValueError("Preajuste de video no válido.") from exc
        if height not in {2160, 1440, 1080, 720, 480, 360}:
            raise ValueError("Resolución no soportada.")
        opts["format"] = "bv*+ba/b" if ffmpeg_path else f"b[height<={height}]/b"
        opts["format_sort"] = [f"res:{height}", "vcodec:h264", "acodec:aac", "ext:mp4:m4a"]
        if ffmpeg_path:
            opts["merge_output_format"] = "mp4"
        return opts

    if pid == "best_mp4":
        opts["format"] = "bv*+ba/b" if ffmpeg_path else "b"
        opts["format_sort"] = ["vcodec:h264", "acodec:aac", "ext:mp4:m4a"]
        if ffmpeg_path:
            opts["merge_output_format"] = "mp4"
        return opts

    raise ValueError("Preajuste de descarga no reconocido.")


def _find_produced_media_file(work_dir: Path, hinted_paths: list[Path]) -> Path | None:
    """Locate the final produced media file inside `work_dir`."""
    for candidate in reversed(hinted_paths):
        if candidate.is_file() and candidate.parent == work_dir and not candidate.name.endswith(".part"):
            return candidate

    candidates = [
        p
        for p in work_dir.iterdir()
        if p.is_file() and not p.name.endswith(".part") and not p.name.endswith(".ytdl")
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_size, reverse=True)
    return candidates[0]


def run_download_task(
    manager: TaskManager,
    task_id: str,
    url: str,
    preset_id: str | None,
    format_id: str | None,
    include_audio: bool,
    title_hint: str | None,
    output_dir: Path | None = None,
) -> None:
    """Worker entry point to download and finalize a media file via yt-dlp."""
    target_dir = output_dir or DOWNLOADS_DIR
    work_dir = TMP_DIR / task_id
    hinted_paths: list[Path] = []
    safe_stem = sanitize_filename(title_hint or "video")

    def progress_hook(data: dict[str, Any]) -> None:
        if manager.is_cancelled(task_id):
            raise DownloadCancelledError("Descarga cancelada por el usuario.")

        status = data.get("status")
        if status == "downloading":
            downloaded = data.get("downloaded_bytes") or 0
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            pct = (downloaded / total * 100.0) if total > 0 else 0.0
            pct = max(0.0, min(99.0, round(pct, 1)))
            manager.update_task(
                task_id,
                status="running",
                stage="Descargando...",
                percent=pct,
                speed=_format_speed(data.get("speed")),
                eta=_format_eta(data.get("eta")),
                downloaded_bytes=int(downloaded),
                total_bytes=int(total) if total else None,
            )
        elif status == "finished":
            fname = data.get("filename")
            if fname:
                hinted_paths.append(Path(fname))
            manager.update_task(
                task_id,
                status="processing",
                stage="Procesando archivo...",
                percent=95.0,
                speed=None,
                eta=None,
            )

    def postprocessor_hook(data: dict[str, Any]) -> None:
        if manager.is_cancelled(task_id):
            raise DownloadCancelledError("Descarga cancelada por el usuario.")

        status = data.get("status")
        if status == "started":
            manager.update_task(
                task_id,
                status="processing",
                stage="Procesando y combinando audio y video...",
                percent=97.0,
                speed=None,
                eta=None,
            )
        elif status == "finished":
            info_dict = data.get("info_dict") or {}
            filepath = info_dict.get("filepath")
            if filepath:
                hinted_paths.append(Path(filepath))

    try:
        if manager.is_cancelled(task_id):
            return
        work_dir.mkdir(parents=True, exist_ok=True)
        safe_url = validate_external_url(url)
        manager.update_task(
            task_id,
            status="running",
            stage="Preparando descarga...",
            percent=1.0,
        )

        opts = build_ydl_download_options(
            preset_id=preset_id,
            format_id=format_id,
            include_audio=include_audio,
            work_dir=work_dir,
            stem="media",
            progress_hook=progress_hook,
            postprocessor_hook=postprocessor_hook,
        )

        if manager.is_cancelled(task_id):
            return
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(safe_url, download=True)

        if manager.is_cancelled(task_id):
            return

        if isinstance(info, dict):
            if info.get("title"):
                safe_stem = sanitize_filename(str(info["title"]))
                manager.update_task(task_id, title=str(info["title"]))
            for req in info.get("requested_downloads") or []:
                if isinstance(req, dict) and req.get("filepath"):
                    hinted_paths.append(Path(req["filepath"]))

        produced = _find_produced_media_file(work_dir, hinted_paths)
        if produced is None:
            raise RuntimeError("El procesamiento finalizó sin generar un archivo de salida.")

        manager.complete_file(task_id, produced, target_dir, safe_stem, "Descarga completada")
    except DownloadCancelledError:
        manager.update_task(
            task_id,
            status="cancelled",
            stage="Cancelado por el usuario",
            speed=None,
            eta=None,
        )
    except Exception as exc:
        if manager.is_cancelled(task_id):
            manager.update_task(
                task_id,
                status="cancelled",
                stage="Cancelado por el usuario",
                speed=None,
                eta=None,
            )
            return
        if isinstance(exc, ValueError):
            friendly = str(exc)
        else:
            _, friendly = translate_ytdlp_error(exc)
        manager.update_task(
            task_id,
            status="error",
            stage="Error en la descarga",
            error=friendly,
            speed=None,
            eta=None,
        )
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def clean_vtt_to_text(vtt_content: str) -> str:
    """Convert raw VTT/SRT subtitle text into clean, deduplicated plain text."""
    lines: list[str] = []
    skip_note = False

    raw_lines = vtt_content.lstrip("\ufeff").splitlines()
    for index, raw_line in enumerate(raw_lines):
        stripped = raw_line.strip()
        if not stripped:
            skip_note = False
            continue
        if skip_note:
            continue
        if stripped.startswith(("WEBVTT", "Kind:", "Language:", "Style:", "REGION")):
            continue
        if stripped.startswith("NOTE"):
            skip_note = True
            continue
        if stripped.isdigit() and index + 1 < len(raw_lines) and _VTT_TIMESTAMP_RE.match(raw_lines[index + 1].strip()):
            continue
        if _VTT_TIMESTAMP_RE.match(stripped):
            continue

        cleaned = _VTT_INLINE_TAG_RE.sub("", stripped)
        cleaned = html.unescape(cleaned).strip()
        if not cleaned:
            continue

        if lines:
            if cleaned == lines[-1]:
                continue
            # YouTube auto-captions often emit rolling prefix lines
            if cleaned.startswith(lines[-1]) and len(cleaned) > len(lines[-1]):
                lines[-1] = cleaned
                continue
            if lines[-1].startswith(cleaned):
                continue

        lines.append(cleaned)

    return "\n".join(lines)


def extract_subtitle_content(
    url: str,
    lang: str,
    auto: bool = False,
    fmt: str = "txt",
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Download subtitle track via yt-dlp, save requested format to output_dir, and return preview."""
    safe_url = validate_external_url(url)
    target_dir = output_dir or DOWNLOADS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    clean_lang = re.sub(r"[^A-Za-z0-9_-]", "", lang)[:20]
    if not clean_lang:
        raise ValueError("Idioma de subtítulo no válido.")

    fmt_clean = fmt.lower().strip()
    if fmt_clean not in {"txt", "srt", "vtt"}:
        raise ValueError("Formato de subtítulo no soportado. Usa txt, srt o vtt.")

    work_dir = TMP_DIR / f"sub_{sanitize_filename(clean_lang, 16)}_{uuid.uuid4().hex[:12]}"
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        ydl_opts: dict[str, Any] = _apply_optional_proxy(
            {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "noplaylist": True,
                "writesubtitles": not auto,
                "writeautomaticsub": auto,
                "subtitleslangs": [clean_lang],
                "subtitlesformat": "srt/vtt/best" if fmt_clean == "srt" else "vtt/srt/best",
                "outtmpl": str(work_dir / "subs.%(ext)s"),
                "socket_timeout": 20,
            }
        )
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(safe_url, download=True)

        sub_files = [
            p
            for p in work_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".vtt", ".srt", ".ttml", ".ass"}
        ]
        if not sub_files:
            raise ValueError(f"No se encontraron subtítulos disponibles para el idioma '{clean_lang}'.")

        src_file = sub_files[0]

        def convert_track(target: str) -> Path:
            if src_file.suffix.lower() == f".{target}":
                return src_file
            ffmpeg_path = get_ffmpeg_path()
            if not ffmpeg_path:
                raise ValueError("El servicio de conversión de subtítulos no está disponible.")
            converted = work_dir / f"converted.{target}"
            try:
                subprocess.run(
                    [ffmpeg_path, "-y", "-i", str(src_file), str(converted)],
                    check=True, capture_output=True, timeout=60,
                )
            except subprocess.SubprocessError as exc:
                raise ValueError("No se pudo convertir la pista de subtítulos.") from exc
            return converted

        preview = src_file if src_file.suffix.lower() in {".vtt", ".srt"} else convert_track("vtt")
        plain_text = clean_vtt_to_text(preview.read_text(encoding="utf-8-sig", errors="replace"))
        if fmt_clean == "txt":
            output = work_dir / "transcript.txt"
            output.write_text(plain_text, encoding="utf-8")
        else:
            output = preview if preview.suffix.lower() == f".{fmt_clean}" else convert_track(fmt_clean)

        title_stem = sanitize_filename(str((info or {}).get("title") or "subtitulos"))
        dest_path, _ = publish_file(output, target_dir, f"{title_stem} [{clean_lang}]")

        return {
            "filename": dest_path.name,
            "download_url": f"/api/downloads/{quote(dest_path.name, safe='')}",
            "format": fmt_clean,
            "lang": clean_lang,
            "text": plain_text,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
