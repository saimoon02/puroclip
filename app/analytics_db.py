"""Persistent SQLite storage for PuroClip analytics, Fábrica SEO, and monetization."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

from fastapi import Request

from app.config import DATA_DIR, DB_PATH

_DB_LOCK = threading.Lock()

_GA4_RE = re.compile(r"^G-[A-Z0-9]{6,20}$")
_ADSENSE_CLIENT_RE = re.compile(r"^ca-pub-\d{10,20}$")
_ADSENSE_SLOT_RE = re.compile(r"^\d{5,20}$")
_GSC_CODE_RE = re.compile(r"^[A-Za-z0-9_=-]{8,128}$")
_COUNTRIES_RE = re.compile(r"^[A-Z]{2}(,[A-Z]{2})*$")
_PROXYCHECK_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{0,128}$")

_DEFAULT_OFFERS: list[dict[str, Any]] = [
    {
        "slug": "opusclip",
        "category": "video_creator",
        "partner_name": "OpusClip",
        "badge": "IA Clips",
        "headline": "Convierte videos largos en 10 Shorts/Reels virales con IA",
        "description": "Recorta automáticamente los mejores momentos con subtítulos dinámicos listos para TikTok, Reels y YouTube Shorts.",
        "cta_text": "Probar OpusClip gratis",
        "target_url": "https://www.opus.pro/",
        "est_epc_usd": 0.25,
        "active": 1,
    },
    {
        "slug": "capcut-pro",
        "category": "video_creator",
        "partner_name": "CapCut Web",
        "badge": "Editor",
        "headline": "Edita tus Reels y TikToks descargados en minutos",
        "description": "Añade transiciones, subtítulos automáticos y plantillas verticales sin marca de agua desde el navegador.",
        "cta_text": "Abrir CapCut",
        "target_url": "https://www.capcut.com/",
        "est_epc_usd": 0.12,
        "active": 1,
    },
    {
        "slug": "elevenlabs-audio",
        "category": "subtitles_ai",
        "partner_name": "ElevenLabs",
        "badge": "Voz IA",
        "headline": "Dobla o narra tus transcripciones con voces IA realistas",
        "description": "Transforma subtítulos y guiones en locuciones naturales en español o traduce videos a 29 idiomas.",
        "cta_text": "Generar voz con ElevenLabs",
        "target_url": "https://elevenlabs.io/",
        "est_epc_usd": 0.20,
        "active": 1,
    },
    {
        "slug": "epidemic-sound",
        "category": "audio_music",
        "partner_name": "Epidemic Sound",
        "badge": "Música",
        "headline": "Música y efectos de sonido sin copyright para creadores",
        "description": "Evita reclamaciones de derechos de autor en YouTube, TikTok e Instagram con pistas licenciadas.",
        "cta_text": "Explorar catálogo",
        "target_url": "https://www.epidemicsound.com/",
        "est_epc_usd": 0.18,
        "active": 1,
    },
    {
        "slug": "nordvpn-privacidad",
        "category": "privacy_vpn",
        "partner_name": "NordVPN",
        "badge": "Privacidad",
        "headline": "Navega y descarga contenido público con conexión cifrada",
        "description": "Protege tu IP y evita bloqueos regionales al acceder a recursos multimedia públicos.",
        "cta_text": "Ver oferta NordVPN",
        "target_url": "https://nordvpn.com/",
        "est_epc_usd": 0.30,
        "active": 1,
    },
    {
        "slug": "hostinger-web",
        "category": "general",
        "partner_name": "Hostinger",
        "badge": "Hosting",
        "headline": "Lanza tu propia web o proyecto online en minutos",
        "description": "Alojamiento rápido con dominio incluido ideal para proyectos SEO, tiendas o portafolios.",
        "cta_text": "Ver planes Hostinger",
        "target_url": "https://www.hostinger.com/",
        "est_epc_usd": 0.22,
        "active": 1,
    },
]


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    """Create tables and seed default settings and contextual affiliate offers."""
    with _DB_LOCK:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS page_views (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL,
                    source TEXT NOT NULL,
                    referrer_host TEXT NOT NULL DEFAULT '',
                    country TEXT NOT NULL DEFAULT 'OTHER',
                    utm_source TEXT NOT NULL DEFAULT '',
                    utm_campaign TEXT NOT NULL DEFAULT '',
                    device TEXT NOT NULL DEFAULT 'desktop',
                    view_date TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pv_date ON page_views(view_date);
                CREATE INDEX IF NOT EXISTS idx_pv_path ON page_views(path);

                CREATE TABLE IF NOT EXISTS tool_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    path TEXT NOT NULL DEFAULT '/',
                    platform TEXT NOT NULL DEFAULT '',
                    detail TEXT NOT NULL DEFAULT '',
                    event_date TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_te_date ON tool_events(event_date);

                CREATE TABLE IF NOT EXISTS affiliate_offers (
                    slug TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    partner_name TEXT NOT NULL,
                    badge TEXT NOT NULL,
                    headline TEXT NOT NULL,
                    description TEXT NOT NULL,
                    cta_text TEXT NOT NULL,
                    target_url TEXT NOT NULL,
                    est_epc_usd REAL NOT NULL DEFAULT 0.10,
                    active INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS affiliate_clicks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    offer_slug TEXT NOT NULL,
                    source_path TEXT NOT NULL DEFAULT '/',
                    partner_name TEXT NOT NULL,
                    est_epc_usd REAL NOT NULL DEFAULT 0.10,
                    click_date TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ac_date ON affiliate_clicks(click_date);

                CREATE TABLE IF NOT EXISTS seo_factory_pages (
                    path TEXT PRIMARY KEY,
                    cluster TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    indexnow_notified INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS factory_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pages_created INTEGER NOT NULL,
                    cluster TEXT NOT NULL,
                    indexnow_status TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ip_reputation_cache (
                    ip TEXT PRIMARY KEY,
                    country TEXT NOT NULL DEFAULT '',
                    is_vpn INTEGER NOT NULL DEFAULT 0,
                    provider TEXT NOT NULL DEFAULT '',
                    checked_at INTEGER NOT NULL
                );
                """
            )

            defaults = {
                "adsense_enabled": "false",
                "adsense_client_id": "",
                "adsense_slot_top": "",
                "adsense_slot_bottom": "",
                "affiliates_enabled": "true",
                "rpm_usd": "3.00",
                "affiliate_epc_usd": "0.10",
                "affiliate_ctr_pct": "1.0",
                "target_daily_usd": "179.0",
                "ga4_measurement_id": "",
                "gsc_verification_code": "",
                "indexnow_key": secrets.token_hex(16),
                "block_us_enabled": "true",
                "blocked_countries": "US",
                "block_vpn_enabled": "true",
                "proxycheck_api_key": "",
                "anti_adblock_enabled": "true",
            }
            for k, v in defaults.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (k, v),
                )

            for offer in _DEFAULT_OFFERS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO affiliate_offers
                    (slug, category, partner_name, badge, headline, description, cta_text, target_url, est_epc_usd, active)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        offer["slug"],
                        offer["category"],
                        offer["partner_name"],
                        offer["badge"],
                        offer["headline"],
                        offer["description"],
                        offer["cta_text"],
                        offer["target_url"],
                        offer["est_epc_usd"],
                        offer["active"],
                    ),
                )
            conn.commit()
        finally:
            conn.close()


