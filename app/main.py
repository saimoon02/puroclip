"""FastAPI application entrypoint and API routes for SaveLocal."""

from __future__ import annotations

import asyncio
import json
import math
import mimetypes
import os
import re
import secrets
import shutil
import threading
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin

import httpx
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from app.access_guard import enforce_tool_access_policy
from app.analytics_db import (
    delete_factory_page,
    get_analytics_summary,
    get_revenue_summary,
    get_settings,
    init_db,
    list_offers,
    record_affiliate_click,
    record_page_view,
    record_tool_event,
    update_offer,
    validate_and_update_settings,
)
from app.config import (
    ALLOWED_CONVERT_EXTENSIONS,
    DOWNLOADS_DIR,
    DOWNLOAD_TTL_SECONDS,
    MAX_CONCURRENT_JOBS,
    MAX_CONVERT_UPLOAD_BYTES,
    MAX_THUMBNAIL_BYTES,
    STATIC_DIR,
    TEMPLATES_DIR,
    TMP_DIR,
    cleanup_expired_downloads,
    cleanup_stale_tmp,
    get_tool_versions,
)
from app.converter import ALLOWED_QUALITIES, ALLOWED_TARGET_FORMATS, run_convert_task
from app.media_engine import (
    _preset_label,
    analyze_url,
    extract_subtitle_content,
    run_download_task,
    translate_ytdlp_error,
)
from app.security import (
    build_content_disposition,
    resolve_safe_download_path,
    sanitize_filename,
    validate_external_url,
)
from app.seo_config import (
    LASTMOD_DATE,
    SEO_PAGES_BY_PATH,
    SITE_BADGE,
    SITE_NAME,
    get_all_pages,
    get_page_by_path,
    render_page_context,
    resolve_site_origin,
)
from app.seo_factory import (
    get_factory_status,
    ping_indexnow,
    run_factory_batch,
    seed_initial_factory_wave,
)
from app.task_manager import task_manager


async def _periodic_cleanup_loop() -> None:
    while True:
        try:
            await asyncio.sleep(900)
            await asyncio.to_thread(cleanup_expired_downloads)
        except asyncio.CancelledError:
            break
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cleanup_stale_tmp()
    cleanup_expired_downloads()
    init_db()
    seed_initial_factory_wave()
    task_manager.set_loop(asyncio.get_running_loop())
    cleanup_task = asyncio.create_task(_periodic_cleanup_loop())
    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title=SITE_NAME, version="1.2.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=500)
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@app.middleware("http")
async def add_seo_and_security_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith(("/api/tasks", "/api/download", "/api/subtitles", "/api/convert")):
        response.headers["Cache-Control"] = "private, no-store"
    if path.startswith("/api/") or path == "/panel" or path.startswith("/panel/") or path.startswith("/go/"):
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
    elif path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=86400")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if _is_https_request(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


_SID_RE = re.compile(r"^[a-f0-9]{32}$")
_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[tuple[str, str], deque[float]] = {}


def _is_https_request(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or proto == "https"


def _client_ip(request: Request) -> str:
    cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf_ip:
        return cf_ip[:64]
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if xff:
        return xff[:64]
    return request.client.host if request.client else "unknown"


def _check_rate_limit(request: Request, bucket: str, limit: int, window_seconds: float = 60.0) -> None:
    ip = _client_ip(request)
    now = time.monotonic()
    cutoff = now - window_seconds
    key = (ip, bucket)
    with _RATE_LOCK:
        dq = _RATE_BUCKETS.get(key)
        if dq is None:
            dq = deque()
            _RATE_BUCKETS[key] = dq
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Has realizado demasiadas solicitudes seguidas. Espera unos segundos e intenta de nuevo.",
            )
        dq.append(now)


def _check_concurrency_limit() -> None:
    if task_manager.active_count() >= MAX_CONCURRENT_JOBS:
        raise HTTPException(
            status_code=429,
            detail="Hay demasiadas tareas en curso ahora mismo. Espera unos segundos e intenta de nuevo.",
        )


