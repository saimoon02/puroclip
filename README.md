# PuroClip (puroclip.com) — Descargador y Convertidor Local de Videos

Aplicación web **100% local y sin publicidad**, inspirada en la interfaz limpia y directa de SaveFrom en español, impulsada por **FastAPI**, **yt-dlp** y **FFmpeg**.

## Características principales

- **Descargas desde redes sociales y más de 1,700 sitios públicos:** YouTube (incluidos Shorts y listas), TikTok, Instagram, Facebook, X (Twitter), Reddit, Vimeo, Dailymotion, Pinterest, VK, Twitch, SoundCloud y Threads.
- **Selección de calidad sin complicaciones:** Presets directos en MP4 (360p, 480p, 720p HD, 1080p Full HD, 2K, 4K) y extracción de audio (MP3 320/192 kbps, M4A, WAV), además de tabla técnica completa (*Más formatos*).
- **Convertidor local FFmpeg integrado:** Arrastra archivos MP4, MOV, MKV, WEBM, AVI o audio para convertirlos a MP3, MP4, GIF animado (con FPS, ancho y recorte opcional), WEBM, M4A o WAV.
- **Extractor de subtítulos y transcripciones:** Descarga subtítulos en `.SRT`, `.VTT` o transcripción limpia en `.TXT` con copia directa al portapapeles.
- **Gestor local de descargas:** Reproduce tus archivos dentro de la propia web, descárgalos desde el navegador, ábrelos en el Explorador de Windows o elimínalos.

## Cómo iniciar la aplicación

### Opción 1: Doble clic en Windows
Haz doble clic sobre `iniciar_app.bat` (o ejecuta `iniciar_app.ps1`). Se abrirá automáticamente `http://127.0.0.1:8000` en tu navegador.

### Opción 2: Desde terminal
```powershell
python run.py --open
```

## Carpeta de descargas
Todos los archivos descargados y convertidos se guardan en:
```
d:\Descarga de Videos\downloads\
```

## Actualizar el motor de descarga
Si alguna red social cambia su formato y falla una descarga, actualiza `yt-dlp` ejecutando:
```powershell
pip install -U yt-dlp
```

## Despliegue SEO con dominio y marca propia
La aplicación incluye 18 páginas SSR optimizadas (`/`, `/descargar-videos-youtube`, `/descargar-videos-tiktok`, `/convertir-mp4-a-mp3`, etc.), `sitemap.xml`, `robots.txt`, Open Graph y Schema.org JSON-LD.

Para publicar con tu propio dominio y marca comercial, define estas variables de entorno (o en un archivo `.env`):
```env
SITE_NAME=PuroClip
SITE_BADGE=HD
SITE_URL=https://puroclip.com
```

## Despliegue en producción con Coolify / Docker
El repositorio incluye [Dockerfile](Dockerfile), [.dockerignore](.dockerignore) y [docker-compose.yml](docker-compose.yml) listos para desplegar en Coolify (en tu VPS con `ffmpeg` y `nodejs` incluidos):

1. Sube este proyecto a un repositorio Git o despliégalo en Coolify usando **Dockerfile** (puerto expuesto `8000`).
2. Configura las variables de entorno en Coolify:
   - `SITE_NAME=PuroClip`
   - `SITE_BADGE=HD`
   - `SITE_URL=https://puroclip.com`
   - `ADMIN_TOKEN=<clave_secreta_larga>` *(obligatorio en producción para proteger `/panel` y `/api/admin/*`)*
3. Añade volumen persistente en `/app/data` (para conservar las métricas de `puroclip.db`, tus páginas de la Fábrica SEO y tus configuraciones).
4. Asigna el dominio `https://puroclip.com` en Coolify y apunta los registros `A` (`@` y `www`) a la IP de tu VPS (`2.25.66.132`).

## Nota de uso
PuroClip funciona únicamente con contenido público sin cifrado DRM y sin evasión de controles de acceso.