def _utc_now() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%d"), now.isoformat(timespec="seconds")


def get_settings() -> dict[str, str]:
    """Return all key/value settings from SQLite."""
    with _DB_LOCK:
        conn = _connect()
        try:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {row["key"]: row["value"] for row in rows}
        finally:
            conn.close()


def get_cached_ip_reputation(ip: str, ttl_seconds: int = 86400) -> dict[str, Any] | None:
    """Return cached IP geo/VPN classification if fresh, else None."""
    now = int(time.time())
    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT country, is_vpn, provider, checked_at FROM ip_reputation_cache WHERE ip = ?",
                (ip,),
            ).fetchone()
            if row is None or (now - int(row["checked_at"])) > ttl_seconds:
                return None
            return {
                "country": str(row["country"] or ""),
                "is_vpn": bool(row["is_vpn"]),
                "provider": str(row["provider"] or ""),
            }
        finally:
            conn.close()


def set_cached_ip_reputation(ip: str, country: str, is_vpn: bool, provider: str = "") -> None:
    """Cache an IP geo/VPN lookup result in SQLite."""
    now = int(time.time())
    with _DB_LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO ip_reputation_cache (ip, country, is_vpn, provider, checked_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(ip) DO UPDATE SET
                    country = excluded.country,
                    is_vpn = excluded.is_vpn,
                    provider = excluded.provider,
                    checked_at = excluded.checked_at
                """,
                (ip[:64], country.upper()[:8], 1 if is_vpn else 0, provider[:120], now),
            )
            conn.commit()
        finally:
            conn.close()


def validate_and_update_settings(updates: dict[str, Any]) -> dict[str, str]:
    """Validate monetization/analytics IDs strictly and persist settings."""
    cleaned: dict[str, str] = {}

    if "adsense_enabled" in updates:
        cleaned["adsense_enabled"] = "true" if str(updates["adsense_enabled"]).lower() in {"true", "1", "yes"} else "false"

    if "affiliates_enabled" in updates:
        cleaned["affiliates_enabled"] = "true" if str(updates["affiliates_enabled"]).lower() in {"true", "1", "yes"} else "false"

    for bool_key in ("block_us_enabled", "block_vpn_enabled", "anti_adblock_enabled"):
        if bool_key in updates:
            cleaned[bool_key] = "true" if str(updates[bool_key]).lower() in {"true", "1", "yes"} else "false"

    if "blocked_countries" in updates:
        raw_c = str(updates["blocked_countries"] or "").upper()
        parts = [p.strip() for p in raw_c.split(",") if p.strip()]
        normalized = ",".join(dict.fromkeys(parts))
        if normalized and not _COUNTRIES_RE.match(normalized):
            raise ValueError("Los países bloqueados deben ser códigos ISO de 2 letras separados por coma (ej. US o US,GB).")
        cleaned["blocked_countries"] = normalized

    if "proxycheck_api_key" in updates:
        val = str(updates["proxycheck_api_key"] or "").strip()
        if not _PROXYCHECK_KEY_RE.match(val):
            raise ValueError("La API Key de proxycheck.io contiene caracteres inválidos.")
        cleaned["proxycheck_api_key"] = val

    if "adsense_client_id" in updates:
        val = str(updates["adsense_client_id"] or "").strip()
        if val and not _ADSENSE_CLIENT_RE.match(val):
            raise ValueError("El ID de AdSense debe tener el formato ca-pub-1234567890123456.")
        cleaned["adsense_client_id"] = val

    for slot_key in ("adsense_slot_top", "adsense_slot_bottom"):
        if slot_key in updates:
            val = str(updates[slot_key] or "").strip()
            if val and not _ADSENSE_SLOT_RE.match(val):
                raise ValueError(f"El bloque {slot_key} debe ser numérico (5 a 20 dígitos).")
            cleaned[slot_key] = val

    if "ga4_measurement_id" in updates:
        val = str(updates["ga4_measurement_id"] or "").strip().upper()
        if val and not _GA4_RE.match(val):
            raise ValueError("El ID de Google Analytics 4 debe tener el formato G-XXXXXXXXXX.")
        cleaned["ga4_measurement_id"] = val

    if "gsc_verification_code" in updates:
        val = str(updates["gsc_verification_code"] or "").strip()
        if val and not _GSC_CODE_RE.match(val):
            raise ValueError("El código de verificación de Search Console contiene caracteres inválidos.")
        cleaned["gsc_verification_code"] = val

    for num_key, lo, hi in (
        ("rpm_usd", 0.0, 200.0),
        ("affiliate_epc_usd", 0.0, 50.0),
        ("affiliate_ctr_pct", 0.0, 50.0),
        ("target_daily_usd", 1.0, 100000.0),
    ):
        if num_key in updates:
            try:
                fval = float(updates[num_key])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Valor numérico inválido para {num_key}.") from exc
            if not (lo <= fval <= hi):
                raise ValueError(f"{num_key} debe estar entre {lo} y {hi}.")
            cleaned[num_key] = f"{fval:.2f}"

    if cleaned:
        with _DB_LOCK:
            conn = _connect()
            try:
                for k, v in cleaned.items():
                    conn.execute(
                        "INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (k, v),
                    )
                conn.commit()
            finally:
                conn.close()

    return get_settings()


def _classify_referrer(referer: str, utm_source: str, host_header: str) -> tuple[str, str]:
    utm_low = utm_source.lower().strip()
    if utm_low in {"tiktok", "instagram", "facebook", "reels", "shorts", "x", "twitter"}:
        return "social", utm_low
    if utm_low == "youtube":
        return "youtube", "youtube"
    if utm_low == "google":
        return "google", "google"

    if not referer:
        return "direct", ""

    parsed = urlparse(referer)
    ref_host = (parsed.hostname or "").lower().strip()
    current_host = (host_header.split(":")[0] if host_header else "").lower().strip()
    if not ref_host or ref_host == current_host:
        return "direct", ref_host

    if "google." in ref_host:
        return "google", ref_host
    if any(ai in ref_host for ai in ("chatgpt.com", "chat.openai.com", "perplexity.ai", "claude.ai", "gemini.google.com", "copilot.microsoft.com")):
        return "ai", ref_host
    if "youtube.com" in ref_host or "youtu.be" in ref_host:
        return "youtube", ref_host
    if any(s in ref_host for s in ("tiktok.com", "instagram.com", "facebook.com", "fb.com", "t.co", "x.com", "twitter.com", "reddit.com", "pinterest.", "threads.net")):
        return "social", ref_host
    if any(se in ref_host for se in ("bing.com", "duckduckgo.com", "yahoo.com", "yandex.", "ecosia.org")):
        return "other_search", ref_host

    return "direct", ref_host


def _detect_country(request: Request) -> str:
    cf_country = (request.headers.get("cf-ipcountry") or "").strip().upper()
    if len(cf_country) == 2 and cf_country.isalpha() and cf_country not in {"XX", "T1"}:
        return cf_country
    accept_lang = (request.headers.get("accept-language") or "").lower()
    for tag, code in (
        ("es-es", "ES"),
        ("es-mx", "MX"),
        ("es-co", "CO"),
        ("es-ar", "AR"),
        ("es-pe", "PE"),
        ("es-cl", "CL"),
        ("es-419", "LATAM"),
        ("en-us", "US"),
    ):
        if tag in accept_lang:
            return code
    if accept_lang.startswith("es"):
        return "ES"
    if accept_lang.startswith("en"):
        return "US"
    return "OTHER"


def record_page_view(request: Request, path: str) -> None:
    """Persist an organic or direct page view."""
    ua = (request.headers.get("user-agent") or "").lower()
    if any(bot in ua for bot in ("googlebot", "bingbot", "yandexbot", "duckduckbot", "ahrefsbot", "semrushbot")):
        return

    utm_source = (request.query_params.get("utm_source") or "").strip()[:64]
    utm_campaign = (request.query_params.get("utm_campaign") or "").strip()[:64]
    referer = request.headers.get("referer") or ""
    host_header = request.headers.get("host") or ""
    source, ref_host = _classify_referrer(referer, utm_source, host_header)
    country = _detect_country(request)
    device = "mobile" if any(m in ua for m in ("mobile", "android", "iphone", "ipad")) else "desktop"
    view_date, created_at = _utc_now()

    with _DB_LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO page_views
                (path, source, referrer_host, country, utm_source, utm_campaign, device, view_date, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (path, source, ref_host, country, utm_source, utm_campaign, device, view_date, created_at),
            )
            conn.commit()
        finally:
            conn.close()


def record_tool_event(event_type: str, path: str = "/", platform: str = "", detail: str = "") -> None:
    """Persist a download/convert/analyze/subtitles usage event."""
    event_date, created_at = _utc_now()
    with _DB_LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO tool_events (event_type, path, platform, detail, event_date, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_type[:32], path[:200], platform[:64], detail[:120], event_date, created_at),
            )
            conn.commit()
        finally:
            conn.close()


def list_offers() -> list[dict[str, Any]]:
    """Return all configured contextual affiliate offers."""
    with _DB_LOCK:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM affiliate_offers ORDER BY category, slug").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_offer_for_category(category: str) -> dict[str, Any] | None:
    """Return the best active affiliate offer matching a page category."""
    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM affiliate_offers WHERE category = ? AND active = 1 ORDER BY est_epc_usd DESC LIMIT 1",
                (category,),
            ).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT * FROM affiliate_offers WHERE active = 1 ORDER BY est_epc_usd DESC LIMIT 1"
                ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def update_offer(slug: str, updates: dict[str, Any]) -> dict[str, Any]:
    """Update an existing affiliate offer's URL, headline, EPC, or active state."""
    with _DB_LOCK:
        conn = _connect()
        try:
            existing = conn.execute("SELECT * FROM affiliate_offers WHERE slug = ?", (slug,)).fetchone()
            if existing is None:
                raise KeyError("Oferta de afiliado no encontrada.")

            target_url = str(updates.get("target_url", existing["target_url"])).strip()
            parsed = urlparse(target_url)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
                raise ValueError("La URL del afiliado debe comenzar por https:// o http://.")

            headline = str(updates.get("headline", existing["headline"])).strip()[:160]
            cta_text = str(updates.get("cta_text", existing["cta_text"])).strip()[:60]
            try:
                est_epc = float(updates.get("est_epc_usd", existing["est_epc_usd"]))
            except (TypeError, ValueError) as exc:
                raise ValueError("EPC inválido.") from exc
            if est_epc < 0 or est_epc > 50:
                raise ValueError("El EPC debe estar entre 0 y 50 USD.")

            active_raw = updates.get("active", existing["active"])
            active = 1 if str(active_raw).lower() in {"1", "true", "yes"} else 0

            conn.execute(
                """
                UPDATE affiliate_offers
                SET target_url = ?, headline = ?, cta_text = ?, est_epc_usd = ?, active = ?
                WHERE slug = ?
                """,
                (target_url, headline, cta_text, round(est_epc, 2), active, slug),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM affiliate_offers WHERE slug = ?", (slug,)).fetchone()
            return dict(updated)
        finally:
            conn.close()


def record_affiliate_click(offer_slug: str, source_path: str = "/") -> str | None:
    """Log an outbound affiliate click and return validated destination URL, or None if missing/inactive."""
    click_date, created_at = _utc_now()
    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT slug, partner_name, target_url, est_epc_usd, active FROM affiliate_offers WHERE slug = ?",
                (offer_slug,),
            ).fetchone()
            if row is None or not row["active"]:
                return None

            parsed = urlparse(row["target_url"])
            if parsed.scheme.lower() not in {"http", "https"}:
                return None

            safe_src = source_path if source_path.startswith("/") else "/"
            conn.execute(
                """
                INSERT INTO affiliate_clicks (offer_slug, source_path, partner_name, est_epc_usd, click_date, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (row["slug"], safe_src[:200], row["partner_name"], row["est_epc_usd"], click_date, created_at),
            )
            conn.commit()
            return str(row["target_url"])
        finally:
            conn.close()


def get_dynamic_factory_pages() -> list[dict[str, Any]]:
    """Return all published dynamic Fábrica SEO pages."""
    with _DB_LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT path, cluster, payload_json, created_at, indexnow_notified FROM seo_factory_pages ORDER BY created_at DESC"
            ).fetchall()
            pages: list[dict[str, Any]] = []
            for r in rows:
                try:
                    payload = json.loads(r["payload_json"])
                    payload["_cluster"] = r["cluster"]
                    payload["_created_at"] = r["created_at"]
                    payload["_indexnow_notified"] = bool(r["indexnow_notified"])
                    pages.append(payload)
                except json.JSONDecodeError:
                    continue
            return pages
        finally:
            conn.close()


def insert_factory_pages(
    pages: list[tuple[str, str, dict[str, Any]]],
    cluster_label: str,
    indexnow_status: str,
) -> int:
    """Persist a batch of Fábrica SEO pages and record the factory run."""
    _, created_at = _utc_now()
    notified = 1 if indexnow_status == "ok" else 0
    inserted = 0
    with _DB_LOCK:
        conn = _connect()
        try:
            for path, cluster, payload in pages:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO seo_factory_pages (path, cluster, payload_json, created_at, indexnow_notified)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (path, cluster, json.dumps(payload, ensure_ascii=False), created_at, notified),
                )
                if cur.rowcount > 0:
                    inserted += 1

            conn.execute(
                """
                INSERT INTO factory_runs (pages_created, cluster, indexnow_status, notes, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (inserted, cluster_label, indexnow_status, f"Lote de {inserted} páginas generadas", created_at),
            )
            conn.commit()
            return inserted
        finally:
            conn.close()


def delete_factory_page(path: str) -> bool:
    """Unpublish a dynamic Fábrica SEO page."""
    with _DB_LOCK:
        conn = _connect()
        try:
            cur = conn.execute("DELETE FROM seo_factory_pages WHERE path = ?", (path,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def sync_factory_pages_payloads(pages: list[tuple[str, dict[str, Any]]]) -> int:
    """Refresh stored JSON payloads for existing Fábrica SEO pages."""
    if not pages:
        return 0
    updated = 0
    with _DB_LOCK:
        conn = _connect()
        try:
            for path, payload in pages:
                cur = conn.execute(
                    "UPDATE seo_factory_pages SET payload_json = ? WHERE path = ?",
                    (json.dumps(payload, ensure_ascii=False), path),
                )
                if cur.rowcount > 0:
                    updated += 1
            conn.commit()
            return updated
        finally:
            conn.close()


def get_factory_runs(limit: int = 15) -> list[dict[str, Any]]:
    """Return recent Fábrica SEO run logs."""
    with _DB_LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM factory_runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_analytics_summary(days: int = 14) -> dict[str, Any]:
    """Return real traffic & tool usage breakdown for the Mi panel Visitas view."""
    today = datetime.now(timezone.utc).date()
    start_date = (today - timedelta(days=days - 1)).strftime("%Y-%m-%d")

    with _DB_LOCK:
        conn = _connect()
        try:
            total_views = conn.execute("SELECT COUNT(*) FROM page_views").fetchone()[0]
            google_views = conn.execute("SELECT COUNT(*) FROM page_views WHERE source = 'google'").fetchone()[0]
            today_str = today.strftime("%Y-%m-%d")
            today_views = conn.execute(
                "SELECT COUNT(*) FROM page_views WHERE view_date = ?", (today_str,)
            ).fetchone()[0]

            total_tool_events = conn.execute("SELECT COUNT(*) FROM tool_events").fetchone()[0]

            day_rows = conn.execute(
                """
                SELECT view_date,
                       COUNT(*) AS views,
                       SUM(CASE WHEN source = 'google' THEN 1 ELSE 0 END) AS google_views
                FROM page_views
                WHERE view_date >= ?
                GROUP BY view_date
                """,
                (start_date,),
            ).fetchall()
            by_day_map = {r["view_date"]: dict(r) for r in day_rows}

            daily_series: list[dict[str, Any]] = []
            for offset in range(days):
                d = (today - timedelta(days=days - 1 - offset)).strftime("%Y-%m-%d")
                entry = by_day_map.get(d, {"views": 0, "google_views": 0})
                daily_series.append(
                    {
                        "date": d,
                        "label": d[5:],
                        "views": int(entry["views"] or 0),
                        "google_views": int(entry["google_views"] or 0),
                    }
                )

            source_rows = conn.execute(
                "SELECT source, COUNT(*) AS cnt FROM page_views GROUP BY source ORDER BY cnt DESC"
            ).fetchall()
            country_rows = conn.execute(
                "SELECT country, COUNT(*) AS cnt FROM page_views GROUP BY country ORDER BY cnt DESC LIMIT 8"
            ).fetchall()
            top_page_rows = conn.execute(
                """
                SELECT path,
                       COUNT(*) AS views,
                       SUM(CASE WHEN source = 'google' THEN 1 ELSE 0 END) AS google_views
                FROM page_views
                GROUP BY path
                ORDER BY views DESC
                LIMIT 10
                """
            ).fetchall()
            tool_rows = conn.execute(
                "SELECT event_type, COUNT(*) AS cnt FROM tool_events GROUP BY event_type ORDER BY cnt DESC"
            ).fetchall()

            return {
                "total_views": int(total_views),
                "google_views": int(google_views),
                "today_views": int(today_views),
                "total_tool_events": int(total_tool_events),
                "daily_series": daily_series,
                "by_source": [dict(r) for r in source_rows],
                "by_country": [dict(r) for r in country_rows],
                "top_pages": [dict(r) for r in top_page_rows],
                "tool_breakdown": [dict(r) for r in tool_rows],
            }
        finally:
            conn.close()


def get_revenue_summary(days: int = 30) -> dict[str, Any]:
    """Return tracked affiliate clicks plus Adrián Sáenz model revenue projections."""
    settings = get_settings()
    rpm = float(settings.get("rpm_usd", "3.00"))
    epc = float(settings.get("affiliate_epc_usd", "0.10"))
    ctr_pct = float(settings.get("affiliate_ctr_pct", "1.0"))
    target_daily = float(settings.get("target_daily_usd", "179.0"))

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    with _DB_LOCK:
        conn = _connect()
        try:
            total_views = conn.execute("SELECT COUNT(*) FROM page_views").fetchone()[0]
            today_views = conn.execute(
                "SELECT COUNT(*) FROM page_views WHERE view_date = ?", (today_str,)
            ).fetchone()[0]
            total_clicks = conn.execute("SELECT COUNT(*) FROM affiliate_clicks").fetchone()[0]
            today_clicks = conn.execute(
                "SELECT COUNT(*) FROM affiliate_clicks WHERE click_date = ?", (today_str,)
            ).fetchone()[0]
            real_click_rev = conn.execute(
                "SELECT COALESCE(SUM(est_epc_usd), 0.0) FROM affiliate_clicks"
            ).fetchone()[0]
            partner_rows = conn.execute(
                """
                SELECT partner_name, offer_slug, COUNT(*) AS clicks, SUM(est_epc_usd) AS est_usd
                FROM affiliate_clicks
                GROUP BY offer_slug, partner_name
                ORDER BY clicks DESC
                """
            ).fetchall()
            top_source_rows = conn.execute(
                """
                SELECT source_path, COUNT(*) AS clicks
                FROM affiliate_clicks
                GROUP BY source_path
                ORDER BY clicks DESC
                LIMIT 8
                """
            ).fetchall()
        finally:
            conn.close()

    # Exact formula from Adrián Sáenz video:
    # Ads = visits * (rpm / 1000)
    # Affiliates = visits * (ctr_pct / 100) * epc
    ads_per_visit = rpm / 1000.0
    aff_per_visit = (ctr_pct / 100.0) * epc
    rev_per_visit = ads_per_visit + aff_per_visit

    current_ads_daily = round(today_views * ads_per_visit, 2)
    current_aff_daily = round(today_views * aff_per_visit, 2)
    current_total_daily = round(current_ads_daily + current_aff_daily, 2)

    visits_needed_for_target = int(round(target_daily / rev_per_visit)) if rev_per_visit > 0 else 0
    target_ads_daily = round(visits_needed_for_target * ads_per_visit, 2)
    target_aff_daily = round(visits_needed_for_target * aff_per_visit, 2)

    return {
        "rpm_usd": rpm,
        "affiliate_epc_usd": epc,
        "affiliate_ctr_pct": ctr_pct,
        "target_daily_usd": target_daily,
        "today_views": int(today_views),
        "total_views": int(total_views),
        "total_clicks": int(total_clicks),
        "today_clicks": int(today_clicks),
        "tracked_clicks_est_usd": round(float(real_click_rev or 0.0), 2),
        "current": {
            "daily_usd": current_total_daily,
            "monthly_usd": round(current_total_daily * 30, 2),
            "annual_usd": round(current_total_daily * 365, 2),
            "ads_daily_usd": current_ads_daily,
            "affiliates_daily_usd": current_aff_daily,
        },
        "target_simulation": {
            "visits_per_day_needed": visits_needed_for_target,
            "daily_usd": round(target_ads_daily + target_aff_daily, 2),
            "monthly_usd": round((target_ads_daily + target_aff_daily) * 30, 2),
            "annual_usd": round((target_ads_daily + target_aff_daily) * 365, 2),
            "ads_daily_usd": target_ads_daily,
            "affiliates_daily_usd": target_aff_daily,
        },
        "clicks_by_partner": [dict(r) for r in partner_rows],
        "clicks_by_page": [dict(r) for r in top_source_rows],
    }