def _get_or_create_sid(request: Request) -> tuple[str, bool]:
    raw = (request.cookies.get("puroclip_sid") or "").strip().lower()
    if _SID_RE.match(raw):
        return raw, False
    return secrets.token_hex(16), True


def _attach_sid_cookie(response: Response, request: Request, sid: str) -> None:
    response.set_cookie(
        key="puroclip_sid",
        value=sid,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        max_age=60 * 60 * 24 * 7,
        path="/",
    )


def _session_downloads_dir(sid: str) -> Path:
    safe_sid = sid if _SID_RE.match(sid) else secrets.token_hex(16)
    session_dir = DOWNLOADS_DIR / f"s_{safe_sid}"
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


def _is_admin_authenticated(request: Request) -> bool:
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    if not expected:
        return True
    provided = (
        request.headers.get("x-admin-token")
        or request.cookies.get("admin_token")
        or request.query_params.get("token")
        or ""
    ).strip()
    return bool(provided) and secrets.compare_digest(provided, expected)


def _verify_admin(request: Request) -> None:
    if not _is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="No autorizado para acceder al panel.")


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException) -> Response:
    if exc.status_code == 404 and not request.url.path.startswith("/api/"):
        return templates.TemplateResponse(
            request=request,
            name="404.html",
            context={"site_name": SITE_NAME, "site_badge": SITE_BADGE},
            status_code=404,
        )
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


class AnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    allow_playlist: bool = False


class DownloadRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    preset_id: str | None = None
    format_id: str | None = None
    include_audio: bool = True
    title_hint: str | None = None


class SubtitleRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2048)
    lang: str = Field(..., min_length=1, max_length=20)
    auto: bool = False
    format: str = "txt"


def _classify_media_kind(ext: str) -> str:
    ext = ext.lower()
    if ext in {".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"}:
        return "video"
    if ext in {".mp3", ".m4a", ".wav", ".ogg", ".flac", ".aac"}:
        return "audio"
    if ext in {".gif", ".png", ".jpg", ".jpeg", ".webp"}:
        return "image"
    if ext in {".srt", ".vtt", ".txt"}:
        return "subtitle"
    return "other"


def _render_seo_page(request: Request, page: dict[str, Any]) -> HTMLResponse:
    record_page_view(request, page["path"])
    origin = resolve_site_origin(request)
    ctx = render_page_context(page, origin)
    response = templates.TemplateResponse(
        request=request,
        name="landing.html",
        context=ctx,
    )
    # Both initial API calls must see the same session, even on the first visit.
    sid, created = _get_or_create_sid(request)
    if created:
        _attach_sid_cookie(response, request, sid)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/", include_in_schema=False)
async def serve_home(request: Request) -> HTMLResponse:
    return _render_seo_page(request, SEO_PAGES_BY_PATH["/"])


@app.get("/panel", include_in_schema=False)
async def serve_admin_panel(request: Request) -> Response:
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    if expected:
        query_token = (request.query_params.get("token") or "").strip()
        if query_token and secrets.compare_digest(query_token, expected):
            response = RedirectResponse(url="/panel", status_code=303)
            response.set_cookie(
                key="admin_token",
                value=expected,
                httponly=True,
                samesite="lax",
                secure=_is_https_request(request),
                max_age=60 * 60 * 24 * 30,
                path="/",
            )
            return response
        if not _is_admin_authenticated(request):
            return templates.TemplateResponse(
                request=request,
                name="panel_login.html",
                context={
                    "site_name": SITE_NAME,
                    "site_badge": SITE_BADGE,
                    "error": None,
                },
                status_code=200,
            )

    origin = resolve_site_origin(request)
    return templates.TemplateResponse(
        request=request,
        name="panel.html",
        context={
            "site_name": SITE_NAME,
            "site_badge": SITE_BADGE,
            "origin": origin,
            "admin_protected": bool(expected),
        },
    )


