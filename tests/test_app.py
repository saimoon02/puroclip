"""Automated unit and integration tests for SaveLocal."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import DOWNLOADS_DIR, get_ffmpeg_path
from app.main import app
from app.media_engine import clean_vtt_to_text, curate_formats
from app.security import sanitize_filename
from app.seo_config import SEO_PAGES


class SaveLocalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.__exit__(None, None, None)

    def test_health_endpoint(self) -> None:
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "ok")
        self.assertTrue(data["ffmpeg_available"])
        self.assertGreater(data["extractors_count"], 1000)

    def test_ssrf_blocked_everywhere(self) -> None:
        bad_urls = [
            "http://127.0.0.1/",
            "http://localhost:8000/",
            "http://169.254.169.254/latest/meta-data/",
            "file:///C:/Windows/win.ini",
            "ftp://example.com/video.mp4",
        ]
        for bad in bad_urls:
            r1 = self.client.post("/api/analyze", json={"url": bad})
            self.assertEqual(r1.status_code, 400, f"/api/analyze allowed {bad}")

            r2 = self.client.post("/api/download", json={"url": bad, "preset_id": "best_mp4"})
            self.assertEqual(r2.status_code, 400, f"/api/download allowed {bad}")

            r3 = self.client.get("/api/thumbnail", params={"url": bad})
            self.assertEqual(r3.status_code, 400, f"/api/thumbnail allowed {bad}")

    def test_path_traversal_blocked(self) -> None:
        r_get = self.client.get("/api/downloads/..%2Fapp%2Fmain.py")
        self.assertIn(r_get.status_code, (400, 404))

        r_del = self.client.delete("/api/downloads/..%2Frun.py")
        self.assertIn(r_del.status_code, (400, 404, 405))

    def test_sanitize_filename_edge_cases(self) -> None:
        self.assertEqual(sanitize_filename('Video: "Prueba" <1>?.'), "Video Prueba 1")
        self.assertEqual(sanitize_filename("CON"), "CON_archivo")
        self.assertEqual(sanitize_filename("Canción española ñáéíóú... "), "Canción española ñáéíóú")
        long_name = "a" * 200
        self.assertLessEqual(len(sanitize_filename(long_name)), 100)

    def test_clean_vtt_to_text(self) -> None:
        sample_vtt = (
            "WEBVTT\n"
            "Kind: captions\n"
            "Language: es\n\n"
            "00:00:01.000 --> 00:00:03.000\n"
            "<c>Hola</c> mundo\n\n"
            "00:00:03.000 --> 00:00:05.000\n"
            "<c>Hola</c> mundo increíble\n\n"
            "00:00:05.000 --> 00:00:07.000\n"
            "Segunda línea &amp; fin\n"
        )
        cleaned = clean_vtt_to_text(sample_vtt)
        self.assertEqual(cleaned, "Hola mundo increíble\nSegunda línea & fin")

    def test_curate_formats_horizontal_and_vertical(self) -> None:
        horizontal = {
            "formats": [
                {"format_id": "137", "ext": "mp4", "width": 1920, "height": 1080, "vcodec": "avc1", "acodec": "none", "filesize": 10_000_000},
                {"format_id": "136", "ext": "mp4", "width": 1280, "height": 720, "vcodec": "avc1", "acodec": "none", "filesize": 5_000_000},
                {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "mp4a", "filesize": 1_000_000},
            ]
        }
        presets_h, raw_h = curate_formats(horizontal)
        ids_h = [p["id"] for p in presets_h]
        self.assertIn("mp4_1080", ids_h)
        self.assertIn("mp4_720", ids_h)
        self.assertIn("mp3_320", ids_h)
        self.assertEqual(len(raw_h), 3)

        vertical = {
            "formats": [
                {"format_id": "v1", "ext": "mp4", "width": 720, "height": 1280, "vcodec": "h264", "acodec": "aac", "filesize": 3_000_000},
            ]
        }
        presets_v, _ = curate_formats(vertical)
        ids_v = [p["id"] for p in presets_v]
        self.assertIn("mp4_720", ids_v)

    def test_real_ffmpeg_convert_mp3_and_gif_end_to_end(self) -> None:
        ffmpeg_bin = get_ffmpeg_path()
        self.assertIsNotNone(ffmpeg_bin)

        with tempfile.TemporaryDirectory() as tmpdir:
            src_mp4 = Path(tmpdir) / "sample_test_clip.mp4"
            proc = subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc=duration=1:size=320x240:rate=15",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=1",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    str(src_mp4),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(proc.returncode, 0)

            created_files: list[str] = []
            try:
                for target in ("mp3", "gif"):
                    with src_mp4.open("rb") as fh:
                        res = self.client.post(
                            "/api/convert",
                            files={"file": ("sample_test_clip.mp4", fh, "video/mp4")},
                            data={"target_format": target, "quality": "medium", "gif_fps": "10", "gif_width": "240"},
                        )
                    self.assertEqual(res.status_code, 202, res.text)
                    task_id = res.json()["task_id"]

                    final_task = None
                    for _ in range(60):
                        t_res = self.client.get(f"/api/tasks/{task_id}")
                        self.assertEqual(t_res.status_code, 200)
                        final_task = t_res.json()
                        if final_task["status"] in {"completed", "error", "cancelled"}:
                            break
                        time.sleep(0.25)

                    self.assertIsNotNone(final_task)
                    self.assertEqual(final_task["status"], "completed", f"Failed convert {target}: {final_task}")
                    fname = final_task["filename"]
                    self.assertTrue(fname.endswith(f".{target}"))
                    created_files.append(fname)

                    ls_res = self.client.get("/api/downloads")
                    self.assertEqual(ls_res.status_code, 200)
                    listed = {item["filename"]: item for item in ls_res.json()["files"]}
                    self.assertIn(fname, listed)
                    self.assertGreater(listed[fname]["size"], 0)

                    dl_res = self.client.get(f"/api/downloads/{fname}")
                    self.assertEqual(dl_res.status_code, 200)
                    self.assertGreater(len(dl_res.content), 0)

                    with TestClient(app) as other_client:
                        self.assertEqual(other_client.get(f"/api/downloads/{fname}").status_code, 404)
                        self.assertEqual(other_client.delete(f"/api/downloads/{fname}").status_code, 404)
                        self.assertEqual(other_client.get(f"/api/tasks/{task_id}").status_code, 404)
                        other_names = [f["filename"] for f in other_client.get("/api/downloads").json()["files"]]
                        self.assertNotIn(fname, other_names)
            finally:
                for fname in created_files:
                    self.client.delete(f"/api/downloads/{fname}")

    def test_all_18_seo_pages_render_valid_metadata_and_jsonld(self) -> None:
        self.assertEqual(len(SEO_PAGES), 18)
        seen_titles: set[str] = set()
        seen_descs: set[str] = set()

        for page in SEO_PAGES:
            path = page["path"]
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, f"Failed GET {path}")
            html = res.text

            title_match = re.search(r"<title>(.*?)</title>", html, re.DOTALL)
            self.assertIsNotNone(title_match, f"Missing <title> on {path}")
            title_val = title_match.group(1).strip()
            self.assertNotIn(title_val, seen_titles, f"Duplicate title on {path}")
            seen_titles.add(title_val)

            desc_match = re.search(r'<meta name="description" content="([^"]+)"', html)
            self.assertIsNotNone(desc_match, f"Missing description on {path}")
            desc_val = desc_match.group(1).strip()
            self.assertNotIn(desc_val, seen_descs, f"Duplicate description on {path}")
            seen_descs.add(desc_val)

            self.assertIn('<link rel="canonical"', html)
            self.assertIn('property="og:image"', html)
            self.assertNotIn("{SITE_NAME}", html)

            lower_html = html.lower()
            for forbidden in ("yt-dlp", "ffmpeg", "motor local", "cuadro verde", "abrir carpeta", "href=\"/panel\""):
                self.assertNotIn(forbidden, lower_html, f"Internal disclosure {forbidden!r} leaked on {path}")

            ld_match = re.search(
                r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL
            )
            self.assertIsNotNone(ld_match, f"Missing JSON-LD on {path}")
            ld_data = json.loads(ld_match.group(1).replace("<\\/", "</"))
            types = {node.get("@type") for node in ld_data.get("@graph", [])}
            self.assertIn("Organization", types)
            self.assertIn("WebSite", types)
            self.assertIn("WebApplication", types)
            self.assertIn("HowTo", types)
            self.assertIn("FAQPage", types)
            if path != "/":
                self.assertIn("BreadcrumbList", types)
            else:
                self.assertNotIn("BreadcrumbList", types)

    def test_legal_pages_and_security_headers(self) -> None:
        home = self.client.get("/")
        self.assertEqual(home.headers.get("x-frame-options"), "SAMEORIGIN")
        self.assertIn("geolocation=()", home.headers.get("permissions-policy", ""))
        self.assertIn("Comparativa rápida de formatos", home.text)

        for path in ("/privacidad", "/terminos", "/dmca", "/contacto"):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, f"Legal page failed: {path}")
            self.assertIn('<link rel="canonical"', res.text)
            self.assertIn("BreadcrumbList", res.text)
            for forbidden in ("yt-dlp", "ffmpeg", "motor local", "cuadro verde"):
                self.assertNotIn(forbidden, res.text.lower())

        sm = self.client.get("/sitemap.xml")
        for path in ("/privacidad", "/terminos", "/dmca", "/contacto"):
            self.assertIn(f"https://puroclip.com{path}", sm.text)

    def test_robots_sitemap_manifest_and_assets(self) -> None:
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("<title>PuroClip — Descargar Videos Gratis de Redes Sociales</title>", home.text)
        self.assertIn('<link rel="canonical" href="https://puroclip.com/" />', home.text)

        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        self.assertIn("Disallow: /api/", robots.text)
        self.assertIn("Sitemap: https://puroclip.com/sitemap.xml", robots.text)

        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        self.assertIn("application/xml", sitemap.headers["content-type"])
        root = ET.fromstring(sitemap.text)
        locs = [el.text for el in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertGreaterEqual(len(locs), 30)
        self.assertIn("https://puroclip.com/", locs)
        self.assertIn("https://puroclip.com/descargar-videos-tiktok", locs)
        self.assertIn("https://puroclip.com/descargar-youtube-mp3-320kbps", locs)

        manifest = self.client.get("/manifest.webmanifest")
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(manifest.json()["lang"], "es")
        self.assertEqual(manifest.json()["short_name"], "PuroClip")

        fav = self.client.get("/static/favicon.svg")
        self.assertEqual(fav.status_code, 200)

        og = self.client.get("/static/og-cover.png")
        self.assertEqual(og.status_code, 200)
        self.assertTrue(og.headers["content-type"].startswith("image/png"))

    def test_api_noindex_and_custom_404(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.headers.get("x-robots-tag"), "noindex, nofollow")

        not_found_html = self.client.get("/ruta-que-no-existe")
        self.assertEqual(not_found_html.status_code, 404)
        self.assertIn("noindex", not_found_html.text)
        self.assertIn("404", not_found_html.text)

        not_found_api = self.client.get("/api/tasks/inexistente")
        self.assertEqual(not_found_api.status_code, 404)
        self.assertEqual(not_found_api.json()["detail"], "Tarea no encontrada.")

    def test_panel_overview_and_noindex(self) -> None:
        panel = self.client.get("/panel")
        self.assertEqual(panel.status_code, 200)
        self.assertEqual(panel.headers.get("x-robots-tag"), "noindex, nofollow")
        self.assertIn("Mi panel", panel.text)

        ov = self.client.get("/api/admin/overview")
        self.assertEqual(ov.status_code, 200)
        self.assertEqual(ov.headers.get("x-robots-tag"), "noindex, nofollow")
        data = ov.json()
        self.assertGreaterEqual(data["total_pages_count"], 30)
        self.assertIn("revenue", data)
        self.assertIn("target_simulation", data["revenue"])
        self.assertGreater(data["revenue"]["target_simulation"]["visits_per_day_needed"], 0)

    def test_factory_run_live_page_and_cleanup(self) -> None:
        run_res = self.client.post(
            "/api/admin/factory/run",
            json={"count": 3, "cluster": "paises", "notify_indexnow": False},
        )
        self.assertEqual(run_res.status_code, 200, run_res.text)
        created_paths = run_res.json()["created_paths"]
        self.assertEqual(len(created_paths), 3)

        try:
            for p in created_paths:
                page_res = self.client.get(p)
                self.assertEqual(page_res.status_code, 200, f"Dynamic page {p} failed")
                self.assertIn("application/ld+json", page_res.text)
                self.assertNotIn("{SITE_NAME}", page_res.text)

            sm = self.client.get("/sitemap.xml")
            for p in created_paths:
                self.assertIn(f"https://puroclip.com{p}", sm.text)
        finally:
            for p in created_paths:
                del_res = self.client.delete("/api/admin/factory/page", params={"path": p})
                self.assertEqual(del_res.status_code, 200)

    def test_affiliate_redirect_and_indexnow_and_settings_validation(self) -> None:
        bad_go = self.client.get("/go/no-existe", follow_redirects=False)
        self.assertEqual(bad_go.status_code, 404)

        ok_go = self.client.get("/go/opusclip?from=/descargar-videos-youtube", follow_redirects=False)
        self.assertEqual(ok_go.status_code, 302)
        self.assertEqual(ok_go.headers.get("location"), "https://www.opus.pro/")

        ov = self.client.get("/api/admin/overview").json()
        key = ov["settings"]["indexnow_key"]
        key_res = self.client.get(f"/{key}.txt")
        self.assertEqual(key_res.status_code, 200)
        self.assertEqual(key_res.text, key)

        bad_cfg = self.client.post(
            "/api/admin/settings",
            json={"ga4_measurement_id": "<script>alert(1)</script>"},
        )
        self.assertEqual(bad_cfg.status_code, 400)

        try:
            ok_cfg = self.client.post(
                "/api/admin/settings",
                json={"ga4_measurement_id": "G-TEST12345", "gsc_verification_code": "abc123_verify"},
            )
            self.assertEqual(ok_cfg.status_code, 200)
            home = self.client.get("/")
            self.assertIn("G-TEST12345", home.text)
            self.assertIn('content="abc123_verify"', home.text)
        finally:
            self.client.post(
                "/api/admin/settings",
                json={"ga4_measurement_id": "", "gsc_verification_code": ""},
            )

    def test_admin_token_login_cookie_flow(self) -> None:
        with patch.dict(os.environ, {"ADMIN_TOKEN": "test-secret-token-123"}):
            with TestClient(app) as auth_client:
                unauth_api = auth_client.get("/api/admin/overview")
                self.assertEqual(unauth_api.status_code, 401)

                login_page = auth_client.get("/panel")
                self.assertEqual(login_page.status_code, 200)
                self.assertEqual(login_page.headers.get("x-robots-tag"), "noindex, nofollow")
                self.assertIn('action="/panel/login"', login_page.text)

                bad_login = auth_client.post(
                    "/panel/login",
                    data={"token": "wrong-token"},
                    follow_redirects=False,
                )
                self.assertEqual(bad_login.status_code, 401)

                ok_login = auth_client.post(
                    "/panel/login",
                    data={"token": "test-secret-token-123"},
                    follow_redirects=False,
                )
                self.assertEqual(ok_login.status_code, 303)
                self.assertEqual(ok_login.headers.get("location"), "/panel")
                self.assertIn("admin_token=test-secret-token-123", ok_login.headers.get("set-cookie", ""))

                authed_panel = auth_client.get("/panel")
                self.assertEqual(authed_panel.status_code, 200)
                self.assertIn("Mi panel", authed_panel.text)
                self.assertIn("Cerrar sesión", authed_panel.text)

                authed_api = auth_client.get("/api/admin/overview")
                self.assertEqual(authed_api.status_code, 200)

                logout_res = auth_client.post("/panel/logout", follow_redirects=False)
                self.assertEqual(logout_res.status_code, 303)
                self.assertEqual(logout_res.headers.get("location"), "/panel")

                after_logout_api = auth_client.get("/api/admin/overview")
                self.assertEqual(after_logout_api.status_code, 401)

    def test_geo_block_vpn_guard_and_settings_roundtrip(self) -> None:
        from unittest.mock import AsyncMock

        # 1. HTML SEO pages MUST remain indexable even from US IPs (Googlebot safety)
        us_home = self.client.get("/", headers={"CF-IPCountry": "US"})
        self.assertEqual(us_home.status_code, 200)
        self.assertIn('data-anti-adblock="1"', us_home.text)
        self.assertIn('id="adblock-modal"', us_home.text)

        # 2. Tool endpoints block US (451) and Tor (403)
        us_api = self.client.post(
            "/api/analyze",
            json={"url": "https://example.com/video.mp4"},
            headers={"CF-IPCountry": "US"},
        )
        self.assertEqual(us_api.status_code, 451)
        self.assertIn("región", us_api.json()["detail"])

        tor_api = self.client.post(
            "/api/analyze",
            json={"url": "https://example.com/video.mp4"},
            headers={"CF-IPCountry": "T1"},
        )
        self.assertEqual(tor_api.status_code, 403)
        self.assertIn("VPN", tor_api.json()["detail"])

        # 3. Public VPN IP triggers proxycheck once and hits SQLite cache on 2nd call
        from app.analytics_db import _connect

        test_vpn_ip = "8.8.4.4"
        with _connect() as conn:
            conn.execute("DELETE FROM ip_reputation_cache WHERE ip = ?", (test_vpn_ip,))
            conn.commit()

        mock_check = AsyncMock(return_value={"country": "DE", "is_vpn": True, "provider": "TestVPN"})
        try:
            with patch("app.access_guard._query_proxycheck", mock_check):
                vpn_1 = self.client.post(
                    "/api/analyze",
                    json={"url": "https://example.com/video.mp4"},
                    headers={"CF-Connecting-IP": test_vpn_ip},
                )
                vpn_2 = self.client.post(
                    "/api/analyze",
                    json={"url": "https://example.com/video.mp4"},
                    headers={"CF-Connecting-IP": test_vpn_ip},
                )
            self.assertEqual(vpn_1.status_code, 403)
            self.assertEqual(vpn_2.status_code, 403)
            self.assertEqual(mock_check.await_count, 1)
        finally:
            with _connect() as conn:
                conn.execute("DELETE FROM ip_reputation_cache WHERE ip = ?", (test_vpn_ip,))
                conn.commit()

        # 4. Settings validation & toggle roundtrip
        bad_c = self.client.post("/api/admin/settings", json={"blocked_countries": "USA123"})
        self.assertEqual(bad_c.status_code, 400)

        try:
            ok = self.client.post(
                "/api/admin/settings",
                json={
                    "block_us_enabled": False,
                    "block_vpn_enabled": False,
                    "anti_adblock_enabled": False,
                    "blocked_countries": "US,CA",
                },
            )
            self.assertEqual(ok.status_code, 200)
            off_home = self.client.get("/")
            self.assertIn('data-anti-adblock="0"', off_home.text)
        finally:
            self.client.post(
                "/api/admin/settings",
                json={
                    "block_us_enabled": True,
                    "block_vpn_enabled": True,
                    "anti_adblock_enabled": True,
                    "blocked_countries": "US",
                },
            )

    def test_removed_legacy_artifacts_and_desktop_endpoints(self) -> None:
        # Stale SaveLocal static/index.html must not exist
        stale = self.client.get("/static/index.html")
        self.assertEqual(stale.status_code, 404)

        # Unauthenticated desktop explorer endpoints must not exist
        open_res = self.client.post("/api/downloads/open-folder")
        self.assertIn(open_res.status_code, (404, 405))

        reveal_res = self.client.post("/api/downloads/test.mp4/reveal")
        self.assertIn(reveal_res.status_code, (404, 405))


if __name__ == "__main__":
    unittest.main()
