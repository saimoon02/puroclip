"""Centralized SEO metadata, Hub-and-Spoke landing definitions, and Schema.org JSON-LD."""

from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv
from fastapi import Request

from app.analytics_db import get_dynamic_factory_pages, get_offer_for_category, get_settings
from app.config import BASE_DIR

load_dotenv(BASE_DIR / ".env")

SITE_NAME: str = os.environ.get("SITE_NAME", "PuroClip").strip() or "PuroClip"
SITE_BADGE: str = os.environ.get("SITE_BADGE", "HD").strip() or "HD"
SITE_URL: str = os.environ.get("SITE_URL", "").strip().rstrip("/")
LASTMOD_DATE: str = "2026-12-15"


def resolve_site_origin(request: Request | None = None) -> str:
    """Return configured production SITE_URL or current request origin for local dev."""
    if SITE_URL:
        return SITE_URL
    if request is not None:
        return str(request.base_url).rstrip("/")
    return "http://127.0.0.1:8000"


def _apply_brand(text: str, site_name: str) -> str:
    return text.replace("{SITE_NAME}", site_name)


SEO_PAGES: list[dict[str, Any]] = [
    {
        "path": "/",
        "priority": "1.0",
        "changefreq": "weekly",
        "breadcrumb": "Inicio",
        "platform": None,
        "tool": None,
        "target": None,
        "badge_text": None,
        "badge_class": None,
        "short_label": "Inicio",
        "title": "{SITE_NAME} — Descargar Videos Gratis de Redes Sociales",
        "description": "Descarga videos públicos de YouTube, TikTok sin marca de agua, Instagram, Facebook, X y Reddit en MP4 HD/4K o MP3 gratis, rápido y sin anuncios.",
        "h1": "Descargar Videos Gratis de Redes Sociales",
        "placeholder": "Pegue aquí el enlace a un vídeo",
        "editorial_heading": "Descargador Todo en Uno de Videos y Audio en Máxima Calidad",
        "editorial_paragraphs": [
            "{SITE_NAME} te permite guardar videos públicos y extraer audio de YouTube, TikTok, Instagram, Facebook, X (Twitter), Reddit, Vimeo, Pinterest y más de 1,700 sitios compatibles desde una sola interfaz limpia, rápida y libre de publicidad invasiva.",
            "Al combinar pistas de video y audio en alta definición automáticamente, obtienes archivos MP4 listos para reproducir en HD, Full HD 1080p, 2K o 4K, además de conversión directa a MP3, GIF animado y descarga de subtítulos en formato SRT o TXT.",
        ],
        "steps": [
            ("Copia el enlace del video público", "Abre YouTube, TikTok, Instagram, Facebook o tu red social favorita, pulsa Compartir y selecciona Copiar enlace."),
            ("Pega la URL en el buscador superior", "Inserta la dirección en el buscador de {SITE_NAME} o usa el botón Pegar para analizar formatos al instante."),
            ("Elige formato MP4, 4K o MP3", "Selecciona resolución desde 360p hasta 4K Ultra HD, audio MP3 320 kbps o abre Más formatos para elegir calidades avanzadas."),
            ("Guarda, reproduce o convierte", "Descarga el archivo en tu dispositivo, reprodúcelo al instante o transfórmalo con el convertidor integrado."),
        ],
        "faqs": [
            ("¿Qué redes sociales y sitios web son compatibles con {SITE_NAME}?", "Admite enlaces públicos de YouTube, TikTok, Instagram Reels, Facebook, X (Twitter), Reddit, Vimeo, Dailymotion, Pinterest, VK, Twitch, SoundCloud, Threads y más de 1,700 plataformas."),
            ("¿En qué formatos y calidades puedo descargar videos?", "Puedes guardar videos en MP4 desde 360p y 720p HD hasta 1080p Full HD, 2K y 4K cuando la fuente original lo ofrece, o extraer el audio directamente en MP3, M4A y WAV."),
            ("¿Tiene publicidad, ventanas emergentes o límite de descargas?", "No. {SITE_NAME} es una herramienta limpia sin pop-ups, sin redirecciones ni límites artificiales de uso."),
            ("¿Por qué algunos videos privados o con DRM no se pueden descargar?", "Solo procesamos contenido público sin cifrado DRM. Los videos privados, restringidos por sesión o protegidos con DRM muestran un aviso claro y no se descargan."),
        ],
        "related_paths": [
            "/descargar-videos-youtube",
            "/descargar-videos-tiktok",
            "/descargar-videos-instagram",
            "/convertir-mp4-a-mp3",
        ],
    },
    {
        "path": "/descargar-videos-youtube",
        "priority": "0.9",
        "changefreq": "weekly",
        "breadcrumb": "YouTube",
        "platform": "YouTube",
        "tool": None,
        "target": None,
        "badge_text": "YT",
        "badge_class": "bg-red",
        "short_label": "youtube.com",
        "title": "Descargar Videos de YouTube Gratis en MP4 HD, 4K y MP3",
        "description": "Baja videos y Shorts de YouTube en MP4 720p, 1080p Full HD o 4K con audio fusionado, extrae MP3 320 kbps y descarga listas de reproducción.",
        "h1": "Descargar Videos de YouTube en MP4 HD, 4K y MP3",
        "placeholder": "https://www.youtube.com/watch?v=... o Shorts",
        "editorial_heading": "Bajar Videos de YouTube y YouTube Shorts sin Perder Calidad",
        "editorial_paragraphs": [
            "YouTube separa las pistas de video 1080p, 2K y 4K de la pista de audio original. {SITE_NAME} descarga ambos flujos y los une automáticamente en un solo archivo MP4 universal con sonido sincronizado.",
            "También puedes analizar enlaces de YouTube Shorts, extraer solo el audio en MP3 de hasta 320 kbps o M4A original, explorar listas de reproducción completas y obtener subtítulos limpios.",
        ],
        "steps": [
            ("Copia la URL de YouTube o Shorts", "Copia el enlace desde la barra del navegador o desde el botón Compartir de la app de YouTube."),
            ("Analiza el enlace en {SITE_NAME}", "Pega la dirección arriba y haz clic en Descargar para listar todas las resoluciones y audios disponibles."),
            ("Selecciona 1080p, 4K o MP3", "Elige MP4 Full HD / 4K para video con sonido, o selecciona MP3 320 kbps si solo necesitas la pista de audio."),
            ("Descarga o guarda subtítulos", "Inicia la descarga en un clic y, si el video incluye subtítulos, extráelos en .SRT o .TXT desde el mismo panel."),
        ],
        "faqs": [
            ("¿Puedo descargar videos de YouTube en 1080p y 4K con audio?", "Sí. Cuando el video ofrece 1080p, 1440p o 2160p (4K), {SITE_NAME} combina automáticamente el video y el audio en un MP4 listo para reproducir."),
            ("¿Funciona también con YouTube Shorts y listas?", "Sí, pega el enlace de cualquier Short público o activa 'Analizar lista completa' cuando pegues una URL de playlist."),
            ("¿Cómo convierto un video de YouTube a MP3?", "Analiza el enlace y selecciona MP3 320 kbps o MP3 192 kbps en el menú desplegable junto al botón Descargar."),
        ],
        "related_paths": [
            "/descargar-subtitulos-youtube",
            "/convertir-mp4-a-mp3",
            "/descargar-videos-tiktok",
            "/descargar-videos-instagram",
        ],
    },
    {
        "path": "/descargar-videos-tiktok",
        "priority": "0.9",
        "changefreq": "weekly",
        "breadcrumb": "TikTok",
        "platform": "TikTok",
        "tool": None,
        "target": None,
        "badge_text": "TT",
        "badge_class": "bg-dark",
        "short_label": "tiktok.com",
        "title": "Descargar Videos de TikTok Sin Marca de Agua Gratis HD",
        "description": "Guarda videos públicos de TikTok en MP4 HD sin marca de agua o extrae el sonido original en MP3 320 kbps rápido y sin anuncios.",
        "h1": "Descargar Videos de TikTok Sin Marca de Agua en HD",
        "placeholder": "https://www.tiktok.com/@usuario/video/...",
        "editorial_heading": "Bajar TikToks Limpios en MP4 y Audio MP3",
        "editorial_paragraphs": [
            "Con {SITE_NAME} puedes analizar cualquier enlace público de TikTok (incluidos enlaces cortos vm.tiktok.com) para obtener el archivo MP4 en la resolución vertical original sin recorte y con el audio intacto.",
            "Si buscas únicamente la música o el audio viral del clip, selecciona MP3 320 kbps o M4A en el selector de calidad para guardarlo al instante.",
        ],
        "steps": [
            ("Copia el enlace del TikTok", "Pulsa el icono de Compartir en TikTok y toca Copiar enlace."),
            ("Pega la URL en el campo superior", "Introduce el enlace en {SITE_NAME} y pulsa Descargar para detectar los flujos disponibles."),
            ("Elige MP4 HD o audio MP3", "Escoge la mejor calidad MP4 vertical disponible o extrae directamente el audio en MP3."),
            ("Guarda el video en tu dispositivo", "Descarga el archivo sin ventanas emergentes ni redirecciones publicitarias."),
        ],
        "faqs": [
            ("¿Los videos de TikTok se descargan sin marca de agua?", "Cuando TikTok expone la versión limpia del stream en sus fuentes públicas, {SITE_NAME} prioriza automáticamente el flujo sin marca de agua y en la máxima resolución disponible."),
            ("¿Puedo descargar solo el audio o canción de un TikTok?", "Sí. Selecciona MP3 320 kbps, MP3 192 kbps o M4A en la lista de formatos tras analizar el enlace."),
            ("¿Sirven los enlaces cortos de móvil como vm.tiktok.com?", "Sí, {SITE_NAME} resuelve enlaces cortos públicos automáticamente."),
        ],
        "related_paths": [
            "/descargar-videos-instagram",
            "/descargar-videos-youtube",
            "/convertir-mp4-a-gif",
            "/convertir-mp4-a-mp3",
        ],
    },
    {
        "path": "/descargar-videos-instagram",
        "priority": "0.9",
        "changefreq": "weekly",
        "breadcrumb": "Instagram",
        "platform": "Instagram",
        "tool": None,
        "target": None,
        "badge_text": "IG",
        "badge_class": "bg-orange",
        "short_label": "instagram.com",
        "title": "Descargar Reels y Videos de Instagram Online Gratis HD",
        "description": "Descarga Reels y videos públicos de Instagram en formato MP4 HD con audio original, rápido, privado y sin instalar aplicaciones.",
        "h1": "Descargar Reels y Videos de Instagram en MP4 HD",
        "placeholder": "https://www.instagram.com/reel/...",
        "editorial_heading": "Guardar Reels y Publicaciones de Video de Instagram",
        "editorial_paragraphs": [
            "Guarda Reels públicos y videos del feed de Instagram en formato MP4 compatible con cualquier móvil o computadora, manteniendo la relación de aspecto vertical u horizontal original.",
            "También puedes extraer el audio de un Reel en formato MP3 o convertir el clip descargado en un GIF animado desde la misma plataforma.",
        ],
        "steps": [
            ("Copia el enlace del Reel o post", "Abre Instagram, toca los tres puntos o el icono de avión del Reel público y selecciona Copiar enlace."),
            ("Pega el enlace en {SITE_NAME}", "Inserta la URL en la barra verde superior y haz clic en Descargar."),
            ("Selecciona calidad MP4 o MP3", "Escoge entre video MP4 HD o extracción directa de audio MP3 / M4A."),
            ("Descarga tu Reel al instante", "Guarda el archivo final o reprodúcelo directamente desde Mis Descargas."),
        ],
        "faqs": [
            ("¿Puedo descargar Reels de cuentas privadas?", "No. Por privacidad y seguridad, {SITE_NAME} únicamente descarga Reels y publicaciones de cuentas públicas de Instagram."),
            ("¿Se descarga con sonido?", "Sí, todos los MP4 generados conservan la pista de audio original del Reel o video."),
            ("¿Puedo convertir un Reel de Instagram a MP3?", "Sí, selecciona la opción MP3 320 kbps o 192 kbps antes de pulsar el botón de descarga final."),
        ],
        "related_paths": [
            "/descargar-videos-tiktok",
            "/descargar-videos-facebook",
            "/descargar-videos-threads",
            "/convertir-mp4-a-mp3",
        ],
    },
    {
        "path": "/descargar-videos-facebook",
        "priority": "0.9",
        "changefreq": "weekly",
        "breadcrumb": "Facebook",
        "platform": "Facebook",
        "tool": None,
        "target": None,
        "badge_text": "FB",
        "badge_class": "bg-blue",
        "short_label": "facebook.com",
        "title": "Descargar Videos de Facebook Gratis en HD y MP4",
        "description": "Baja videos públicos, Watch y Reels de Facebook en MP4 SD o HD 1080p con audio sincronizado, gratis y sin software externo.",
        "h1": "Descargar Videos y Reels de Facebook en MP4 HD",
        "placeholder": "https://www.facebook.com/watch/?v=...",
        "editorial_heading": "Descargar Videos Públicos y Facebook Watch en Alta Definición",
        "editorial_paragraphs": [
            "Facebook Watch y los Reels de Facebook ofrecen calidades desde 360p hasta 1080p HD. {SITE_NAME} detecta automáticamente las resoluciones disponibles y combina video + audio si la plataforma los entrega por separado.",
            "Funciona con enlaces estándar de facebook.com/watch, reels públicos y enlaces cortos fb.watch.",
        ],
        "steps": [
            ("Copia la URL del video de Facebook", "Haz clic en Compartir en la publicación pública de Facebook y elige Copiar enlace."),
            ("Analiza el enlace", "Pega la dirección en el cuadro superior de {SITE_NAME} y pulsa Descargar."),
            ("Elige HD o SD", "Selecciona MP4 1080p, 720p HD, SD o audio MP3 según lo que necesites."),
            ("Guarda el archivo MP4", "Espera unos segundos a que finalice el procesamiento de video y audio y descarga el archivo."),
        ],
        "faqs": [
            ("¿Admite enlaces fb.watch y Reels de Facebook?", "Sí, puedes pegar tanto enlaces de Facebook Watch como URLs de Reels públicos y fb.watch."),
            ("¿Puedo bajar videos de grupos privados de Facebook?", "No. Solo es posible descargar videos con visibilidad pública sin requerir inicio de sesión."),
            ("¿Cómo extraigo solo el audio de un video de Facebook?", "Tras analizar el enlace, elige MP3 320 kbps o M4A en el desplegable de formatos."),
        ],
        "related_paths": [
            "/descargar-videos-instagram",
            "/descargar-videos-youtube",
            "/descargar-videos-twitter-x",
            "/convertir-mp4-a-mp3",
        ],
    },
    {
        "path": "/descargar-videos-twitter-x",
        "priority": "0.85",
        "changefreq": "weekly",
        "breadcrumb": "X (Twitter)",
        "platform": "X (Twitter)",
        "tool": None,
        "target": None,
        "badge_text": "X",
        "badge_class": "bg-dark",
        "short_label": "x.com (Twitter)",
        "title": "Descargar Videos y GIFs de X (Twitter) Gratis en MP4",
        "description": "Guarda videos y GIFs publicados en X (antes Twitter) en formato MP4 de máxima resolución con audio, directo y sin anuncios.",
        "h1": "Descargar Videos y GIFs de X (Twitter) en MP4",
        "placeholder": "https://x.com/usuario/status/...",
        "editorial_heading": "Bajar Videos de Tweets en x.com y twitter.com",
        "editorial_paragraphs": [
            "Los videos y GIFs animados compartidos en X (Twitter) suelen distribuirse en varias resoluciones HLS/MP4. {SITE_NAME} identifica la variante de mayor nitidez y la entrega en un MP4 estándar.",
            "Si publicaron un GIF en X y lo necesitas como archivo GIF real para compartir, puedes descargarlo en MP4 y pasarlo al convertidor MP4 a GIF en un clic.",
        ],
        "steps": [
            ("Copia el enlace del post en X", "Pulsa el icono de Compartir debajo del tweet con video y elige Copiar enlace."),
            ("Pega la URL de x.com o twitter.com", "Introduce la dirección en {SITE_NAME} y haz clic en Descargar."),
            ("Selecciona la resolución MP4", "Elige 1080p, 720p HD o la máxima calidad disponible en la publicación."),
            ("Descarga o convierte a GIF", "Guarda el MP4 directamente o usa el convertidor integrado si lo prefieres en formato GIF."),
        ],
        "faqs": [
            ("¿Funciona con enlaces antiguos de twitter.com y nuevos de x.com?", "Sí, ambos dominios son compatibles automáticamente."),
            ("¿Puedo convertir un video de X en GIF animado?", "Sí. Descarga el video en MP4 y utiliza nuestra herramienta Convertir MP4 a GIF para generar un GIF optimizado."),
            ("¿Qué pasa si la cuenta de X está protegida con candado?", "Las publicaciones de cuentas privadas o protegidas no son accesibles sin sesión y no pueden descargarse."),
        ],
        "related_paths": [
            "/convertir-mp4-a-gif",
            "/descargar-videos-reddit",
            "/descargar-videos-tiktok",
            "/descargar-videos-threads",
        ],
    },
    {
        "path": "/descargar-videos-reddit",
        "priority": "0.85",
        "changefreq": "weekly",
        "breadcrumb": "Reddit",
        "platform": "Reddit",
        "tool": None,
        "target": None,
        "badge_text": "r/",
        "badge_class": "bg-orange",
        "short_label": "reddit.com",
        "title": "Descargar Videos de Reddit Con Audio en MP4 Gratis",
        "description": "Descarga videos de Reddit (v.redd.it) fusionando automáticamente la pista de video y el audio original en un solo archivo MP4 HD.",
        "h1": "Descargar Videos de Reddit Con Audio en MP4",
        "placeholder": "https://www.reddit.com/r/.../comments/...",
        "editorial_heading": "Solución Definitiva para Videos de Reddit sin Sonido",
        "editorial_paragraphs": [
            "Reddit almacena el flujo de video (v.redd.it) y la pista de audio en archivos separados, por lo que al guardarlos de forma manual quedan mudos. {SITE_NAME} une automáticamente ambas pistas en alta definición.",
            "Solo pega el enlace de la publicación de Reddit y descarga un archivo MP4 completo con audio perfectamente sincronizado.",
        ],
        "steps": [
            ("Copia el enlace del post de Reddit", "Abre el hilo de Reddit, toca Compartir y selecciona Copiar enlace."),
            ("Pega la URL en {SITE_NAME}", "Analiza el post para detectar todas las pistas de video y audio disponibles."),
            ("Elige calidad MP4 o MP3", "Selecciona 1080p, 720p HD o audio MP3 si solo quieres el sonido."),
            ("Descarga el MP4 con audio unido", "{SITE_NAME} fusiona video y audio automáticamente antes de entregarte el archivo final."),
        ],
        "faqs": [
            ("¿Por qué otros sitios descargan videos de Reddit sin audio?", "Porque Reddit separa las pistas de video y sonido. {SITE_NAME} une ambos flujos automáticamente en un único MP4 con audio."),
            ("¿Funciona con enlaces compartidos desde la app móvil (/s/...)?", "Sí, procesa enlaces completos de publicaciones y enlaces cortos compartidos desde móvil."),
            ("¿Se pueden descargar GIFs alojados en Reddit?", "Sí, los clips cortos y GIFs en MP4 de Reddit se analizan y descargan sin problema."),
        ],
        "related_paths": [
            "/descargar-videos-twitter-x",
            "/convertir-mp4-a-gif",
            "/descargar-videos-youtube",
            "/descargar-videos-twitch",
        ],
    },
    {
        "path": "/descargar-videos-pinterest",
        "priority": "0.85",
        "changefreq": "weekly",
        "breadcrumb": "Pinterest",
        "platform": "Pinterest",
        "tool": None,
        "target": None,
        "badge_text": "P",
        "badge_class": "bg-red",
        "short_label": "pinterest.com",
        "title": "Descargar Videos de Pinterest Gratis en MP4 HD",
        "description": "Guarda Idea Pins y videos públicos de Pinterest en formato MP4 de alta calidad de forma rápida y sin marcas de agua añadidas.",
        "h1": "Descargar Videos de Pinterest en MP4 HD",
        "placeholder": "https://www.pinterest.com/pin/...",
        "editorial_heading": "Guardar Pines de Video de Pinterest en Calidad Original",
        "editorial_paragraphs": [
            "Descarga tutoriales, recetas, ideas de diseño e Idea Pins con video publicados en Pinterest directamente en formato MP4 estándar.",
            "Ten en cuenta que únicamente los pines que contienen video o animación en stream generan archivo MP4 descargable (los pines de imagen fija no contienen pista de video).",
        ],
        "steps": [
            ("Copia la URL del Pin de video", "Abre el Pin con video en Pinterest, pulsa Compartir y toca Copiar enlace."),
            ("Pega el enlace en {SITE_NAME}", "Analiza el Pin (incluidos enlaces pin.it) en el campo verde superior."),
            ("Selecciona formato MP4", "Elige la resolución MP4 disponible o extrae su audio en MP3."),
            ("Guarda el video en tu dispositivo", "Descárgalo sin registros ni extensiones adicionales."),
        ],
        "faqs": [
            ("¿Admite enlaces cortos pin.it?", "Sí, puedes pegar tanto pinterest.com/pin/... como enlaces acortados pin.it."),
            ("¿Por qué un Pin de solo foto no muestra opciones de video?", "Porque las imágenes estáticas en Pinterest no poseen stream de video; {SITE_NAME} está optimizado para pines con video."),
            ("¿Puedo convertir un video de Pinterest a GIF?", "Sí, después de bajarlo en MP4 puedes convertirlo a GIF en la sección Convertir MP4 a GIF."),
        ],
        "related_paths": [
            "/descargar-videos-instagram",
            "/descargar-videos-tiktok",
            "/convertir-mp4-a-gif",
            "/descargar-videos-facebook",
        ],
    },
    {
        "path": "/descargar-videos-vimeo",
        "priority": "0.8",
        "changefreq": "monthly",
        "breadcrumb": "Vimeo",
        "platform": "Vimeo",
        "tool": None,
        "target": None,
        "badge_text": "v",
        "badge_class": "bg-cyan",
        "short_label": "vimeo.com",
        "title": "Descargar Videos de Vimeo Online Gratis en HD y 4K",
        "description": "Descarga videos públicos de Vimeo en MP4 HD, Full HD 1080p o 4K con audio original o extrae el audio en MP3 y WAV.",
        "h1": "Descargar Videos de Vimeo en HD y 4K",
        "placeholder": "https://vimeo.com/...",
        "editorial_heading": "Descargador de Videos Públicos de Vimeo en Alta Definición",
        "editorial_paragraphs": [
            "Vimeo destaca por su alta tasa de bits y calidad cinematográfica. {SITE_NAME} detecta las pistas públicas en 720p, 1080p y hasta 4K cuando están disponibles sin protección por contraseña.",
            "Ideal para guardar cortometrajes públicos, showreels o extraer audio limpio en WAV o MP3.",
        ],
        "steps": [
            ("Copia la dirección del video en Vimeo", "Copia el enlace público vimeo.com/... desde tu navegador."),
            ("Analiza el enlace", "Pégalo en la barra superior de {SITE_NAME} y pulsa Descargar."),
            ("Elige la resolución", "Escoge 1080p, 4K o el formato técnico exacto en Más formatos."),
            ("Guarda el archivo MP4", "Descarga el video combinado en un único archivo listo para reproducir."),
        ],
        "faqs": [
            ("¿Puedo descargar videos privados o protegidos por contraseña en Vimeo?", "No. Solo se pueden analizar y descargar videos públicos sin contraseña ni restricción de dominio privado."),
            ("¿Se conserva la calidad original de Vimeo?", "Sí, puedes elegir la resolución más alta expuesta por el stream público."),
            ("¿Puedo descargar solo el audio en WAV sin compresión?", "Sí, selecciona WAV Sin compresión en el selector de formatos tras analizar el enlace."),
        ],
        "related_paths": [
            "/descargar-videos-dailymotion",
            "/descargar-videos-youtube",
            "/convertir-mp4-a-mp3",
            "/convertir-video-a-mp4",
        ],
    },
    {
        "path": "/descargar-videos-dailymotion",
        "priority": "0.8",
        "changefreq": "monthly",
        "breadcrumb": "Dailymotion",
        "platform": "Dailymotion",
        "tool": None,
        "target": None,
        "badge_text": "d",
        "badge_class": "bg-blue",
        "short_label": "dailymotion.com",
        "title": "Descargar Videos de Dailymotion Gratis en MP4 HD",
        "description": "Baja videos públicos de Dailymotion en MP4 de 360p a 1080p Full HD o extrae audio MP3 gratis y sin publicidad.",
        "h1": "Descargar Videos de Dailymotion en MP4 HD",
        "placeholder": "https://www.dailymotion.com/video/...",
        "editorial_heading": "Guardar Videos de Dailymotion sin Pausas ni Anuncios",
        "editorial_paragraphs": [
            "Evita los anuncios pre-roll y guarda cualquier video público de Dailymotion o enlaces cortos dai.ly directamente en formato MP4.",
            "Selecciona entre distintas resoluciones adaptativas o convierte el stream a MP3 de alta calidad.",
        ],
        "steps": [
            ("Copia la URL de Dailymotion", "Copia el enlace del video (dailymotion.com/video/... o dai.ly/...)."),
            ("Pégalo en el buscador superior", "Pulsa Descargar para listar las calidades disponibles."),
            ("Escoge calidad MP4 o MP3", "Selecciona 720p, 1080p o audio MP3."),
            ("Descarga al instante", "Guarda el archivo resultante directamente en tu equipo."),
        ],
        "faqs": [
            ("¿Acepta enlaces acortados dai.ly?", "Sí, procesa tanto enlaces largos de dailymotion.com como enlaces cortos dai.ly."),
            ("¿En qué formato se descargan los videos?", "Se entregan en formato MP4 estándar compatible con cualquier reproductor."),
            ("¿Puedo extraer solo el audio de un programa de Dailymotion?", "Sí, seleccionando MP3 320 kbps o M4A en el menú de calidades."),
        ],
        "related_paths": [
            "/descargar-videos-vimeo",
            "/descargar-videos-youtube",
            "/descargar-videos-vk",
            "/convertir-mp4-a-mp3",
        ],
    },
    {
        "path": "/descargar-videos-vk",
        "priority": "0.8",
        "changefreq": "monthly",
        "breadcrumb": "VK",
        "platform": "VK",
        "tool": None,
        "target": None,
        "badge_text": "VK",
        "badge_class": "bg-vk",
        "short_label": "vk.com",
        "title": "Descargar Videos de VK (VKontakte) Gratis en MP4 HD",
        "description": "Descarga videos públicos de VK y VK Video en MP4 hasta 1080p Full HD de manera rápida, directa y sin instalar extensiones.",
        "h1": "Descargar Videos de VK (VKontakte) en MP4",
        "placeholder": "https://vk.com/video...",
        "editorial_heading": "Bajar Videos Públicos de VK y VK Video en MP4",
        "editorial_paragraphs": [
            "{SITE_NAME} analiza enlaces públicos de vk.com y vkvideo.ru para ofrecerte todas las resoluciones disponibles desde 360p hasta 1080p.",
            "También puedes revisar los streams técnicos individuales o extraer únicamente la pista de audio en MP3.",
        ],
        "steps": [
            ("Copia el enlace del video en VK", "Abre el video público en VK y copia su URL de la barra de direcciones."),
            ("Analiza el enlace", "Pégalo en {SITE_NAME} y pulsa Descargar."),
            ("Selecciona la resolución", "Elige la calidad MP4 que prefieras o MP3 para audio."),
            ("Guarda el video", "Descárgalo en tu computadora o reprodúcelo al instante."),
        ],
        "faqs": [
            ("¿Funciona con videos públicos de vkvideo.ru?", "Sí, es compatible con enlaces públicos de vk.com/video y vkvideo.ru."),
            ("¿Necesito iniciar sesión en VK?", "No, solo funciona con videos públicos accesibles sin cuenta."),
            ("¿Qué calidades suele ofrecer VK?", "Dependiendo del video original, suele ofrecer 360p, 480p, 720p HD y 1080p Full HD."),
        ],
        "related_paths": [
            "/descargar-videos-dailymotion",
            "/descargar-videos-youtube",
            "/descargar-videos-twitch",
            "/convertir-video-a-mp4",
        ],
    },
    {
        "path": "/descargar-videos-twitch",
        "priority": "0.8",
        "changefreq": "monthly",
        "breadcrumb": "Twitch",
        "platform": "Twitch",
        "tool": None,
        "target": None,
        "badge_text": "Tw",
        "badge_class": "bg-purple",
        "short_label": "twitch.tv",
        "title": "Descargar Clips y VODs de Twitch Gratis en MP4 HD",
        "description": "Descarga clips públicos y retransmisiones pasadas (VODs) de Twitch en MP4 720p/1080p 60fps o extrae el audio en MP3.",
        "h1": "Descargar Clips y VODs de Twitch en MP4 HD",
        "placeholder": "https://www.twitch.tv/videos/... o clips.twitch.tv/...",
        "editorial_heading": "Guardar Mejores Momentos, Clips y Streams de Twitch",
        "editorial_paragraphs": [
            "Guarda clips públicos de Twitch y retransmisiones pasadas (VODs sin restricción de suscriptores) en MP4 de alta fluidez para editarlos o verlos sin conexión.",
            "Si descargaste un clip y quieres compartirlo en redes como un bucle corto, conviértelo en GIF desde nuestra herramienta MP4 a GIF.",
        ],
        "steps": [
            ("Copia la URL del clip o VOD", "Copia el enlace del clip (clips.twitch.tv o twitch.tv/.../clip/...) o del VOD público."),
            ("Pega el enlace en {SITE_NAME}", "Inicia el análisis para detectar las calidades disponibles."),
            ("Elige 1080p, 720p o audio", "Selecciona la resolución MP4 deseada o audio MP3."),
            ("Descarga o convierte a GIF", "Guarda el MP4 resultante o pásalo al convertidor GIF."),
        ],
        "faqs": [
            ("¿Puedo descargar clips de Twitch en 1080p60?", "Sí, cuando el clip original se emitió a 1080p 60fps, aparecerá esa calidad en el análisis."),
            ("¿Funciona con VODs exclusivos para suscriptores?", "No. Los VODs restringidos únicamente a suscriptores requieren autenticación privada y no se descargan."),
            ("¿Puedo convertir un clip de Twitch en GIF?", "Sí, usa la herramienta Convertir MP4 a GIF y elige la duración y FPS que desees."),
        ],
        "related_paths": [
            "/convertir-mp4-a-gif",
            "/descargar-videos-youtube",
            "/descargar-videos-reddit",
            "/convertir-video-a-mp4",
        ],
    },
    {
        "path": "/descargar-audio-soundcloud",
        "priority": "0.8",
        "changefreq": "monthly",
        "breadcrumb": "SoundCloud",
        "platform": "SoundCloud",
        "tool": None,
        "target": None,
        "badge_text": "SC",
        "badge_class": "bg-sc",
        "short_label": "soundcloud.com",
        "title": "Descargar Audio y Música de SoundCloud a MP3 Gratis",
        "description": "Convierte y descarga pistas públicas, podcasts y sets de SoundCloud en formato MP3 320 kbps, M4A o WAV sin compresión.",
        "h1": "Descargar Música y Audio de SoundCloud a MP3",
        "placeholder": "https://soundcloud.com/artista/pista",
        "editorial_heading": "Extraer Pistas Públicas y Podcasts de SoundCloud",
        "editorial_paragraphs": [
            "Guarda canciones independientes, podcasts, sesiones de DJ y pistas públicas de SoundCloud en formato MP3 de 320 kbps, M4A o WAV.",
            "El sistema mantiene el título original de la pista y limpia automáticamente los caracteres inválidos en el nombre de archivo.",
        ],
        "steps": [
            ("Copia la URL de la pista en SoundCloud", "Abre la canción o podcast público y copia su enlace."),
            ("Pega el enlace en {SITE_NAME}", "Analiza la pista para verificar los flujos de audio disponibles."),
            ("Elige MP3, M4A o WAV", "Selecciona MP3 320 kbps, MP3 192 kbps, M4A original o WAV."),
            ("Descarga tu archivo de audio", "Guárdalo en tu computadora o escúchalo directamente en el reproductor integrado."),
        ],
        "faqs": [
            ("¿Puedo descargar pistas marcadas como SoundCloud Go+?", "No. Las pistas de pago o restringidas con DRM de Go+ no están disponibles para descarga pública."),
            ("¿Qué formato de audio me conviene más?", "MP3 320 kbps ofrece máxima compatibilidad con excelente calidad, mientras que M4A conserva el stream AAC original si está disponible."),
            ("¿Funciona con sets largos o podcasts?", "Sí, procesa pistas individuales y podcasts públicos largos sin cortes."),
        ],
        "related_paths": [
            "/convertir-mp4-a-mp3",
            "/descargar-videos-youtube",
            "/descargar-videos-tiktok",
            "/descargar-subtitulos-youtube",
        ],
    },
    {
        "path": "/descargar-videos-threads",
        "priority": "0.8",
        "changefreq": "monthly",
        "breadcrumb": "Threads",
        "platform": "Threads",
        "tool": None,
        "target": None,
        "badge_text": "@",
        "badge_class": "bg-dark",
        "short_label": "Threads",
        "title": "Descargar Videos de Threads Gratis en MP4 HD",
        "description": "Descarga videos públicos publicados en Threads (threads.net / threads.com) en formato MP4 de alta calidad con sonido.",
        "h1": "Descargar Videos de Threads en MP4 HD",
        "placeholder": "https://www.threads.net/@usuario/post/...",
        "editorial_heading": "Guardar Videos Públicos de Threads en Segundos",
        "editorial_paragraphs": [
            "Threads alberga cada vez más clips cortos y videos informativos. {SITE_NAME} extrae directamente el stream MP4 público de cualquier publicación de Threads con su audio original.",
            "Compatible tanto con enlaces de threads.net como de threads.com.",
        ],
        "steps": [
            ("Copia el enlace del post en Threads", "Pulsa el icono de compartir en la publicación pública y selecciona Copiar enlace."),
            ("Pega la URL en {SITE_NAME}", "Analiza la publicación desde la barra superior."),
            ("Elige calidad MP4 o MP3", "Selecciona el formato MP4 disponible o extrae el audio en MP3."),
            ("Guarda el video", "Descarga el archivo MP4 listo para compartir o archivar."),
        ],
        "faqs": [
            ("¿Funciona con perfiles privados de Threads?", "No. Únicamente procesa publicaciones de perfiles públicos de Threads."),
            ("¿Conserva el sonido original del video?", "Sí, descarga video y audio juntos en formato MP4."),
            ("¿También soporta enlaces de Instagram?", "Sí, puedes usar nuestra sección dedicada para Instagram Reels."),
        ],
        "related_paths": [
            "/descargar-videos-instagram",
            "/descargar-videos-twitter-x",
            "/descargar-videos-facebook",
            "/descargar-videos-tiktok",
        ],
    },
    {
        "path": "/convertir-mp4-a-mp3",
        "priority": "0.9",
        "changefreq": "weekly",
        "breadcrumb": "MP4 a MP3",
        "platform": None,
        "tool": "convert",
        "target": "mp3",
        "badge_text": "MP3",
        "badge_class": "bg-dark",
        "short_label": "MP4 to MP3",
        "title": "Convertir MP4 a MP3 Gratis — Extractor de Audio Online",
        "description": "Convierte videos MP4, MOV, MKV y WEBM a MP3 320 kbps o extrae audio directo desde enlaces de YouTube y redes sociales.",
        "h1": "Convertir MP4 a MP3 y Extraer Audio en Alta Calidad",
        "placeholder": "Pega un enlace de video para bajarlo en MP3, o usa el convertidor abajo",
        "tool_cta_title": "¿Ya tienes el archivo MP4, MOV o MKV en tu computadora?",
        "tool_cta_btn": "Abrir Convertidor MP4 a MP3",
        "editorial_heading": "Dos Formas de Pasar Cualquier Video a MP3 320 kbps",
        "editorial_paragraphs": [
            "Si ya tienes un archivo de video en tu dispositivo (MP4, MOV, MKV, WEBM o AVI), abre nuestro Convertidor MP4 a MP3 arriba y transfórmalo a audio en 320 kbps, 192 kbps o 128 kbps de forma rápida y privada.",
            "Si prefieres extraer el audio directamente desde un enlace web de YouTube, TikTok o SoundCloud, pega la URL en el buscador superior y selecciona MP3 320 kbps.",
        ],
        "steps": [
            ("Elige un archivo o enlace web", "Arrastra tu video al convertidor o pega un enlace público arriba."),
            ("Selecciona formato de salida MP3", "Escoge calidad Alta (320 kbps), Equilibrada (192 kbps) o Rápida (128 kbps)."),
            ("Opcional: recorta un fragmento", "Indica segundo de inicio y duración si solo necesitas un extracto del audio."),
            ("Descarga tu archivo MP3", "Guarda el audio convertido al instante o escúchalo desde Mis Descargas."),
        ],
        "faqs": [
            ("¿Qué formatos de entrada acepta el convertidor a MP3?", "Acepta MP4, MOV, MKV, WEBM, AVI, FLV, M4V, WMV, TS, WAV, M4A, OGG, FLAC y AAC de hasta 2 GB."),
            ("¿La conversión se realiza sin pérdida de privacidad?", "Sí, procesamos tu archivo únicamente para entregarte la conversión solicitada, sin registros ni cuentas."),
            ("¿Puedo convertir también a M4A o WAV?", "Sí, en el selector de formato del convertidor puedes elegir MP3, M4A o WAV sin compresión."),
        ],
        "related_paths": [
            "/convertir-video-a-mp4",
            "/convertir-mp4-a-gif",
            "/descargar-audio-soundcloud",
            "/descargar-videos-youtube",
        ],
    },
    {
        "path": "/convertir-mp4-a-gif",
        "priority": "0.85",
        "changefreq": "weekly",
        "breadcrumb": "MP4 a GIF",
        "platform": None,
        "tool": "convert",
        "target": "gif",
        "badge_text": "GIF",
        "badge_class": "bg-dark",
        "short_label": "MP4 to GIF",
        "title": "Convertir MP4 a GIF Animado HD Gratis — Alta Nitidez",
        "description": "Convierte videos MP4, MOV o WEBM a GIF animado nítido con paleta de color optimizada, control de FPS, ancho y recorte.",
        "h1": "Convertir Video MP4 a GIF Animado en Alta Calidad",
        "placeholder": "Pega un enlace de video o abre el convertidor MP4 a GIF abajo",
        "tool_cta_title": "¿Tienes un clip en tu dispositivo listo para convertir a GIF?",
        "tool_cta_btn": "Abrir Convertidor MP4 a GIF",
        "editorial_heading": "GIFs Animados Nítidos sin Degradación de Color",
        "editorial_paragraphs": [
            "A diferencia de los convertidores básicos que generan GIFs pixelados, {SITE_NAME} optimiza la paleta de color cuadro por cuadro con escalado de alta precisión.",
            "Puedes elegir exactamente el segundo de inicio, la duración del recorte, los fotogramas por segundo (FPS) y el ancho en píxeles para equilibrar nitidez y peso del archivo.",
        ],
        "steps": [
            ("Abre el Convertidor MP4 a GIF", "Haz clic en el botón superior o arrastra tu video MP4, MOV o WEBM."),
            ("Ajusta FPS y ancho en píxeles", "Recomendamos 12–15 FPS y 480 px de ancho para un GIF fluido y ligero."),
            ("Recorta el momento exacto", "Define inicio y duración en segundos para capturar solo la escena deseada."),
            ("Genera y previsualiza tu GIF", "Visualiza el GIF animado en pantalla y descárgalo al instante."),
        ],
        "faqs": [
            ("¿Por qué los GIFs de {SITE_NAME} se ven más nítidos?", "Porque calculamos una paleta de colores óptima específica para cada video antes de renderizar los fotogramas."),
            ("¿Qué parámetros recomiendan para WhatsApp o redes?", "Entre 10 y 15 FPS, ancho de 400–480 px y clips de 2 a 6 segundos para mantener un peso reducido."),
            ("¿Puedo bajar primero un video de X o Twitch y luego pasarlo a GIF?", "Sí, descarga el MP4 con nuestra barra superior y súbelo al convertidor GIF en segundos."),
        ],
        "related_paths": [
            "/convertir-video-a-mp4",
            "/convertir-mp4-a-mp3",
            "/descargar-videos-twitter-x",
            "/descargar-videos-twitch",
        ],
    },
    {
        "path": "/convertir-video-a-mp4",
        "priority": "0.85",
        "changefreq": "weekly",
        "breadcrumb": "Convertir a MP4",
        "platform": None,
        "tool": "convert",
        "target": "mp4",
        "badge_text": "MP4",
        "badge_class": "bg-dark",
        "short_label": "MOV / MKV / WEBM to MP4",
        "title": "Convertir MOV, MKV, WEBM y AVI a MP4 Gratis Online",
        "description": "Transforma videos MOV de iPhone, MKV, WEBM o AVI a MP4 universal compatible con cualquier reproductor, editor y móvil.",
        "h1": "Convertir MOV, MKV, WEBM y AVI a MP4 Universal",
        "placeholder": "Pega un enlace para bajar en MP4, o abre el convertidor de archivos",
        "tool_cta_title": "¿Necesitas convertir un archivo MOV, MKV, WEBM o AVI a MP4?",
        "tool_cta_btn": "Abrir Convertidor a MP4",
        "editorial_heading": "Convierte Cualquier Formato de Video a MP4 Compatible con Todo",
        "editorial_paragraphs": [
            "Muchos dispositivos y editores rechazan archivos WEBM, MKV o MOV de cámara. El convertidor integrado de {SITE_NAME} transforma cualquier video a MP4 estándar con audio sincronizado listo para reproducir al instante.",
            "También sirve para comprimir videos pesados eligiendo calidad Equilibrada o Rápida, o para convertir un MP4 a WEBM si necesitas menor tamaño web.",
        ],
        "steps": [
            ("Abre el convertidor de archivos", "Haz clic en el botón superior de esta página y selecciona tu archivo MOV, MKV, WEBM o AVI."),
            ("Elige MP4 universal", "Selecciona el nivel de calidad (Alta, Equilibrada o Rápida)."),
            ("Opcional: recorta el video", "Define punto de inicio y duración si quieres extraer solo un fragmento."),
            ("Inicia la conversión al instante", "Sigue el porcentaje real de progreso y guarda el nuevo MP4 compatible con todos los dispositivos."),
        ],
        "faqs": [
            ("¿Convierte grabaciones MOV de iPhone o Mac?", "Sí, convierte archivos .MOV a .MP4 estándar con perfil de color compatible con Windows, Android y editores."),
            ("¿Puedo convertir videos MKV o WEBM sin perder el audio?", "Sí, el audio se conserva y convierte automáticamente a formato estándar compatible dentro del archivo MP4."),
            ("¿También permite pasar de MP4 a WEBM?", "Sí, seleccionando WEBM en el desplegable de formato de salida."),
        ],
        "related_paths": [
            "/convertir-mp4-a-mp3",
            "/convertir-mp4-a-gif",
            "/descargar-videos-vimeo",
            "/descargar-videos-youtube",
        ],
    },
    {
        "path": "/descargar-subtitulos-youtube",
        "priority": "0.9",
        "changefreq": "weekly",
        "breadcrumb": "Subtítulos y Transcripción",
        "platform": "YouTube",
        "tool": "subtitles",
        "target": "txt",
        "badge_text": "CC",
        "badge_class": "bg-red",
        "short_label": "Subtítulos / TXT",
        "title": "Descargar Subtítulos y Transcripción de YouTube (.SRT / .TXT)",
        "description": "Extrae subtítulos originales o automáticos de YouTube en formato SRT, VTT o transcripción de texto limpio (.TXT) lista para copiar.",
        "h1": "Descargar Subtítulos y Transcripción de YouTube",
        "placeholder": "https://www.youtube.com/watch?v=... (con subtítulos)",
        "tool_cta_title": "¿Quieres extraer directamente el texto o archivo .SRT de un video?",
        "tool_cta_btn": "Abrir Extractor de Subtítulos y Transcripción",
        "editorial_heading": "Extraer Subtítulos SRT y Transcripciones Limpias en TXT",
        "editorial_paragraphs": [
            "Tanto si necesitas el archivo de subtítulos cronometrado (.SRT o .VTT) para editar video como si buscas una transcripción de texto limpio (.TXT) sin marcas de tiempo ni líneas repetidas para estudiar o resumir, {SITE_NAME} lo genera al instante.",
            "Detecta automáticamente todos los idiomas manuales y autogenerados disponibles en el video, priorizando español, inglés y portugués.",
        ],
        "steps": [
            ("Abre el extractor o pega el enlace", "Usa el botón directo de abajo o pega la URL de YouTube en la barra superior."),
            ("Detecta los idiomas disponibles", "Pulsa Detectar idiomas para listar subtítulos creados por el autor y subtítulos automáticos."),
            ("Elige TXT, SRT o VTT", "Selecciona .TXT para texto limpio legible o .SRT/.VTT para subtítulos con tiempos."),
            ("Copia o descarga al instante", "Copia toda la transcripción con un clic o descarga el archivo guardado."),
        ],
        "faqs": [
            ("¿Cuál es la diferencia entre TXT y SRT?", "TXT entrega únicamente los párrafos de texto limpio sin marcas de tiempo ni etiquetas HTML; SRT y VTT conservan los códigos de tiempo para reproductores y editores de video."),
            ("¿Elimina los duplicados típicos de los subtítulos automáticos de YouTube?", "Sí. Nuestro limpiador elimina etiquetas <c>, marcas de tiempo y líneas progresivas repetidas para darte un texto fluido."),
            ("¿Puedo extraer subtítulos en varios idiomas?", "Sí, puedes elegir cualquiera de los idiomas disponibles en el video original."),
        ],
        "related_paths": [
            "/descargar-videos-youtube",
            "/convertir-mp4-a-mp3",
            "/descargar-audio-soundcloud",
            "/",
        ],
    },
]