@app.post("/panel/login", include_in_schema=False)
async def panel_login(request: Request, token: str = Form("")) -> Response:
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    if not expected:
        return RedirectResponse(url="/panel", status_code=303)
    if secrets.compare_digest(token.strip(), expected):
        response = RedirectResponse(url="/panel", status_code=303)
        response.set_cookie(
            key="admin_token",
            value=expected,
            httponly=True,
            samesite="lax",
            secure=_is_https_request(request),
            max_age=60 * 60 * 24 * 30,
            path="/",
        )
        return response
    return templates.TemplateResponse(
        request=request,
        name="panel_login.html",
        context={
            "site_name": SITE_NAME,
            "site_badge": SITE_BADGE,
            "error": "Token inválido. Revisa tu ADMIN_TOKEN.",
        },
        status_code=401,
    )


@app.post("/panel/logout", include_in_schema=False)
async def panel_logout() -> RedirectResponse:
    response = RedirectResponse(url="/panel", status_code=303)
    response.delete_cookie("admin_token", path="/")
    return response


@app.get("/go/{offer_slug}", include_in_schema=False)
async def affiliate_redirect(
    offer_slug: str,
    from_path: str = Query("/", alias="from"),
) -> RedirectResponse:
    target = record_affiliate_click(offer_slug, from_path)
    if not target:
        raise HTTPException(status_code=404, detail="Oferta no encontrada.")
    return RedirectResponse(url=target, status_code=302)


@app.get("/robots.txt", include_in_schema=False)
async def robots_txt(request: Request) -> PlainTextResponse:
    origin = resolve_site_origin(request)
    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/\n"
        "Disallow: /downloads/\n\n"
        "User-agent: OAI-SearchBot\n"
        "Allow: /\n\n"
        f"Sitemap: {origin}/sitemap.xml\n"
    )
    return PlainTextResponse(body, media_type="text/plain; charset=utf-8")


@app.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml(request: Request) -> Response:
    origin = resolve_site_origin(request)
    from xml.sax.saxutils import escape as xml_escape

    url_entries: list[str] = []
    for page in get_all_pages():
        loc = f"{origin}{page['path']}" if page["path"] != "/" else f"{origin}/"
        url_entries.append(
            "  <url>\n"
            f"    <loc>{xml_escape(loc)}</loc>\n"
            f"    <lastmod>{LASTMOD_DATE}</lastmod>\n"
            f"    <changefreq>{page.get('changefreq', 'weekly')}</changefreq>\n"
            f"    <priority>{page.get('priority', '0.8')}</priority>\n"
            "  </url>"
        )
    for legal_path in ("/privacidad", "/terminos", "/dmca", "/contacto"):
        url_entries.append(
            "  <url>\n"
            f"    <loc>{xml_escape(f'{origin}{legal_path}')}</loc>\n"
            f"    <lastmod>{LASTMOD_DATE}</lastmod>\n"
            "    <changefreq>monthly</changefreq>\n"
            "    <priority>0.4</priority>\n"
            "  </url>"
        )
    xml_body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(url_entries)
        + "\n</urlset>\n"
    )
    return Response(content=xml_body, media_type="application/xml; charset=utf-8")


@app.get("/manifest.webmanifest", include_in_schema=False)
async def web_manifest() -> JSONResponse:
    manifest = {
        "name": f"{SITE_NAME} — Descargar Videos Gratis",
        "short_name": SITE_NAME,
        "description": "Descarga videos públicos y convierte formatos multimedia en español.",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#090b10",
        "theme_color": "#ff5a36",
        "lang": "es",
        "icons": [
            {
                "src": "/static/favicon.svg",
                "sizes": "any",
                "type": "image/svg+xml",
            }
        ],
    }
    return JSONResponse(content=manifest, media_type="application/manifest+json")


@app.get("/api/health")
async def api_health() -> dict[str, Any]:
    versions = get_tool_versions()
    return {
        "status": "ok",
        **versions,
        "active_tasks": task_manager.active_count(),
    }


