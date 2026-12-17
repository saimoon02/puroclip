"""FastAPI application entrypoint and API routes for SaveLocal."""

from __future__ import annotations

import asyncio
import mimetypes
import os
import secrets
import shutil
import subprocess
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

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
    MAX_CONVERT_UPLOAD_BYTES,
    MAX_THUMBNAIL_BYTES,
    STATIC_DIR,
    TEMPLATES_DIR,
    TMP_DIR,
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


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cleanup_stale_tmp()
    init_db()
    seed_initial_factory_wave()
    task_manager.set_loop(asyncio.get_running_loop())
    yield


app = FastAPI(title=SITE_NAME, version="1.2.0", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=500)
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@app.middleware("http")
async def add_seo_and_security_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/") or path == "/panel" or path.startswith("/panel/") or path.startswith("/go/"):
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
    elif path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "public, max-age=86400")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


def _is_https_request(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or proto == "https"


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
    return templates.TemplateResponse(
        request=request,
        name="landing.html",
        context=ctx,
    )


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
async def api_analyze(payload: AnalyzeRequest) -> dict[str, Any]:
    try:
        validate_external_url(payload.url)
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
async def api_thumbnail(url: str = Query(..., min_length=8, max_length=2048)) -> Response:
    try:
        safe_url = validate_external_url(url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    async with httpx.AsyncClient(follow_redirects=True, timeout=10.0) as client:
        try:
            resp = await client.get(
                safe_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            )
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail="No se pudo cargar la miniatura.") from exc

    # Re-validate final URL after any HTTP redirects (anti-SSRF redirect guard)
    try:
        validate_external_url(str(resp.url))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail="Miniatura no disponible.")

    content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="El recurso no es una imagen válida.")

    if len(resp.content) > MAX_THUMBNAIL_BYTES:
        raise HTTPException(status_code=413, detail="La miniatura supera el tamaño permitido.")

    return Response(
        content=resp.content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.post("/api/download", status_code=202)
async def api_download(payload: DownloadRequest, background_tasks: BackgroundTasks) -> JSONResponse:
    try:
        safe_url = validate_external_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    preset_label = _preset_label(payload.preset_id, payload.format_id)
    record_tool_event("download", "/", "", preset_label)
    record = task_manager.create_task(
        kind="download",
        title=payload.title_hint or "Video de Internet",
        url=safe_url,
        preset_label=preset_label,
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
    )

    return JSONResponse(status_code=202, content=record.to_dict())


@app.post("/api/subtitles")
async def api_subtitles(payload: SubtitleRequest) -> dict[str, Any]:
    try:
        safe_url = validate_external_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        result = await asyncio.to_thread(
            extract_subtitle_content,
            safe_url,
            payload.lang,
            payload.auto,
            payload.format,
        )
        record_tool_event("subtitles", "/", "YouTube", f"{payload.lang}:{payload.format}")
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        status_code, msg = translate_ytdlp_error(exc)
        raise HTTPException(status_code=status_code, detail=msg) from exc


@app.post("/api/convert", status_code=202)
async def api_convert(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    target_format: str = Form("mp3"),
    quality: str = Form("medium"),
    gif_fps: int = Form(12),
    gif_width: int = Form(480),
    start_time: float | None = Form(None),
    duration: float | None = Form(None),
) -> JSONResponse:
    fmt = target_format.lower().strip()
    if fmt not in ALLOWED_TARGET_FORMATS:
        raise HTTPException(status_code=400, detail="Formato de salida no soportado.")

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

    safe_title = sanitize_filename(Path(original_name).stem)
    record_tool_event("convert", "/", "", fmt.upper())
    record = task_manager.create_task(
        kind="convert",
        title=f"{safe_title} → {fmt.upper()}",
        url="",
        preset_label=f"Convertir a {fmt.upper()}",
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
    )

    return JSONResponse(status_code=202, content=record.to_dict())


@app.get("/api/tasks")
async def api_list_tasks() -> dict[str, Any]:
    return {"tasks": task_manager.list_tasks()}


@app.get("/api/tasks/{task_id}")
async def api_get_task(task_id: str) -> dict[str, Any]:
    task = task_manager.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    return task


@app.get("/api/tasks/{task_id}/events")
async def api_task_events(task_id: str) -> StreamingResponse:
    if task_manager.get_task(task_id) is None:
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
async def api_cancel_task(task_id: str) -> dict[str, Any]:
    task = task_manager.cancel_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")
    return task


@app.get("/api/downloads")
async def api_list_downloads() -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    if DOWNLOADS_DIR.exists():
        files = [p for p in DOWNLOADS_DIR.iterdir() if p.is_file()]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for p in files:
            stat = p.stat()
            ext = p.suffix.lower()
            from urllib.parse import quote

            encoded_name = quote(p.name, safe="")
            items.append(
                {
                    "filename": p.name,
                    "size": stat.st_size,
                    "ext": ext.lstrip("."),
                    "kind": _classify_media_kind(ext),
                    "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                    "download_url": f"/api/downloads/{encoded_name}",
                    "preview_url": f"/api/downloads/{encoded_name}?inline=1",
                }
            )
    return {"files": items, "downloads_dir": str(DOWNLOADS_DIR)}


@app.get("/api/downloads/{filename}")
async def api_get_download(filename: str, inline: int = Query(0)) -> FileResponse:
    try:
        target = resolve_safe_download_path(filename, DOWNLOADS_DIR)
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
async def api_delete_download(filename: str) -> dict[str, Any]:
    try:
        target = resolve_safe_download_path(filename, DOWNLOADS_DIR)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        target.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail="No se pudo eliminar el archivo.") from exc

    return {"deleted": filename}


@app.post("/api/downloads/open-folder")
async def api_open_folder() -> dict[str, Any]:
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.Popen(["explorer", str(DOWNLOADS_DIR)])
    except OSError as exc:
        raise HTTPException(status_code=500, detail="No se pudo abrir el explorador de archivos.") from exc
    return {"opened": str(DOWNLOADS_DIR)}


@app.post("/api/downloads/{filename}/reveal")
async def api_reveal_file(filename: str) -> dict[str, Any]:
    try:
        target = resolve_safe_download_path(filename, DOWNLOADS_DIR)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        subprocess.Popen(["explorer", f"/select,{target}"])
    except OSError as exc:
        raise HTTPException(status_code=500, detail="No se pudo abrir el explorador de archivos.") from exc
    return {"revealed": target.name}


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