SEO_PAGES_BY_PATH: dict[str, dict[str, Any]] = {p["path"]: p for p in SEO_PAGES}

FEATURED_PLATFORM_PATHS = [
    "/descargar-videos-facebook",
    "/descargar-videos-instagram",
    "/descargar-videos-youtube",
    "/descargar-videos-tiktok",
]

ALL_GRID_PATHS = [
    "/descargar-videos-twitter-x",
    "/descargar-videos-dailymotion",
    "/descargar-videos-vimeo",
    "/descargar-videos-vk",
    "/descargar-videos-reddit",
    "/descargar-videos-pinterest",
    "/descargar-videos-threads",
    "/descargar-videos-twitch",
    "/descargar-audio-soundcloud",
    "/convertir-video-a-mp4",
    "/convertir-mp4-a-mp3",
    "/convertir-mp4-a-gif",
    "/descargar-subtitulos-youtube",
]


def _infer_affiliate_category(page: dict[str, Any]) -> str:
    explicit = page.get("affiliate_category")
    if explicit:
        return str(explicit)
    path = page.get("path", "")
    if "subtitulos" in path or "transcribir" in path:
        return "subtitles_ai"
    if "mp3" in path or "soundcloud" in path or "audio" in path or "wav" in path or "m4a" in path:
        return "audio_music"
    return "video_creator"


