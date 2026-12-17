"""Local FFmpeg media converter (MP4, MP3, GIF, WEBM, WAV, M4A)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote

from app.config import DOWNLOADS_DIR, get_ffmpeg_path, get_ffprobe_path
from app.security import sanitize_filename, unique_destination_path
from app.task_manager import TaskManager

ALLOWED_TARGET_FORMATS = {"mp4", "mp3", "gif", "webm", "wav", "m4a"}
ALLOWED_QUALITIES = {"high", "medium", "fast"}


def probe_duration(input_path: Path) -> float | None:
    """Return media duration in seconds via ffprobe, or None if unavailable."""
    ffprobe = get_ffprobe_path()
    if not ffprobe:
        return None
    try:
        res = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(input_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        val = float(res.stdout.strip())
        return val if val > 0 else None
    except (ValueError, OSError, subprocess.SubprocessError):
        return None


def _build_ffmpeg_command(
    ffmpeg_path: str,
    input_path: Path,
    output_path: Path,
    target_format: str,
    quality: str,
    gif_fps: int,
    gif_width: int,
    start_time: float | None,
    duration: float | None,
) -> list[str]:
    cmd: list[str] = [ffmpeg_path, "-y", "-hide_banner", "-loglevel", "error"]

    if start_time is not None and start_time > 0:
        cmd.extend(["-ss", f"{start_time:.3f}"])

    cmd.extend(["-i", str(input_path)])

    if duration is not None and duration > 0:
        cmd.extend(["-t", f"{duration:.3f}"])

    if target_format == "mp4":
        crf, preset = {
            "high": ("19", "medium"),
            "medium": ("23", "fast"),
            "fast": ("26", "veryfast"),
        }[quality]
        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                preset,
                "-crf",
                crf,
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
            ]
        )
    elif target_format == "mp3":
        bitrate = {"high": "320k", "medium": "192k", "fast": "128k"}[quality]
        cmd.extend(["-vn", "-c:a", "libmp3lame", "-b:a", bitrate])
    elif target_format == "m4a":
        bitrate = {"high": "256k", "medium": "192k", "fast": "128k"}[quality]
        cmd.extend(["-vn", "-c:a", "aac", "-b:a", bitrate])
    elif target_format == "wav":
        cmd.extend(["-vn", "-c:a", "pcm_s16le"])
    elif target_format == "webm":
        crf = {"high": "26", "medium": "30", "fast": "34"}[quality]
        cmd.extend(["-c:v", "libvpx-vp9", "-crf", crf, "-b:v", "0", "-c:a", "libopus", "-b:a", "128k"])
    elif target_format == "gif":
        fps = max(5, min(30, int(gif_fps)))
        width = max(160, min(1280, int(gif_width)))
        vf = (
            f"fps={fps},scale={width}:-1:flags=lanczos,"
            "split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
        )
        cmd.extend(["-vf", vf, "-loop", "0"])

    cmd.extend(["-progress", "pipe:1", "-nostats", str(output_path)])
    return cmd


def run_convert_task(
    manager: TaskManager,
    task_id: str,
    input_path: Path,
    original_name: str,
    target_format: str,
    quality: str = "medium",
    gif_fps: int = 12,
    gif_width: int = 480,
    start_time: float | None = None,
    duration: float | None = None,
    output_dir: Path | None = None,
) -> None:
    """Execute background media conversion and stream percentage updates."""
    work_dir = input_path.parent
    target_dir = output_dir or DOWNLOADS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    fmt = target_format.lower().strip()
    qual = quality.lower().strip() if quality.lower().strip() in ALLOWED_QUALITIES else "medium"

    try:
        if fmt not in ALLOWED_TARGET_FORMATS:
            raise ValueError(f"Formato destino no soportado: {fmt}")

        ffmpeg_path = get_ffmpeg_path()
        if not ffmpeg_path:
            raise RuntimeError("El servicio de conversión no está disponible en este momento.")

        manager.update_task(
            task_id,
            status="running",
            stage=f"Convirtiendo a {fmt.upper()}...",
            percent=2.0,
        )

        probed = probe_duration(input_path)
        total_seconds = duration if (duration and duration > 0) else probed
        if probed and start_time and start_time > 0 and not duration:
            total_seconds = max(0.1, probed - start_time)

        safe_stem = sanitize_filename(Path(original_name).stem or "convertido")
        tmp_out = work_dir / f"output.{fmt}"

        cmd = _build_ffmpeg_command(
            ffmpeg_path=ffmpeg_path,
            input_path=input_path,
            output_path=tmp_out,
            target_format=fmt,
            quality=qual,
            gif_fps=gif_fps,
            gif_width=gif_width,
            start_time=start_time,
            duration=duration,
        )

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        manager.set_process(task_id, proc)

        stderr_output = ""
        try:
            if proc.stdout is not None:
                for line in proc.stdout:
                    if manager.is_cancelled(task_id):
                        proc.terminate()
                        break
                    stripped = line.strip()
                    if stripped.startswith("out_time_us=") and total_seconds and total_seconds > 0:
                        try:
                            us = int(stripped.split("=", 1)[1])
                            pct = min(99.0, max(2.0, (us / 1_000_000.0) / total_seconds * 100.0))
                            manager.update_task(
                                task_id,
                                status="running",
                                stage=f"Convirtiendo a {fmt.upper()}...",
                                percent=round(pct, 1),
                            )
                        except ValueError:
                            pass

            stderr_output = proc.stderr.read() if proc.stderr else ""
            return_code = proc.wait()
        finally:
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()
            manager.set_process(task_id, None)

        if manager.is_cancelled(task_id):
            manager.update_task(
                task_id,
                status="cancelled",
                stage="Conversión cancelada",
            )
            return

        if return_code != 0 or not tmp_out.is_file():
            raise RuntimeError("No se pudo completar la conversión de este archivo. Verifica que no esté dañado.")

        dest = unique_destination_path(target_dir, safe_stem, f".{fmt}")
        shutil.move(str(tmp_out), str(dest))
        final_size = dest.stat().st_size if dest.exists() else None

        manager.update_task(
            task_id,
            status="completed",
            stage="Conversión completada",
            percent=100.0,
            downloaded_bytes=final_size,
            total_bytes=final_size,
            filename=dest.name,
            download_url=f"/api/downloads/{quote(dest.name, safe='')}",
        )
    except Exception as exc:
        if manager.is_cancelled(task_id):
            manager.update_task(task_id, status="cancelled", stage="Conversión cancelada")
            return
        manager.update_task(
            task_id,
            status="error",
            stage="Error en la conversión",
            error=str(exc),
        )
    finally:
        manager.set_process(task_id, None)
        shutil.rmtree(work_dir, ignore_errors=True)
