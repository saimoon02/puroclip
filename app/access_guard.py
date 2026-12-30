"""SEO-safe geo-blocking (e.g. US) and VPN/Proxy/Tor guard for PuroClip tool endpoints."""

from __future__ import annotations

import ipaddress
import re
from typing import Any

import httpx
from fastapi import HTTPException, Request

from app.analytics_db import (
    get_cached_ip_reputation,
    get_settings,
    set_cached_ip_reputation,
)

_COUNTRY_CODE_RE = re.compile(r"^[A-Z]{2}$")
_VPN_PROXY_TYPES = {
    "vpn",
    "tor",
    "open proxy",
    "socks",
    "socks4",
    "socks5",
    "compromised server",
    "hosting",
}


def _extract_client_ip(request: Request) -> str:
    cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf_ip:
        return cf_ip[:64]
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if xff:
        return xff[:64]
    return request.client.host if request.client else ""


def _is_private_or_local_ip(ip: str) -> bool:
    if not ip:
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def _extract_country_header(request: Request) -> str:
    raw = (
        request.headers.get("cf-ipcountry")
        or request.headers.get("x-vercel-ip-country")
        or ""
    ).strip().upper()
    if raw == "T1":
        return "T1"
    if _COUNTRY_CODE_RE.match(raw) and raw != "XX":
        return raw
    return ""


def _parse_blocked_countries(raw: str) -> set[str]:
    return {
        code.strip().upper()
        for code in (raw or "").split(",")
        if _COUNTRY_CODE_RE.match(code.strip().upper())
    }


async def _query_proxycheck(ip: str, api_key: str) -> dict[str, Any] | None:
    """Query proxycheck.io for country + VPN/Proxy/Datacenter status (fail-open on error)."""
    params = {"vpn": "1", "asn": "1"}
    if api_key:
        params["key"] = api_key
    url = f"https://proxycheck.io/v2/{ip}"
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(url, params=params)
        if resp.status_code != 200:
            return None
        data = resp.json()
        if data.get("status") not in {"ok", "warning"}:
            return None
        info = data.get(ip)
        if not isinstance(info, dict):
            return None
        country = str(info.get("isocode") or "").strip().upper()
        if not _COUNTRY_CODE_RE.match(country):
            country = ""
        proxy_flag = str(info.get("proxy") or "").strip().lower() == "yes"
        ip_type = str(info.get("type") or "").strip().lower()
        is_vpn = proxy_flag or (ip_type in _VPN_PROXY_TYPES)
        provider = str(info.get("provider") or info.get("organisation") or "").strip()
        return {
            "country": country,
            "is_vpn": is_vpn,
            "provider": provider,
        }
    except Exception:
        return None


async def enforce_tool_access_policy(request: Request) -> None:
    """Enforce geo-blocking and VPN/Proxy blocking on tool API endpoints only (never HTML SEO pages)."""
    settings = get_settings()
    block_geo = settings.get("block_us_enabled", "true") == "true"
    blocked_countries = _parse_blocked_countries(settings.get("blocked_countries", "US"))
    block_vpn = settings.get("block_vpn_enabled", "true") == "true"

    if not block_geo and not block_vpn:
        return

    header_country = _extract_country_header(request)
    if block_vpn and header_country == "T1":
        raise HTTPException(
            status_code=403,
            detail="El acceso mediante VPN, proxy o red Tor no está permitido en esta herramienta. Desactívala e intenta de nuevo.",
        )
    if block_geo and header_country and header_country in blocked_countries:
        raise HTTPException(
            status_code=451,
            detail="Este servicio no está disponible en tu región.",
        )

    client_ip = _extract_client_ip(request)
    if _is_private_or_local_ip(client_ip):
        return

    rep = get_cached_ip_reputation(client_ip)
    if rep is None:
        rep = await _query_proxycheck(client_ip, settings.get("proxycheck_api_key", ""))
        if rep is None:
            return
        set_cached_ip_reputation(
            client_ip,
            rep["country"],
            rep["is_vpn"],
            rep.get("provider", ""),
        )

    if block_vpn and rep.get("is_vpn"):
        raise HTTPException(
            status_code=403,
            detail="El acceso mediante VPN, proxy o red de centro de datos no está permitido. Desactiva tu VPN e intenta de nuevo.",
        )
    if block_geo and rep.get("country") and rep["country"] in blocked_countries:
        raise HTTPException(
            status_code=451,
            detail="Este servicio no está disponible en tu región.",
        )