@app.post("/api/analyze")
async def api_analyze(request: Request, payload: AnalyzeRequest) -> dict[str, Any]:
    await enforce_tool_access_policy(request)
    _check_rate_limit(request, "analyze", limit=40)
    try:
        await asyncio.to_thread(validate_external_url, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        result = await asyncio.to_thread(analyze_url, payload.url, payload.allow_playlist)
        record_tool_event("analyze", "/", str(result.get("platform") or ""), str(result.get("type") or ""))
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        status_code, msg = translate_ytdlp_error(exc)
        raise HTTPException(status_code=status_code, detail=msg) from exc


@app.get("/api/thumbnail")
async def api_thumbnail(request: Request, url: str = Query(..., min_length=8, max_length=2048)) -> Response:
    _check_rate_limit(request, "thumbnail", limit=60)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    async with httpx.AsyncClient(follow_redirects=False, timeout=10.0) as client:
        for _ in range(4):
            try:
                current_url = await asyncio.to_thread(validate_external_url, url)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            try:
                async with client.stream("GET", current_url, headers=headers) as resp:
                    if resp.status_code in {301, 302, 303, 307, 308} and resp.headers.get("location"):
                        url = urljoin(str(resp.url), resp.headers["location"])
                        continue
                    if resp.status_code != 200:
                        raise HTTPException(status_code=502, detail="Miniatura no disponible.")
                    content_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                    if not content_type.startswith("image/"):
                        raise HTTPException(status_code=400, detail="El recurso no es una imagen válida.")

                    body = bytearray()
                    async for chunk in resp.aiter_bytes(chunk_size=65536):
                        if len(body) + len(chunk) > MAX_THUMBNAIL_BYTES:
                            raise HTTPException(status_code=413, detail="La miniatura supera el tamaño permitido.")
                        body.extend(chunk)
                    if not body:
                        raise HTTPException(status_code=502, detail="Miniatura no disponible.")
                    return Response(
                        content=bytes(body), media_type=content_type,
                        headers={"Cache-Control": "public, max-age=3600"},
                    )
            except httpx.HTTPError as exc:
                raise HTTPException(status_code=502, detail="No se pudo cargar la miniatura.") from exc
    raise HTTPException(status_code=502, detail="Demasiadas redirecciones al cargar la miniatura.")


@app.post("/api/download", status_code=202)
async def api_download(
    request: Request,
    payload: DownloadRequest,
    background_tasks: BackgroundTasks,
) -> JSONResponse:
    await enforce_tool_access_policy(request)
    _check_rate_limit(request, "download", limit=15)
    _check_concurrency_limit()
    sid, created_sid = _get_or_create_sid(request)
    session_dir = _session_downloads_dir(sid)
    try:
        safe_url = await asyncio.to_thread(validate_external_url, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _check_concurrency_limit()
    preset_label = _preset_label(payload.preset_id, payload.format_id)
    record_tool_event("download", "/", "", preset_label)
    record = task_manager.create_task(
        kind="download",
        title=payload.title_hint or "Video de Internet",
        url=safe_url,
        preset_label=preset_label,
        owner_sid=sid,
    )

    background_tasks.add_task(
        run_download_task,
        task_manager,
        record.task_id,
        safe_url,
        payload.preset_id,
        payload.format_id,
        payload.include_audio,
        payload.title_hint,
        session_dir,
    )

    resp = JSONResponse(status_code=202, content=record.to_dict())
    if created_sid:
        _attach_sid_cookie(resp, request, sid)
    return resp


@app.post("/api/subtitles")
async def api_subtitles(request: Request, payload: SubtitleRequest) -> JSONResponse:
    await enforce_tool_access_policy(request)
    _check_rate_limit(request, "subtitles", limit=20)
    sid, created_sid = _get_or_create_sid(request)
    session_dir = _session_downloads_dir(sid)
    try:
        safe_url = await asyncio.to_thread(validate_external_url, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        result = await asyncio.to_thread(
            extract_subtitle_content,
            safe_url,
            payload.lang,
            payload.auto,
            payload.format,
            session_dir,
        )
        record_tool_event("subtitles", "/", "YouTube", f"{payload.lang}:{payload.format}")
        resp = JSONResponse(status_code=200, content=result)
        if created_sid:
            _attach_sid_cookie(resp, request, sid)
        return resp
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        status_code, msg = translate_ytdlp_error(exc)
        raise HTTPException(status_code=status_code, detail=msg) from exc


@app.post("/api/convert", status_code=202)
async def api_convert(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    target_format: str = Form("mp3"),
    quality: str = Form("medium"),
    gif_fps: int = Form(12),
    gif_width: int = Form(480),
    start_time: float | None = Form(None),
    duration: float | None = Form(None),
) -> JSONResponse:
    await enforce_tool_access_policy(request)
    _check_rate_limit(request, "convert", limit=15)
    _check_concurrency_limit()
    sid, created_sid = _get_or_create_sid(request)
    session_dir = _session_downloads_dir(sid)

    fmt = target_format.lower().strip()
    if fmt not in ALLOWED_TARGET_FORMATS:
        raise HTTPException(status_code=400, detail="Formato de salida no soportado.")
    if start_time is not None and (not math.isfinite(start_time) or start_time < 0):
        raise HTTPException(status_code=400, detail="El inicio debe ser cero o un número positivo.")
    if duration is not None and (not math.isfinite(duration) or duration <= 0):
        raise HTTPException(status_code=400, detail="La duración debe ser positiva.")

    qual = quality.lower().strip()
    if qual not in ALLOWED_QUALITIES:
        qual = "medium"

    original_name = file.filename or "archivo.mp4"
    src_ext = Path(original_name).suffix.lower()
    if src_ext not in ALLOWED_CONVERT_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Extensión '{src_ext or 'desconocida'}' no soportada para conversión.",
        )

    job_uuid = uuid.uuid4().hex[:12]
    work_dir = TMP_DIR / f"conv_{job_uuid}"
    work_dir.mkdir(parents=True, exist_ok=True)
    input_path = work_dir / f"input{src_ext}"

    total_written = 0
    try:
        with input_path.open("wb") as out_f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > MAX_CONVERT_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="El archivo supera el límite de 2 GB.",
                    )
                out_f.write(chunk)
    except HTTPException:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail="Error al guardar el archivo subido.") from exc
    finally:
        await file.close()

    if total_written == 0:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="El archivo subido está vacío.")

    # Another request may have taken the last slot during the upload.
    try:
        _check_concurrency_limit()
    except HTTPException:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise

    safe_title = sanitize_filename(Path(original_name).stem)
    record_tool_event("convert", "/", "", fmt.upper())
    record = task_manager.create_task(
        kind="convert",
        title=f"{safe_title} → {fmt.upper()}",
        url="",
        preset_label=f"Convertir a {fmt.upper()}",
        owner_sid=sid,
    )

    background_tasks.add_task(
        run_convert_task,
        task_manager,
        record.task_id,
        input_path,
        original_name,
        fmt,
        qual,
        gif_fps,
        gif_width,
        start_time,
        duration,
        session_dir,
    )

    resp = JSONResponse(status_code=202, content=record.to_dict())
    if created_sid:
        _attach_sid_cookie(resp, request, sid)
    return resp