def get_all_pages() -> list[dict[str, Any]]:
    """Return all 18 core pages plus dynamic Fábrica SEO pages from SQLite."""
    dynamic = get_dynamic_factory_pages()
    seen = {p["path"] for p in SEO_PAGES}
    merged = list(SEO_PAGES)
    for dp in dynamic:
        if dp["path"] not in seen:
            merged.append(dp)
            seen.add(dp["path"])
    return merged


def get_page_by_path(path: str) -> dict[str, Any] | None:
    """Resolve a page by exact URL path across core and dynamic Fábrica pages."""
    norm = "/" if not path or path == "/" else f"/{path.strip('/')}"
    if norm in SEO_PAGES_BY_PATH:
        return SEO_PAGES_BY_PATH[norm]
    for dp in get_dynamic_factory_pages():
        if dp["path"] == norm:
            return dp
    return None


def render_page_context(page: dict[str, Any], origin: str) -> dict[str, Any]:
    """Return brand-interpolated copy, related links, and monetization config for Jinja2 SSR."""
    rendered: dict[str, Any] = dict(page)
    for key in ("title", "description", "h1", "placeholder", "editorial_heading", "tool_cta_title", "tool_cta_btn"):
        if key in rendered and isinstance(rendered[key], str):
            rendered[key] = _apply_brand(rendered[key], SITE_NAME)

    rendered["editorial_paragraphs"] = [
        _apply_brand(p, SITE_NAME) for p in page.get("editorial_paragraphs", [])
    ]
    rendered["steps"] = [
        (_apply_brand(t, SITE_NAME), _apply_brand(d, SITE_NAME))
        for t, d in page.get("steps", [])
    ]
    rendered["faqs"] = [
        (_apply_brand(q, SITE_NAME), _apply_brand(a, SITE_NAME))
        for q, a in page.get("faqs", [])
    ]

    all_pages = get_all_pages()
    all_by_path = {p["path"]: p for p in all_pages}
    canonical_url = f"{origin}{page['path']}" if page["path"] != "/" else f"{origin}/"

    related_pages = [
        {
            **all_by_path[rp],
            "title": _apply_brand(all_by_path[rp]["title"], SITE_NAME),
        }
        for rp in page.get("related_paths", [])
        if rp in all_by_path
    ]
    featured_platforms = [SEO_PAGES_BY_PATH[p] for p in FEATURED_PLATFORM_PATHS]
    grid_items = [SEO_PAGES_BY_PATH[p] for p in ALL_GRID_PATHS]

    settings = get_settings()
    affiliates_enabled = settings.get("affiliates_enabled", "true") == "true"
    contextual_offer = (
        get_offer_for_category(_infer_affiliate_category(page))
        if affiliates_enabled
        else None
    )
    adsense_client = settings.get("adsense_client_id", "")
    adsense_enabled = (settings.get("adsense_enabled", "false") == "true") and bool(adsense_client)

    return {
        "page": rendered,
        "origin": origin,
        "canonical_url": canonical_url,
        "site_name": SITE_NAME,
        "site_badge": SITE_BADGE,
        "json_ld": build_json_ld(rendered, origin, SITE_NAME),
        "related_pages": related_pages,
        "featured_platforms": featured_platforms,
        "grid_items": grid_items,
        "contextual_offer": contextual_offer,
        "adsense": {
            "enabled": adsense_enabled,
            "client_id": adsense_client,
            "slot_top": settings.get("adsense_slot_top", ""),
            "slot_bottom": settings.get("adsense_slot_bottom", ""),
        },
        "ga4_measurement_id": settings.get("ga4_measurement_id", ""),
        "gsc_verification_code": settings.get("gsc_verification_code", ""),
        "anti_adblock_enabled": settings.get("anti_adblock_enabled", "true") == "true",
        "total_pages_count": len(all_pages),
    }


