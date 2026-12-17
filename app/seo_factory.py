"""Automated Programmatic SEO Factory ('Fábrica SEO') for PuroClip."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx

from app.analytics_db import (
    get_analytics_summary,
    get_dynamic_factory_pages,
    get_factory_runs,
    get_settings,
    insert_factory_pages,
    sync_factory_pages_payloads,
)

# 36 unique Spanish long-tail utility blueprints across 5 clusters (zero overlap with core 18 pages)
FACTORY_BLUEPRINTS: list[dict[str, Any]] = [
    # --- CLUSTER 1: formatos (10) ---
    {
        "path": "/descargar-youtube-mp3-320kbps",
        "cluster": "formatos",
        "platform": "YouTube",
        "tool": None,
        "target": "mp3",
        "affiliate_category": "audio_music",
        "breadcrumb": "YouTube a MP3 320kbps",
        "short_label": "YouTube MP3 320k",
        "badge_text": "MP3",
        "badge_class": "bg-red",
        "title": "Descargar YouTube a MP3 320 kbps Gratis Online",
        "description": "Convierte videos públicos de YouTube a audio MP3 de 320 kbps, 192 kbps o M4A original al instante, sin anuncios ni registros.",
        "h1": "Descargar Audio de YouTube en MP3 320 kbps",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "extraer pistas de YouTube en MP3 de alta fidelidad (320 kbps)",
    },
    {
        "path": "/descargar-youtube-4k",
        "cluster": "formatos",
        "platform": "YouTube",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "YouTube 4K Ultra HD",
        "short_label": "YouTube 4K",
        "badge_text": "4K",
        "badge_class": "bg-red",
        "title": "Descargar Videos de YouTube en 4K Ultra HD Gratis",
        "description": "Guarda videos de YouTube en resolución 2160p (4K) y 1440p (2K) combinando video y audio sincronizado en formato MP4.",
        "h1": "Descargar Videos de YouTube en 4K Ultra HD",
        "placeholder": "https://www.youtube.com/watch?v=... (4K / 2K)",
        "focus_phrase": "descargar videos de YouTube en 4K (2160p) y 2K (1440p) con sonido unido",
    },
    {
        "path": "/descargar-youtube-shorts",
        "cluster": "formatos",
        "platform": "YouTube",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "YouTube Shorts",
        "short_label": "YouTube Shorts",
        "badge_text": "SH",
        "badge_class": "bg-red",
        "title": "Descargar YouTube Shorts Gratis en MP4 HD y MP3",
        "description": "Baja YouTube Shorts verticales en MP4 1080p HD o extrae su audio en MP3 rápido, directo y sin publicidad invasiva.",
        "h1": "Descargar YouTube Shorts en MP4 HD Gratis",
        "placeholder": "https://www.youtube.com/shorts/...",
        "focus_phrase": "guardar YouTube Shorts verticales en máxima resolución sin recorte",
    },
    {
        "path": "/descargar-tiktok-mp3",
        "cluster": "formatos",
        "platform": "TikTok",
        "tool": None,
        "target": "mp3",
        "affiliate_category": "audio_music",
        "breadcrumb": "TikTok a MP3",
        "short_label": "TikTok MP3",
        "badge_text": "MP3",
        "badge_class": "bg-dark",
        "title": "Descargar Audio y Música de TikTok en MP3 Gratis",
        "description": "Extrae el sonido viral, canción o voz de cualquier TikTok público en formato MP3 320 kbps o M4A en segundos.",
        "h1": "Descargar Audio y Sonidos de TikTok en MP3",
        "placeholder": "https://www.tiktok.com/@usuario/video/...",
        "focus_phrase": "extraer el audio y canciones virales de TikTok en MP3 320 kbps",
    },
    {
        "path": "/descargar-tiktok-hd",
        "cluster": "formatos",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "TikTok HD",
        "short_label": "TikTok HD",
        "badge_text": "HD",
        "badge_class": "bg-dark",
        "title": "Descargar Videos de TikTok en Calidad HD 1080p",
        "description": "Descarga TikToks en 1080p Full HD sin marca de agua flotante y listos para editar o compartir en tu móvil o PC.",
        "h1": "Descargar Videos de TikTok en 1080p Full HD",
        "placeholder": "https://vm.tiktok.com/...",
        "focus_phrase": "conservar la nitidez 1080p vertical de los clips públicos de TikTok",
    },
    {
        "path": "/descargar-reels-instagram-mp3",
        "cluster": "formatos",
        "platform": "Instagram",
        "tool": None,
        "target": "mp3",
        "affiliate_category": "audio_music",
        "breadcrumb": "Instagram Reels MP3",
        "short_label": "Reels a MP3",
        "badge_text": "MP3",
        "badge_class": "bg-orange",
        "title": "Descargar Audio de Instagram Reels en MP3 Gratis",
        "description": "Convierte cualquier Reel público de Instagram a audio MP3 limpio en alta calidad o M4A sin instalar aplicaciones.",
        "h1": "Extraer Audio de Instagram Reels en MP3",
        "placeholder": "https://www.instagram.com/reel/...",
        "focus_phrase": "guardar el audio y música de Instagram Reels en formato MP3",
    },
    {
        "path": "/descargar-facebook-reels",
        "cluster": "formatos",
        "platform": "Facebook",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "Facebook Reels",
        "short_label": "Facebook Reels",
        "badge_text": "FB",
        "badge_class": "bg-blue",
        "title": "Descargar Reels de Facebook Gratis en MP4 HD",
        "description": "Guarda Reels públicos de Facebook en formato MP4 HD con audio sincronizado, compatible con Android, iPhone y PC.",
        "h1": "Descargar Reels de Facebook en MP4 HD",
        "placeholder": "https://www.facebook.com/reel/...",
        "focus_phrase": "bajar Reels públicos de Facebook en formato MP4 vertical con sonido",
    },
    {
        "path": "/descargar-twitter-gif",
        "cluster": "formatos",
        "platform": "X (Twitter)",
        "tool": "convert",
        "target": "gif",
        "affiliate_category": "video_creator",
        "breadcrumb": "Twitter / X GIF",
        "short_label": "X / Twitter GIF",
        "badge_text": "GIF",
        "badge_class": "bg-dark",
        "title": "Descargar GIFs de X (Twitter) Gratis y Convertir a GIF",
        "description": "Baja los GIFs animados de X/Twitter en MP4 o transfórmalos al instante en archivo .GIF real con nuestro convertidor integrado.",
        "h1": "Descargar GIFs de X (Twitter) en MP4 o GIF",
        "placeholder": "https://x.com/usuario/status/...",
        "focus_phrase": "descargar animaciones de X y convertirlas a archivo GIF optimizado",
    },
    {
        "path": "/descargar-reddit-mp4-hd",
        "cluster": "formatos",
        "platform": "Reddit",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "Reddit MP4 HD",
        "short_label": "Reddit MP4 HD",
        "badge_text": "HD",
        "badge_class": "bg-orange",
        "title": "Descargar Videos de Reddit en MP4 HD 1080p Con Audio",
        "description": "Obtén videos de Reddit (v.redd.it) en máxima resolución 720p/1080p con la pista de audio perfectamente fusionada.",
        "h1": "Descargar Videos de Reddit 1080p Con Audio",
        "placeholder": "https://www.reddit.com/r/.../comments/...",
        "focus_phrase": "combinar las pistas HD de video y sonido de Reddit en un solo MP4",
    },
    {
        "path": "/descargar-twitch-mp3",
        "cluster": "formatos",
        "platform": "Twitch",
        "tool": None,
        "target": "mp3",
        "affiliate_category": "audio_music",
        "breadcrumb": "Twitch a MP3",
        "short_label": "Twitch MP3",
        "badge_text": "MP3",
        "badge_class": "bg-purple",
        "title": "Extraer Audio MP3 de Clips y Streams de Twitch Gratis",
        "description": "Descarga únicamente la pista de audio en MP3 de clips y retransmisiones públicas de Twitch para podcasts o edición.",
        "h1": "Descargar Audio MP3 de Clips y VODs de Twitch",
        "placeholder": "https://www.twitch.tv/videos/...",
        "focus_phrase": "convertir charlas y clips públicos de Twitch directamente a MP3",
    },
    # --- CLUSTER 2: dispositivos (6) ---
    {
        "path": "/descargar-videos-youtube-celular",
        "cluster": "dispositivos",
        "platform": "YouTube",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "YouTube en Celular",
        "short_label": "YouTube Celular",
        "badge_text": "MOV",
        "badge_class": "bg-red",
        "title": "Cómo Descargar Videos de YouTube en Celular Gratis",
        "description": "Guarda videos públicos de YouTube directamente en tu celular Android o iPhone en MP4 HD sin instalar aplicaciones pesadas.",
        "h1": "Descargar Videos de YouTube en tu Celular",
        "placeholder": "https://youtu.be/...",
        "focus_phrase": "bajar videos de YouTube en el navegador del teléfono sin apps extra",
    },
    {
        "path": "/descargar-videos-tiktok-iphone",
        "cluster": "dispositivos",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "TikTok en iPhone",
        "short_label": "TikTok iPhone",
        "badge_text": "iOS",
        "badge_class": "bg-dark",
        "title": "Descargar Videos de TikTok en iPhone Sin Marca (MP4)",
        "description": "Baja TikToks en Safari desde tu iPhone o iPad en formato MP4 limpio compatible con Fotos y Archivos de iOS.",
        "h1": "Descargar Videos de TikTok en iPhone Sin Marca",
        "placeholder": "https://www.tiktok.com/@usuario/video/...",
        "focus_phrase": "guardar TikToks en MP4 estándar H.264 compatible con iPhone y Safari",
    },
    {
        "path": "/descargar-videos-tiktok-android",
        "cluster": "dispositivos",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "TikTok en Android",
        "short_label": "TikTok Android",
        "badge_text": "AND",
        "badge_class": "bg-dark",
        "title": "Descargar Videos de TikTok en Android Gratis Sin App",
        "description": "Guarda videos de TikTok sin marca de agua directamente en tu galería Android usando Chrome o cualquier navegador.",
        "h1": "Descargar Videos de TikTok en Android Sin Marca",
        "placeholder": "https://vm.tiktok.com/...",
        "focus_phrase": "bajar TikToks directo a la carpeta Descargas de Android sin APK",
    },
    {
        "path": "/descargar-videos-tiktok-pc",
        "cluster": "dispositivos",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "TikTok en PC",
        "short_label": "TikTok PC",
        "badge_text": "PC",
        "badge_class": "bg-dark",
        "title": "Descargar Videos de TikTok en PC Windows y Mac Gratis",
        "description": "Descarga clips de TikTok sin marca de agua directo a tu computadora en MP4 Full HD listo para editar.",
        "h1": "Descargar Videos de TikTok en PC Sin Marca",
        "placeholder": "https://www.tiktok.com/@usuario/video/...",
        "focus_phrase": "guardar TikToks en máxima calidad directamente en Windows o Mac",
    },
    {
        "path": "/descargar-reels-instagram-iphone",
        "cluster": "dispositivos",
        "platform": "Instagram",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "Reels en iPhone",
        "short_label": "Reels iPhone",
        "badge_text": "iOS",
        "badge_class": "bg-orange",
        "title": "Descargar Reels de Instagram en iPhone y iPad Gratis",
        "description": "Guarda Reels públicos de Instagram desde Safari en tu iPhone en formato MP4 HD con audio original.",
        "h1": "Descargar Reels de Instagram en iPhone",
        "placeholder": "https://www.instagram.com/reel/...",
        "focus_phrase": "descargar Reels públicos en formato MP4 universal para iPhone",
    },
    {
        "path": "/descargar-videos-facebook-celular",
        "cluster": "dispositivos",
        "platform": "Facebook",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "Facebook en Celular",
        "short_label": "Facebook Celular",
        "badge_text": "MOV",
        "badge_class": "bg-blue",
        "title": "Descargar Videos de Facebook en Celular Gratis HD",
        "description": "Guarda videos públicos y Reels de Facebook directo en tu teléfono Android o iPhone sin anuncios molestos.",
        "h1": "Descargar Videos de Facebook en Celular",
        "placeholder": "https://fb.watch/...",
        "focus_phrase": "guardar videos de Facebook Watch y fb.watch desde el móvil",
    },
    # --- CLUSTER 3: convertidores (8) ---
    {
        "path": "/convertir-mov-a-mp4",
        "cluster": "convertidores",
        "platform": None,
        "tool": "convert",
        "target": "mp4",
        "affiliate_category": "video_creator",
        "breadcrumb": "MOV a MP4",
        "short_label": "MOV a MP4",
        "badge_text": "MOV",
        "badge_class": "bg-dark",
        "title": "Convertir MOV a MP4 Gratis Online en Alta Calidad",
        "description": "Transforma grabaciones .MOV de iPhone, iPad o QuickTime en archivos .MP4 universales compatibles con Windows, Android y web.",
        "h1": "Convertir Videos MOV a MP4 Universal",
        "placeholder": "Pega un enlace o abre el convertidor MOV a MP4",
        "focus_phrase": "convertir archivos .MOV pesados de Apple a MP4 ligero y universal",
    },
    {
        "path": "/convertir-mkv-a-mp4",
        "cluster": "convertidores",
        "platform": None,
        "tool": "convert",
        "target": "mp4",
        "affiliate_category": "video_creator",
        "breadcrumb": "MKV a MP4",
        "short_label": "MKV a MP4",
        "badge_text": "MKV",
        "badge_class": "bg-dark",
        "title": "Convertir MKV a MP4 Rápido y Sin Pérdida de Audio",
        "description": "Pasa archivos Matroska (.MKV) a formato .MP4 estándar con audio sincronizado compatible con televisores, móviles y editores.",
        "h1": "Convertir Archivos MKV a MP4 HD",
        "placeholder": "Pega un enlace o abre el convertidor MKV a MP4",
        "focus_phrase": "transformar contenedores MKV en MP4 universal con máxima compatibilidad",
    },
    {
        "path": "/convertir-webm-a-mp4",
        "cluster": "convertidores",
        "platform": None,
        "tool": "convert",
        "target": "mp4",
        "affiliate_category": "video_creator",
        "breadcrumb": "WEBM a MP4",
        "short_label": "WEBM a MP4",
        "badge_text": "WBM",
        "badge_class": "bg-dark",
        "title": "Convertir WEBM a MP4 Gratis en Alta Calidad",
        "description": "Convierte videos web .WEBM a formato .MP4 universal compatible con Premiere, CapCut, WhatsApp y iOS.",
        "h1": "Convertir Videos WEBM a MP4 HD",
        "placeholder": "Pega un enlace o abre el convertidor WEBM a MP4",
        "focus_phrase": "convertir archivos WEBM incompatibles en MP4 listo para editar",
    },
    {
        "path": "/convertir-avi-a-mp4",
        "cluster": "convertidores",
        "platform": None,
        "tool": "convert",
        "target": "mp4",
        "affiliate_category": "video_creator",
        "breadcrumb": "AVI a MP4",
        "short_label": "AVI a MP4",
        "badge_text": "AVI",
        "badge_class": "bg-dark",
        "title": "Convertir AVI a MP4 Gratis — Comprimir y Modernizar",
        "description": "Convierte archivos antiguos .AVI en .MP4 moderno reduciendo el tamaño del archivo sin perder nitidez.",
        "h1": "Convertir Videos AVI a MP4 Ligero",
        "placeholder": "Pega un enlace o abre el convertidor AVI a MP4",
        "focus_phrase": "modernizar y comprimir videos antiguos .AVI a formato .MP4",
    },
    {
        "path": "/convertir-video-a-wav",
        "cluster": "convertidores",
        "platform": None,
        "tool": "convert",
        "target": "wav",
        "affiliate_category": "audio_music",
        "breadcrumb": "Video a WAV",
        "short_label": "Video a WAV",
        "badge_text": "WAV",
        "badge_class": "bg-dark",
        "title": "Extraer Audio de Video a WAV Sin Compresión Gratis",
        "description": "Convierte cualquier MP4, MOV o enlace web a audio .WAV sin compresión ideal para masterización y edición pro.",
        "h1": "Convertir Video a Audio WAV Sin Pérdida",
        "placeholder": "Pega un enlace o abre el convertidor a WAV",
        "focus_phrase": "extraer pistas de audio en formato .WAV sin compresión",
    },
    {
        "path": "/convertir-mp4-a-m4a",
        "cluster": "convertidores",
        "platform": None,
        "tool": "convert",
        "target": "m4a",
        "affiliate_category": "audio_music",
        "breadcrumb": "MP4 a M4A",
        "short_label": "MP4 a M4A",
        "badge_text": "M4A",
        "badge_class": "bg-dark",
        "title": "Convertir MP4 a M4A (Audio AAC) Gratis",
        "description": "Extrae el audio de cualquier video MP4 directamente en formato M4A optimizado para dispositivos Apple y podcasts.",
        "h1": "Convertir Video MP4 a Audio M4A",
        "placeholder": "Pega un enlace o abre el convertidor MP4 a M4A",
        "focus_phrase": "extraer audio en formato .M4A ligero y nítido",
    },
    {
        "path": "/convertir-mp4-a-webm",
        "cluster": "convertidores",
        "platform": None,
        "tool": "convert",
        "target": "webm",
        "affiliate_category": "general",
        "breadcrumb": "MP4 a WEBM",
        "short_label": "MP4 a WEBM",
        "badge_text": "WBM",
        "badge_class": "bg-dark",
        "title": "Convertir MP4 a WEBM Optimizado para Web",
        "description": "Comprime videos MP4 a formato WEBM para incrustar en páginas web rápidas con menor peso.",
        "h1": "Convertir MP4 a WEBM Ligero para Web",
        "placeholder": "Pega un enlace o abre el convertidor MP4 a WEBM",
        "focus_phrase": "optimizar videos MP4 en WEBM ligeros para páginas web",
    },
    {
        "path": "/extraer-audio-de-video",
        "cluster": "convertidores",
        "platform": None,
        "tool": "convert",
        "target": "mp3",
        "affiliate_category": "audio_music",
        "breadcrumb": "Extraer Audio",
        "short_label": "Extraer Audio",
        "badge_text": "AUD",
        "badge_class": "bg-dark",
        "title": "Extraer Audio de Cualquier Video Gratis Online",
        "description": "Separa la pista de sonido de videos MP4, MOV, MKV o enlaces de redes sociales y guárdala en MP3, M4A o WAV.",
        "h1": "Extraer Audio de Cualquier Video en MP3 o WAV",
        "placeholder": "Pega un enlace o sube tu video al extractor de audio",
        "focus_phrase": "separar el sonido de cualquier archivo o enlace de video fácilmente",
    },
    # --- CLUSTER 4: subtitulos (4) ---
    {
        "path": "/transcribir-video-youtube-texto",
        "cluster": "subtitulos",
        "platform": "YouTube",
        "tool": "subtitles",
        "target": "txt",
        "affiliate_category": "subtitles_ai",
        "breadcrumb": "Transcribir YouTube",
        "short_label": "Transcribir TXT",
        "badge_text": "TXT",
        "badge_class": "bg-red",
        "title": "Transcribir Video de YouTube a Texto Limpio (.TXT) Gratis",
        "description": "Obtén al instante la transcripción completa de cualquier video de YouTube en texto plano sin marcas de tiempo ni duplicados.",
        "h1": "Transcribir Videos de YouTube a Texto (.TXT)",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "convertir los subtítulos de YouTube en texto corrido listo para copiar",
    },
    {
        "path": "/descargar-subtitulos-youtube-srt",
        "cluster": "subtitulos",
        "platform": "YouTube",
        "tool": "subtitles",
        "target": "srt",
        "affiliate_category": "subtitles_ai",
        "breadcrumb": "Subtítulos SRT",
        "short_label": "Subtítulos SRT",
        "badge_text": "SRT",
        "badge_class": "bg-red",
        "title": "Descargar Subtítulos de YouTube en Formato SRT Gratis",
        "description": "Baja pistas de subtítulos manuales o automáticas de YouTube en archivo .SRT sincronizado para Premiere, CapCut y VLC.",
        "h1": "Descargar Subtítulos de YouTube en .SRT",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "generar archivos .SRT cronometrados para editores de video",
    },
    {
        "path": "/descargar-subtitulos-youtube-vtt",
        "cluster": "subtitulos",
        "platform": "YouTube",
        "tool": "subtitles",
        "target": "vtt",
        "affiliate_category": "subtitles_ai",
        "breadcrumb": "Subtítulos VTT",
        "short_label": "Subtítulos VTT",
        "badge_text": "VTT",
        "badge_class": "bg-red",
        "title": "Descargar Subtítulos WebVTT (.VTT) de YouTube Gratis",
        "description": "Extrae subtítulos nativos de YouTube en formato WebVTT (.VTT) listos para reproductores HTML5 y plataformas e-learning.",
        "h1": "Descargar Subtítulos de YouTube en .VTT",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "exportar subtítulos originales en formato WebVTT para web",
    },
    {
        "path": "/descargar-subtitulos-youtube-espanol",
        "cluster": "subtitulos",
        "platform": "YouTube",
        "tool": "subtitles",
        "target": "txt",
        "affiliate_category": "subtitles_ai",
        "breadcrumb": "Subtítulos Español",
        "short_label": "Subtítulos ES",
        "badge_text": "ES",
        "badge_class": "bg-red",
        "title": "Descargar Subtítulos en Español de Videos de YouTube",
        "description": "Detecta y descarga subtítulos en español (es / es-419 / es-ES) en formato SRT o texto limpio TXT con un clic.",
        "h1": "Descargar Subtítulos en Español de YouTube",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "priorizar automáticamente pistas en español de YouTube",
    },
    # --- CLUSTER 5: paises (8) ---
    {
        "path": "/descargar-videos-youtube-espana",
        "cluster": "paises",
        "platform": "YouTube",
        "tool": None,
        "target": None,
        "affiliate_category": "privacy_vpn",
        "breadcrumb": "YouTube España",
        "short_label": "YouTube España",
        "badge_text": "ES",
        "badge_class": "bg-red",
        "title": "Descargar Videos de YouTube en España Gratis MP4 HD",
        "description": "Herramienta rápida para usuarios de España: baja videos públicos de YouTube en MP4 1080p/4K o MP3 sin anuncios.",
        "h1": "Descargar Videos de YouTube en España (MP4 y MP3)",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "descargar contenido público de YouTube en MP4 HD y MP3 desde España",
    },
    {
        "path": "/descargar-videos-youtube-mexico",
        "cluster": "paises",
        "platform": "YouTube",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "YouTube México",
        "short_label": "YouTube México",
        "badge_text": "MX",
        "badge_class": "bg-red",
        "title": "Descargar Videos de YouTube en México Gratis MP4 y MP3",
        "description": "Baja videos, música y Shorts públicos de YouTube desde México en MP4 HD o MP3 320 kbps gratis y sin registros.",
        "h1": "Descargar Videos de YouTube en México Gratis",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "guardar videos y música pública de YouTube en México sin anuncios",
    },
    {
        "path": "/descargar-videos-youtube-colombia",
        "cluster": "paises",
        "platform": "YouTube",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "YouTube Colombia",
        "short_label": "YouTube Colombia",
        "badge_text": "CO",
        "badge_class": "bg-red",
        "title": "Descargar Videos de YouTube en Colombia Gratis HD",
        "description": "Descarga videos de YouTube en Colombia en formato MP4 Full HD, 4K o audio MP3 rápido y compatible con cualquier celular.",
        "h1": "Descargar Videos de YouTube en Colombia",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "bajar videos educativos, música y Shorts de YouTube en Colombia",
    },
    {
        "path": "/descargar-videos-youtube-argentina",
        "cluster": "paises",
        "platform": "YouTube",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "YouTube Argentina",
        "short_label": "YouTube Argentina",
        "badge_text": "AR",
        "badge_class": "bg-red",
        "title": "Descargar Videos de YouTube en Argentina Gratis MP4",
        "description": "Guarda videos públicos de YouTube en Argentina en MP4 HD o extrae audio MP3 320 kbps directo desde el navegador.",
        "h1": "Descargar Videos de YouTube en Argentina",
        "placeholder": "https://www.youtube.com/watch?v=...",
        "focus_phrase": "guardar videos de YouTube en alta calidad desde Argentina",
    },
    {
        "path": "/descargar-videos-tiktok-mexico",
        "cluster": "paises",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "TikTok México",
        "short_label": "TikTok México",
        "badge_text": "MX",
        "badge_class": "bg-dark",
        "title": "Descargar Videos de TikTok en México Sin Marca de Agua",
        "description": "Baja TikToks virales en México sin marca de agua en MP4 HD o audio MP3 rápido, gratis y sin pop-ups.",
        "h1": "Descargar Videos de TikTok en México Sin Marca",
        "placeholder": "https://www.tiktok.com/@usuario/video/...",
        "focus_phrase": "bajar clips de TikTok sin marca de agua en México de forma limpia",
    },
    {
        "path": "/descargar-videos-tiktok-espana",
        "cluster": "paises",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "affiliate_category": "privacy_vpn",
        "breadcrumb": "TikTok España",
        "short_label": "TikTok España",
        "badge_text": "ES",
        "badge_class": "bg-dark",
        "title": "Descargar Videos de TikTok en España Sin Marca HD",
        "description": "Guarda videos públicos de TikTok en España en MP4 1080p sin marca de agua ni publicidad invasiva.",
        "h1": "Descargar Videos de TikTok en España HD",
        "placeholder": "https://www.tiktok.com/@usuario/video/...",
        "focus_phrase": "guardar videos públicos de TikTok sin logotipo desde España",
    },
    {
        "path": "/descargar-videos-tiktok-colombia",
        "cluster": "paises",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "TikTok Colombia",
        "short_label": "TikTok Colombia",
        "badge_text": "CO",
        "badge_class": "bg-dark",
        "title": "Descargar Videos de TikTok en Colombia Gratis HD",
        "description": "Descarga clips y sonidos de TikTok en Colombia en MP4 HD sin marca de agua directo a tu celular o PC.",
        "h1": "Descargar Videos de TikTok en Colombia",
        "placeholder": "https://www.tiktok.com/@usuario/video/...",
        "focus_phrase": "descargar videos de TikTok sin marca de agua en Colombia",
    },
    {
        "path": "/descargar-videos-tiktok-argentina",
        "cluster": "paises",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "affiliate_category": "video_creator",
        "breadcrumb": "TikTok Argentina",
        "short_label": "TikTok Argentina",
        "badge_text": "AR",
        "badge_class": "bg-dark",
        "title": "Descargar Videos de TikTok en Argentina Sin Marca",
        "description": "Guarda videos públicos de TikTok en Argentina sin marca de agua en MP4 HD o MP3 al instante.",
        "h1": "Descargar Videos de TikTok en Argentina",
        "placeholder": "https://www.tiktok.com/@usuario/video/...",
        "focus_phrase": "guardar clips de TikTok limpios en Argentina sin apps extra",
    },
]

WAVE1_DEFAULT_PATHS = [
    "/descargar-youtube-mp3-320kbps",
    "/descargar-youtube-4k",
    "/descargar-youtube-shorts",
    "/descargar-tiktok-mp3",
    "/descargar-tiktok-hd",
    "/descargar-reels-instagram-mp3",
    "/descargar-facebook-reels",
    "/descargar-twitter-gif",
    "/convertir-mov-a-mp4",
    "/convertir-mkv-a-mp4",
    "/transcribir-video-youtube-texto",
    "/descargar-subtitulos-youtube-srt",
]


def _materialize_blueprint(bp: dict[str, Any]) -> dict[str, Any]:
    """Expand a compact blueprint into a full SSR SEO page payload."""
    plat_name = bp.get("platform") or "tus archivos"
    focus = bp["focus_phrase"]
    tool = bp.get("tool")
    target = bp.get("target")

    payload: dict[str, Any] = {
        "path": bp["path"],
        "priority": "0.8",
        "changefreq": "weekly",
        "breadcrumb": bp["breadcrumb"],
        "platform": bp.get("platform"),
        "tool": tool,
        "target": target,
        "affiliate_category": bp.get("affiliate_category", "general"),
        "badge_text": bp["badge_text"],
        "badge_class": bp["badge_class"],
        "short_label": bp["short_label"],
        "title": bp["title"],
        "description": bp["description"],
        "h1": bp["h1"],
        "placeholder": bp["placeholder"],
        "editorial_heading": f"{bp['breadcrumb']}: Guía Rápida y Segura en {{SITE_NAME}}",
        "editorial_paragraphs": [
            f"Esta herramienta especializada de {{SITE_NAME}} está diseñada específicamente para {focus}, evitando anuncios engañosos, redirecciones y software dudoso.",
            "Todo el procesamiento de enlaces públicos, fusión de audio/video en alta definición y conversión de formatos se realiza de forma limpia y optimizada para escritorio y móvil.",
        ],
        "steps": [
            ("Prepara el enlace o archivo", f"Copia la dirección pública de {plat_name} o ten listo tu archivo multimedia."),
            ("Pega la URL en el buscador superior", "Inserta el enlace en {SITE_NAME} y haz clic en Descargar (o abre el convertidor abajo)."),
            ("Elige la calidad o formato exacto", f"Selecciona la opción ideal ({target.upper() if target else 'MP4 HD / 4K / MP3'}) según tus necesidades."),
            ("Descarga o reproduce al instante", "Guarda el archivo final directamente en tu dispositivo."),
        ],
        "faqs": [
            (f"¿Es gratuito usar {bp['breadcrumb']} en {{SITE_NAME}}?", "Sí. El acceso a todas las herramientas de análisis, descarga pública y conversión de formatos es 100% gratuito y sin límites artificiales."),
            ("¿Funciona desde el teléfono móvil y desde computadora?", "Sí, la interfaz se adapta a Safari en iPhone, Chrome en Android y navegadores de escritorio en Windows o Mac."),
            ("¿Se descargan videos privados o con DRM?", "No. Únicamente procesamos contenido público accesible sin sesión y sin protección DRM."),
        ],
        "related_paths": [
            "/",
            "/descargar-videos-youtube",
            "/descargar-videos-tiktok",
            "/convertir-mp4-a-mp3",
        ],
    }
    if tool == "convert":
        fmt_up = (target or "mp4").upper()
        payload["tool_cta_title"] = f"¿Ya tienes el archivo en tu dispositivo listo para pasar a {fmt_up}?"
        payload["tool_cta_btn"] = f"Abrir Convertidor a {fmt_up}"
    elif tool == "subtitles":
        payload["tool_cta_title"] = "¿Quieres extraer directamente el texto o subtítulo cronometrado?"
        payload["tool_cta_btn"] = "Abrir Extractor de Subtítulos"

    return payload


def _is_public_https_origin(origin: str) -> bool:
    parsed = urlparse(origin)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        return False
    if host in {"127.0.0.1", "localhost", "0.0.0.0"} or host.endswith(".local"):
        return False
    return True


def ping_indexnow(urls: list[str], origin: str) -> str:
    """Notify IndexNow search engines for public HTTPS production domains."""
    if not urls:
        return "no_urls"
    if not _is_public_https_origin(origin):
        return "skipped_local"

    settings = get_settings()
    key = settings.get("indexnow_key", "")
    if not key:
        return "missing_key"

    host = urlparse(origin).netloc
    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{origin}/{key}.txt",
        "urlList": urls[:100],
    }
    try:
        resp = httpx.post("https://api.indexnow.org/indexnow", json=payload, timeout=10.0)
        if resp.status_code in (200, 202):
            return "ok"
        return f"http_{resp.status_code}"
    except httpx.HTTPError:
        return "network_error"


def _prioritized_remaining_blueprints(cluster: str = "auto") -> list[dict[str, Any]]:
    published_paths = {p["path"] for p in get_dynamic_factory_pages()}
    candidates = [bp for bp in FACTORY_BLUEPRINTS if bp["path"] not in published_paths]

    if cluster and cluster != "auto":
        candidates = [bp for bp in candidates if bp["cluster"] == cluster]
        return candidates

    # Feedback loop from real analytics (Adrián Sáenz methodology):
    # Prioritize clusters matching the highest-visited platforms on the site!
    analytics = get_analytics_summary(days=14)
    top_text = " ".join(item["path"].lower() for item in analytics.get("top_pages", [])[:5])

    def _score(bp: dict[str, Any]) -> tuple[int, str]:
        score = 0
        plat = (bp.get("platform") or "").lower()
        if plat and plat in top_text:
            score += 10
        if bp["cluster"] == "formatos":
            score += 3
        elif bp["cluster"] == "convertidores":
            score += 2
        return (-score, bp["path"])

    candidates.sort(key=_score)
    return candidates


def seed_initial_factory_wave() -> int:
    """Seed Wave-1 factory pages once if empty, and refresh existing blueprint copy."""
    bp_map = {bp["path"]: bp for bp in FACTORY_BLUEPRINTS}
    existing = get_dynamic_factory_pages()
    if existing:
        updates = [
            (p["path"], _materialize_blueprint(bp_map[p["path"]]))
            for p in existing
            if p["path"] in bp_map
        ]
        sync_factory_pages_payloads(updates)
        return 0
    batch: list[tuple[str, str, dict[str, Any]]] = []
    for path in WAVE1_DEFAULT_PATHS:
        bp = bp_map.get(path)
        if bp:
            batch.append((bp["path"], bp["cluster"], _materialize_blueprint(bp)))
    if not batch:
        return 0
    return insert_factory_pages(batch, cluster_label="wave_1_inicial", indexnow_status="skipped_local")


def run_factory_batch(
    count: int = 10,
    cluster: str = "auto",
    notify_indexnow: bool = False,
    origin: str = "https://puroclip.com",
) -> dict[str, Any]:
    """Generate and publish the next batch of programmatic Spanish SEO pages."""
    safe_count = max(1, min(30, int(count)))
    candidates = _prioritized_remaining_blueprints(cluster=cluster)[:safe_count]
    if not candidates:
        return {
            "created_count": 0,
            "created_paths": [],
            "total_dynamic_pages": len(get_dynamic_factory_pages()),
            "remaining_blueprints": 0,
            "indexnow_status": "nothing_to_create",
        }

    batch = [(bp["path"], bp["cluster"], _materialize_blueprint(bp)) for bp in candidates]
    urls = [f"{origin}{bp['path']}" for bp in candidates]
    indexnow_status = ping_indexnow(urls, origin) if notify_indexnow else "disabled"
    created = insert_factory_pages(batch, cluster_label=cluster, indexnow_status=indexnow_status)

    all_dynamic = get_dynamic_factory_pages()
    remaining = len(_prioritized_remaining_blueprints(cluster="auto"))
    return {
        "created_count": created,
        "created_paths": [bp["path"] for bp in candidates],
        "total_dynamic_pages": len(all_dynamic),
        "remaining_blueprints": remaining,
        "indexnow_status": indexnow_status,
    }


def get_factory_status() -> dict[str, Any]:
    """Return Fábrica SEO inventory, remaining clusters, and recent runs."""
    dynamic_pages = get_dynamic_factory_pages()
    remaining = _prioritized_remaining_blueprints(cluster="auto")
    cluster_counts: dict[str, int] = {}
    for bp in remaining:
        cluster_counts[bp["cluster"]] = cluster_counts.get(bp["cluster"], 0) + 1

    return {
        "dynamic_pages_count": len(dynamic_pages),
        "total_blueprint_catalog": len(FACTORY_BLUEPRINTS),
        "remaining_count": len(remaining),
        "remaining_by_cluster": cluster_counts,
        "dynamic_pages": [
            {
                "path": p["path"],
                "title": p["title"],
                "cluster": p.get("_cluster", ""),
                "created_at": p.get("_created_at", ""),
                "indexnow_notified": p.get("_indexnow_notified", False),
            }
            for p in dynamic_pages
        ],
        "recent_runs": get_factory_runs(10),
    }