@app.get("/api/tasks")
async def api_list_tasks(request: Request) -> JSONResponse:
    sid, created_sid = _get_or_create_sid(request)
    resp = JSONResponse(content={"tasks": task_manager.list_tasks(owner_sid=sid)})
    if created_sid:
        _attach_sid_cookie(resp, request, sid)
    return resp


@app.get("/api/tasks/{task_id}")
async def api_get_task(request: Request, task_id: str) -> JSONResponse:
    sid, created_sid = _get_or_create_sid(request)
    task = task_manager.get_task(task_id, owner_sid=sid)
    if task is None:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    resp = JSONResponse(content=task)
    if created_sid:
        _attach_sid_cookie(resp, request, sid)
    return resp


@app.get("/api/tasks/{task_id}/events")
async def api_task_events(request: Request, task_id: str) -> StreamingResponse:
    sid, _ = _get_or_create_sid(request)
    if task_manager.get_task(task_id, owner_sid=sid) is None:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    return StreamingResponse(
        task_manager.subscribe(task_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/tasks/{task_id}/cancel")
async def api_cancel_task(request: Request, task_id: str) -> JSONResponse:
    sid, created_sid = _get_or_create_sid(request)
    task = task_manager.cancel_task(task_id, owner_sid=sid)
    if task is None:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    resp = JSONResponse(content=task)
    if created_sid:
        _attach_sid_cookie(resp, request, sid)
    return resp


@app.get("/api/downloads")
async def api_list_downloads(request: Request) -> JSONResponse:
    sid, created_sid = _get_or_create_sid(request)
    session_dir = _session_downloads_dir(sid)
    items: list[dict[str, Any]] = []
    now = time.time()
    try:
        files = list(session_dir.iterdir())
    except FileNotFoundError:
        files = []
    for p in files:
        try:
            if not p.is_file():
                continue
            stat = p.stat()
        except FileNotFoundError:
            continue  # Cleanup can run concurrently.
        remaining = stat.st_mtime + DOWNLOAD_TTL_SECONDS - now
        if remaining <= 0:
            continue
        ext = p.suffix.lower()
        encoded_name = quote(p.name, safe="")
        items.append(
            {
                "filename": p.name,
                "size": stat.st_size,
                "ext": ext.lstrip("."),
                "kind": _classify_media_kind(ext),
                "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                "expires_in": math.ceil(remaining),
                "download_url": f"/api/downloads/{encoded_name}",
                "preview_url": f"/api/downloads/{encoded_name}?inline=1",
            }
        )
    items.sort(key=lambda item: item["modified_at"], reverse=True)
    resp = JSONResponse(content={"files": items})
    if created_sid:
        _attach_sid_cookie(resp, request, sid)
    return resp


@app.get("/api/downloads/{filename}")
async def api_get_download(request: Request, filename: str, inline: int = Query(0)) -> FileResponse:
    sid, _ = _get_or_create_sid(request)
    session_dir = _session_downloads_dir(sid)
    try:
        target = resolve_safe_download_path(filename, session_dir)
        if target.stat().st_mtime + DOWNLOAD_TTL_SECONDS <= time.time():
            raise HTTPException(status_code=404, detail="El archivo ha caducado.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    media_type, _ = mimetypes.guess_type(target.name)
    disposition = build_content_disposition(target.name, inline=bool(inline))
    return FileResponse(
        path=target,
        media_type=media_type or "application/octet-stream",
        headers={"Content-Disposition": disposition},
    )


@app.delete("/api/downloads/{filename}")
async def api_delete_download(request: Request, filename: str) -> dict[str, Any]:
    sid, _ = _get_or_create_sid(request)
    session_dir = _session_downloads_dir(sid)
    try:
        target = resolve_safe_download_path(filename, session_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        target.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail="No se pudo eliminar el archivo.") from exc

    return {"deleted": filename}


class FactoryRunRequest(BaseModel):
    count: int = Field(10, ge=1, le=30)
    cluster: str = Field("auto", max_length=32)
    notify_indexnow: bool = False


@app.get("/api/admin/overview")
async def api_admin_overview(request: Request) -> dict[str, Any]:
    _verify_admin(request)
    all_pages = get_all_pages()
    return {
        "site_name": SITE_NAME,
        "origin": resolve_site_origin(request),
        "total_pages_count": len(all_pages),
        "core_pages_count": len(SEO_PAGES_BY_PATH),
        "analytics": get_analytics_summary(days=14),
        "revenue": get_revenue_summary(days=30),
        "factory": get_factory_status(),
        "offers": list_offers(),
        "settings": get_settings(),
    }


@app.post("/api/admin/factory/run")
async def api_admin_factory_run(request: Request, payload: FactoryRunRequest) -> dict[str, Any]:
    _verify_admin(request)
    origin = resolve_site_origin(request)
    return await asyncio.to_thread(
        run_factory_batch,
        payload.count,
        payload.cluster,
        payload.notify_indexnow,
        origin,
    )


@app.delete("/api/admin/factory/page")
async def api_admin_factory_delete(request: Request, path: str = Query(...)) -> dict[str, Any]:
    _verify_admin(request)
    deleted = delete_factory_page(path)
    if not deleted:
        raise HTTPException(status_code=404, detail="Página de fábrica no encontrada.")
    return {"deleted": path}


@app.post("/api/admin/settings")
async def api_admin_update_settings(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    _verify_admin(request)
    try:
        updated = validate_and_update_settings(payload)
        return {"settings": updated}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/admin/offers/{slug}")
async def api_admin_update_offer(request: Request, slug: str, payload: dict[str, Any]) -> dict[str, Any]:
    _verify_admin(request)
    try:
        updated = update_offer(slug, payload)
        return {"offer": updated}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/admin/indexnow/ping")
async def api_admin_indexnow_ping(request: Request) -> dict[str, Any]:
    _verify_admin(request)
    origin = resolve_site_origin(request)
    urls = [f"{origin}{p['path']}" if p["path"] != "/" else f"{origin}/" for p in get_all_pages()]
    status = await asyncio.to_thread(ping_indexnow, urls, origin)
    return {"status": status, "urls_count": len(urls)}


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


_LEGAL_PAGES: dict[str, dict[str, Any]] = {
    "/privacidad": {
        "path": "/privacidad",
        "breadcrumb": "Política de Privacidad",
        "title": f"Política de Privacidad — {SITE_NAME}",
        "description": f"Información sobre privacidad, cookies técnicas de sesión y eliminación automática de archivos temporales en {SITE_NAME}.",
        "h1": "Política de Privacidad",
        "updated": LASTMOD_DATE,
        "sections": [
            ("1. Datos que tratamos", f"{SITE_NAME} no requiere crear cuentas, contraseñas ni perfiles personales para analizar enlaces públicos o convertir archivos multimedia."),
            ("2. Cookie técnica de sesión", "Asignamos únicamente una cookie técnica aleatoria (puroclip_sid) con el fin exclusivo de aislar tus descargas y conversiones de las de otros visitantes."),
            ("3. Eliminación automática de archivos", "Todos los archivos temporales procesados en el servidor se eliminan automáticamente después de un plazo máximo de 2 horas (o al borrarlos manualmente desde Mis Descargas)."),
            ("4. Métricas y enlaces externos", "Podemos registrar conteos agregados de páginas visitadas y clics hacia herramientas externas recomendadas. Nunca vendemos ni cedemos datos personales a terceros."),
        ],
    },
    "/terminos": {
        "path": "/terminos",
        "breadcrumb": "Términos de Uso",
        "title": f"Términos y Condiciones de Uso — {SITE_NAME}",
        "description": f"Condiciones de uso responsable de {SITE_NAME} para contenido público sin protección DRM y respeto a los derechos de autor.",
        "h1": "Términos y Condiciones de Uso",
        "updated": LASTMOD_DATE,
        "sections": [
            ("1. Uso exclusivo para contenido público", f"{SITE_NAME} está diseñado exclusivamente para analizar y convertir videos o audios de acceso público sin restricciones de sesión ni cifrado DRM."),
            ("2. Responsabilidad sobre derechos de autor", "Cada usuario es responsable de contar con la autorización correspondiente o de que su uso se limite a material libre de derechos, propio o amparado por la legislación aplicable."),
            ("3. Prohibición de abuso", "Queda prohibido el uso automatizado masivo (scraping o sobrecarga de solicitudes), la elusión de medidas técnicas de protección o el uso ilícito del servicio."),
            ("4. Disponibilidad del servicio", "La herramienta se ofrece tal cual y sin garantía de disponibilidad continua frente a bloqueos o cambios en plataformas externas."),
        ],
    },
    "/dmca": {
        "path": "/dmca",
        "breadcrumb": "DMCA y Derechos de Autor",
        "title": f"Política DMCA y Derechos de Autor — {SITE_NAME}",
        "description": f"Cómo funciona el procesamiento temporal sin almacenamiento permanente de terceros en {SITE_NAME} y el canal de solicitudes DMCA.",
        "h1": "Política DMCA y Derechos de Autor",
        "updated": LASTMOD_DATE,
        "sections": [
            ("1. No alojamos bibliotecas de terceros", f"{SITE_NAME} no indexa, almacena ni distribuye catálogos de videos o música de terceros. Únicamente procesa enlaces públicos bajo demanda de forma efímera y aislada por sesión."),
            ("2. Respeto a protecciones técnicas", "El servicio no elude DRM, contenido privado, muros de pago ni cuentas protegidas por inicio de sesión."),
            ("3. Solicitudes de retirada o bloqueo", "Si eres titular de derechos y deseas solicitar el bloqueo de un dominio o ruta específica, envíanos la URL exacta, identificación de la obra protegida y tus datos de contacto a través de la página de Contacto."),
        ],
    },
    "/contacto": {
        "path": "/contacto",
        "breadcrumb": "Contacto",
        "title": f"Contacto y Soporte — {SITE_NAME}",
        "description": f"Canales de contacto para soporte técnico, sugerencias, reportes de errores y consultas legales o DMCA en {SITE_NAME}.",
        "h1": "Contacto y Soporte",
        "updated": LASTMOD_DATE,
        "sections": [
            ("1. Soporte técnico y sugerencias", "Si detectas un enlace público que falla al analizarse o un error al convertir un formato, indícanos la URL pública exacta y el formato elegido para revisarlo."),
            ("2. Avisos legales y DMCA", "Las solicitudes de propiedad intelectual, privacidad o bloqueo de URLs se revisan de forma prioritaria. Incluye la URL concreta y una breve acreditación de titularidad."),
            ("3. Canal directo", "Correo administrativo de soporte y cumplimiento: soporte@aigenio.tech"),
        ],
    },
}


def _render_legal_page(request: Request, page: dict[str, Any]) -> HTMLResponse:
    origin = resolve_site_origin(request)
    canonical_url = f"{origin}{page['path']}"
    legal_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "WebPage",
                    "@id": canonical_url,
                    "url": canonical_url,
                    "name": page["title"],
                    "description": page["description"],
                    "inLanguage": "es",
                },
                {
                    "@type": "BreadcrumbList",
                    "@id": f"{canonical_url}#breadcrumb",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "Inicio", "item": f"{origin}/"},
                        {"@type": "ListItem", "position": 2, "name": page["breadcrumb"], "item": canonical_url},
                    ],
                },
            ],
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")
    return templates.TemplateResponse(
        request=request,
        name="legal.html",
        context={
            "site_name": SITE_NAME,
            "site_badge": SITE_BADGE,
            "origin": origin,
            "canonical_url": canonical_url,
            "page": page,
            "json_ld": legal_ld,
        },
    )


