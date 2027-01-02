"""Uji artefak deploy (Fase 9): unit systemd, timer, nginx, contoh env."""

from __future__ import annotations

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEPLOY = REPO_ROOT / "deploy"


class DeployArtifactsTests(unittest.TestCase):
    def test_semua_berkas_wajib_ada(self) -> None:
        for name in (
            "PANDUAN-DEPLOY.md",
            "README.md",
            "server.env.example",
            "ocr-arsip-server.service",
            "ocr-arsip-worker.service",
            "ocr-arsip-worker.timer",
            "ocr-arsip-backup.service",
            "ocr-arsip-backup.timer",
            "nginx-ocr-arsip.conf",
        ):
            self.assertTrue((DEPLOY / name).exists(), f"berkas hilang: {name}")

    def test_env_contoh_tidak_memuat_rahasia_sebenarnya(self) -> None:
        text = (DEPLOY / "server.env.example").read_text(encoding="utf-8")
        self.assertIn("GANTI_SANDI", text)
        self.assertIn("GANTI_DENGAN_KUNCI", text)
        self.assertNotIn("OCR_ARSIP_SERVER_COOKIE_SECURE=0\n", text)

    def test_unit_systemd_mengunci_hak_istimewa(self) -> None:
        unit = (DEPLOY / "ocr-arsip-server.service").read_text(encoding="utf-8")
        self.assertIn("User=ocr-arsip", unit)
        self.assertIn("NoNewPrivileges=true", unit)
        self.assertIn("ProtectSystem=strict", unit)
        self.assertIn("EnvironmentFile=/etc/ocr-arsip/server.env", unit)
        self.assertIn("--proxy-headers", unit)

    def test_unit_mendengarkan_loopback_saja(self) -> None:
        unit = (DEPLOY / "ocr-arsip-server.service").read_text(encoding="utf-8")
        self.assertIn("${OCR_ARSIP_SERVER_HOST}", unit)
        self.assertIn(
            "127.0.0.1", (DEPLOY / "server.env.example").read_text(encoding="utf-8")
        )

    def test_timer_backup_dan_worker_aktif(self) -> None:
        backup_timer = (DEPLOY / "ocr-arsip-backup.timer").read_text(encoding="utf-8")
        worker_timer = (DEPLOY / "ocr-arsip-worker.timer").read_text(encoding="utf-8")
        self.assertIn("OnCalendar=*-*-* 02:30:00", backup_timer)
        self.assertIn("Persistent=true", backup_timer)
        self.assertIn("OnUnitActiveSec=2min", worker_timer)

    def test_nginx_tanpa_cors_dan_membatasi_ukuran_unggah(self) -> None:
        conf = (DEPLOY / "nginx-ocr-arsip.conf").read_text(encoding="utf-8")
        self.assertIn("client_max_body_size 21m", conf)
        self.assertIn("proxy_pass http://127.0.0.1:8000", conf)
        self.assertNotIn("Access-Control-Allow-Origin: *", conf)
        self.assertIn("X-Content-Type-Options", conf)

    def test_panduan_menyebut_uji_restore_wajib(self) -> None:
        readme = (DEPLOY / "README.md").read_text(encoding="utf-8")
        self.assertIn("Uji restore berkala", readme)
        self.assertIn("BELUM TERVERIFIKASI", readme)


if __name__ == "__main__":
    unittest.main()