def build_json_ld(page: dict[str, Any], origin: str, site_name: str) -> str:
    """Build valid Schema.org JSON-LD @graph from verified, visible page data only."""
    path = page["path"]
    canonical_url = f"{origin}{path}" if path != "/" else f"{origin}/"

    graph: list[dict[str, Any]] = [
        {
            "@type": "Organization",
            "@id": f"{origin}/#organization",
            "name": site_name,
            "url": f"{origin}/",
            "logo": {
                "@type": "ImageObject",
                "url": f"{origin}/static/favicon.svg",
            },
        },
        {
            "@type": "WebSite",
            "@id": f"{origin}/#website",
            "url": f"{origin}/",
            "name": site_name,
            "inLanguage": "es",
            "publisher": {"@id": f"{origin}/#organization"},
        },
        {
            "@type": "WebApplication",
            "@id": f"{canonical_url}#app",
            "name": page["h1"],
            "url": canonical_url,
            "description": page["description"],
            "applicationCategory": "MultimediaApplication",
            "operatingSystem": "Windows, macOS, Linux, Android, iOS",
            "browserRequirements": "Requiere un navegador web moderno con JavaScript",
            "inLanguage": "es",
            "offers": {
                "@type": "Offer",
                "price": "0",
                "priceCurrency": "USD",
            },
            "featureList": [
                "Descarga de videos públicos en MP4 HD, Full HD y 4K",
                "Extracción de audio en MP3, M4A y WAV",
                "Convertidor integrado de video y audio (MP4, MP3, GIF, WEBM)",
                "Descarga de subtítulos SRT, VTT y transcripción TXT",
            ],
            "provider": {"@id": f"{origin}/#organization"},
        },
    ]

    if path != "/":
        graph.append(
            {
                "@type": "BreadcrumbList",
                "@id": f"{canonical_url}#breadcrumb",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Inicio",
                        "item": f"{origin}/",
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": page["breadcrumb"],
                        "item": canonical_url,
                    },
                ],
            }
        )

    steps = page.get("steps") or []
    if steps:
        graph.append(
            {
                "@type": "HowTo",
                "@id": f"{canonical_url}#howto",
                "name": f"Cómo usar {site_name}: {page['breadcrumb']}",
                "description": page["description"],
                "inLanguage": "es",
                "step": [
                    {
                        "@type": "HowToStep",
                        "position": idx,
                        "name": step_title,
                        "text": step_desc,
                    }
                    for idx, (step_title, step_desc) in enumerate(steps, start=1)
                ],
            }
        )

    faqs = page.get("faqs") or []
    if faqs:
        graph.append(
            {
                "@type": "FAQPage",
                "@id": f"{canonical_url}#faq",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": q,
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": a,
                        },
                    }
                    for q, a in faqs
                ],
            }
        )

    payload = {
        "@context": "https://schema.org",
        "@graph": graph,
    }
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
