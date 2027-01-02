"""SSRF protection, safe filename sanitization, and path containment helpers."""

from __future__ import annotations

import ipaddress
import os
import re
import socket
import threading
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlparse

_FORBIDDEN_WIN_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MULTI_SPACE_RE = re.compile(r"\s+")
_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP belongs to private, loopback, link-local, or reserved ranges."""
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_external_url(url: str) -> str:
    """Validate that a user-supplied URL is safe to fetch externally (anti-SSRF).

    Raises ValueError with a Spanish user-facing error message if invalid or blocked.
    """
    if not isinstance(url, str):
        raise ValueError("El enlace proporcionado no es válido.")

    cleaned = url.strip()
    if not cleaned:
        raise ValueError("Por favor, pegue un enlace válido.")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("Solo se admiten enlaces HTTP o HTTPS.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("El enlace no contiene un dominio válido.")

    if hostname == "localhost" or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise ValueError("No se permiten direcciones locales o internas.")

    # Direct IP literal check
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_disallowed_ip(ip_literal):
            raise ValueError("No se permiten direcciones IP privadas o locales.")
        return cleaned

    # DNS resolution check
    try:
        addr_infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ValueError(f"No se pudo resolver el dominio '{hostname}'. Verifica el enlace.") from exc

    if not addr_infos:
        raise ValueError(f"No se pudo resolver el dominio '{hostname}'.")

    for _, _, _, _, sockaddr in addr_infos:
        raw_ip = sockaddr[0].split("%")[0]
        try:
            resolved_ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        if _is_disallowed_ip(resolved_ip):
            raise ValueError("El enlace apunta a una dirección de red privada o restringida.")

    return cleaned


def sanitize_filename(name: str, max_len: int = 100) -> str:
    """Sanitize a filename stem for Windows while preserving Spanish accents."""
    if not isinstance(name, str):
        return "video"

    cleaned = unicodedata.normalize("NFC", name)
    cleaned = _FORBIDDEN_WIN_CHARS_RE.sub(" ", cleaned)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip(" .")
    # Generated names must also pass resolve_safe_download_path.
    cleaned = re.sub(r"\.{2,}", ".", cleaned)
    if cleaned.startswith("_tmp"):
        cleaned = "archivo" + cleaned

    if not cleaned:
        return "video"

    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")

    if not cleaned:
        return "video"

    if cleaned.upper() in _WINDOWS_RESERVED_NAMES:
        cleaned = f"{cleaned}_archivo"

    return cleaned


def unique_destination_path(directory: Path, stem: str, ext: str) -> Path:
    """Return a non-colliding file path in `directory` by appending (2), (3), etc."""
    safe_stem = sanitize_filename(stem)
    normalized_ext = ext if ext.startswith(".") else f".{ext}"
    normalized_ext = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", normalized_ext).lower()
    if not normalized_ext or normalized_ext == ".":
        normalized_ext = ".mp4"

    candidate = directory / f"{safe_stem}{normalized_ext}"
    counter = 2
    while candidate.exists():
        candidate = directory / f"{safe_stem} ({counter}){normalized_ext}"
        counter += 1
    return candidate


_PUBLISH_LOCK = threading.Lock()


def publish_file(source: Path, directory: Path, stem: str) -> tuple[Path, int]:
    """Publish a completed file from downloads/_tmp on the same filesystem."""
    size = source.stat().st_size
    if not size:
        raise ValueError("No se generó contenido para el archivo.")
    # A download can retain the original media date. TTL starts on publication.
    os.utime(source, None)
    with _PUBLISH_LOCK:
        directory.mkdir(parents=True, exist_ok=True)
        destination = unique_destination_path(directory, stem, source.suffix)
        source.rename(destination)
    return destination, size


def resolve_safe_download_path(filename: str, downloads_dir: Path) -> Path:
    """Resolve `filename` strictly inside `downloads_dir` (prevents path traversal)."""
    if not filename or not isinstance(filename, str):
        raise ValueError("Nombre de archivo inválido.")

    if "/" in filename or "\\" in filename or ".." in filename or "\x00" in filename:
        raise ValueError("Nombre de archivo no permitido.")

    if filename.startswith("_tmp"):
        raise ValueError("Acceso denegado al directorio temporal.")

    base_resolved = downloads_dir.resolve()
    target = (base_resolved / filename).resolve()
    if target.parent != base_resolved:
        raise ValueError("Ruta de archivo fuera del directorio permitido.")

    if not target.is_file():
        raise FileNotFoundError("El archivo solicitado no existe.")

    return target


def build_content_disposition(filename: str, inline: bool = False) -> str:
    """Build RFC 5987 Content-Disposition header supporting Spanish/Unicode filenames."""
    disposition = "inline" if inline else "attachment"
    ascii_fallback = (
        unicodedata.normalize("NFKD", filename)
        .encode("ascii", "ignore")
        .decode("ascii")
        .replace('"', "")
        .strip()
    )
    if not ascii_fallback or ascii_fallback.startswith("."):
        suffix = Path(filename).suffix or ""
        ascii_fallback = f"archivo{suffix}"
    encoded = quote(filename, safe="")
    return f'{disposition}; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded}'