@app.get("/privacidad", include_in_schema=False)
async def legal_privacidad(request: Request) -> HTMLResponse:
    return _render_legal_page(request, _LEGAL_PAGES["/privacidad"])


@app.get("/terminos", include_in_schema=False)
async def legal_terminos(request: Request) -> HTMLResponse:
    return _render_legal_page(request, _LEGAL_PAGES["/terminos"])


@app.get("/dmca", include_in_schema=False)
async def legal_dmca(request: Request) -> HTMLResponse:
    return _render_legal_page(request, _LEGAL_PAGES["/dmca"])


@app.get("/contacto", include_in_schema=False)
async def legal_contacto(request: Request) -> HTMLResponse:
    return _render_legal_page(request, _LEGAL_PAGES["/contacto"])


@app.get("/{full_path:path}", include_in_schema=False)
async def dynamic_seo_or_404(request: Request, full_path: str) -> Response:
    settings = get_settings()
    indexnow_key = settings.get("indexnow_key", "")
    if indexnow_key and full_path == f"{indexnow_key}.txt":
        return PlainTextResponse(indexnow_key, media_type="text/plain; charset=utf-8")

    page = get_page_by_path(f"/{full_path}")
    if page is not None:
        return _render_seo_page(request, page)

    raise HTTPException(status_code=404, detail="Página no encontrada.")
