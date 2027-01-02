"""Uji peran tombol (token desain) dan validasi field wajib TU/Sekre.

Dua aturan dijaga di sini:

1. Warna tombol mengikuti peta aksi -> role dari ``design/tokens.json``:
   Simpan=primary, Kirim/Tambah=success, Batalkan/Reset/Bersihkan=warning,
   Hapus=danger, Salin/Unduh=secondary, Kembali=ghost. Tombol disabled harus
   terlihat berbeda (QSS ``:disabled`` dengan token disabled).
2. Validasi field wajib tinggal di ``core.field_rules`` (dipakai UI & service),
   field manual KK 2027 tidak wajib, dan layar review menandai field kosong
   serta memblokir simpan.
"""

from __future__ import annotations

import os
import unittest
from typing import Any, Dict
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from PySide6.QtWidgets import QApplication  # noqa: E402

from core.field_rules import (  # noqa: E402
    REQUIRED_FIELD_SPECS,
    validate_required_fields,
    validate_sekre_payload,
    validate_tu_payload,
)
from ui.button_roles import (  # noqa: E402
    ALLOWED_ROLES,
    ROLE_TOKENS,
    button_role,
    role_problems,
)
from ui.theme import build_stylesheet  # noqa: E402


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


SEKRE_OK: Dict[str, Any] = {
    "tanggal_agenda": "2026-05-04",
    "tanggal_surat": "2026-05-02",
    "asal_surat": "Direktur Umum",
    "nomor_surat": "12/TU.02.01/V/2026",
    "hal": "Undangan rapat",
    "jenis_surat": "Surat",
    "sifat": "Biasa",
    "kategori": "Intern",
    "kode_klasifikasi": "TU.02.01",
}

TU_ITEM_OK: Dict[str, Any] = {
    "tanggal_iso": "2026-01-02",
    "dari": "Kantor A",
    "kepada": "Kantor B",
    "nomor_dokumen": "ND-1",
    "perihal": "Tes",
    "jenis_dokumen": "NOTA_DINAS",
    "uraian_informasi": "Uraian tes",
}


class ButtonRoleTokenTests(unittest.TestCase):
    def test_role_map_follows_design_tokens(self) -> None:
        expected = {
            "simpan": "primary",
            "kirim": "success",
            "tambah": "success",
            "batalkan": "warning",
            "reset": "warning",
            "bersihkan": "warning",
            "hapus": "danger",
            "salin": "secondary",
            "unduh": "secondary",
            "kembali": "ghost",
        }
        for action, role in expected.items():
            self.assertEqual(button_role(action), role, action)
            self.assertIn(role, ALLOWED_ROLES)
        # Peta dibaca dari token bila tersedia.
        if ROLE_TOKENS:
            self.assertEqual(
                {key: button_role(key) for key in ROLE_TOKENS},
                {key: value for key, value in ROLE_TOKENS.items()},
            )

    def test_every_role_has_stylesheet_block(self) -> None:
        _app()
        css = build_stylesheet("light")
        for role in ALLOWED_ROLES:
            self.assertIn(f'QPushButton[role="{role}"]', css, role)
        # Keadaan disabled harus terlihat berbeda dari normal.
        self.assertIn("QPushButton:disabled", css)
        self.assertIn('QPushButton[role="ghost"]:disabled', css)
        self.assertIn('QPushButton[role="secondary"]:disabled', css)
        dark = build_stylesheet("dark")
        self.assertIn("QPushButton:disabled", dark)

    def test_review_buttons_use_expected_roles(self) -> None:
        _app()
        from ui.pages.sekre.review_tab import SekreReviewTab
        from ui.pages.tu.review_tab import TuReviewTab

        sekre = SekreReviewTab()
        self.addCleanup(sekre.deleteLater)
        self.assertEqual(sekre.save_btn.property("role"), "primary")
        self.assertEqual(sekre.send_sheets_btn.property("role"), "success")
        self.assertEqual(sekre.add_item_btn.property("role"), "success")
        self.assertEqual(sekre.remove_item_btn.property("role"), "danger")
        self.assertEqual(sekre.copy_kk_btn.property("role"), "secondary")
        self.assertEqual(sekre.copy_dib_btn.property("role"), "secondary")
        self.assertEqual(sekre.back_btn.property("role"), "ghost")

        tu = TuReviewTab()
        self.addCleanup(tu.deleteLater)
        self.assertEqual(tu.save_btn.property("role"), "primary")
        self.assertEqual(tu.add_item_btn.property("role"), "success")
        self.assertEqual(tu.remove_item_btn.property("role"), "danger")
        self.assertEqual(tu.back_btn.property("role"), "ghost")

    def test_pages_and_dialogs_have_no_role_mismatch(self) -> None:
        _app()
        from ui.pages.sekre.data_tab import SekreDataTab
        from ui.pages.sekre.review_tab import SekreReviewTab
        from ui.pages.tu.review_tab import TuReviewTab

        for widget in (SekreReviewTab(), TuReviewTab(), SekreDataTab()):
            self.addCleanup(widget.deleteLater)
            self.assertEqual(role_problems(widget), [], type(widget).__name__)


class FieldRuleTests(unittest.TestCase):
    def test_empty_and_whitespace_are_required(self) -> None:
        problems = validate_required_fields({"nomor_surat": "   "})
        self.assertIn("nomor_surat", problems)
        self.assertNotIn("sifat", validate_required_fields({"sifat": "Biasa"}))

    def test_sekre_payload_accepts_complete_data(self) -> None:
        problems = validate_sekre_payload(
            {"common": dict(SEKRE_OK), "items": [{"uraian": "Uraian"}]}
        )
        self.assertEqual(problems, {})

    def test_sekre_payload_reports_header_and_item_fields(self) -> None:
        bad = dict(SEKRE_OK, nomor_surat="", hal="")
        problems = validate_sekre_payload(
            {"common": bad, "items": [{"uraian": "", "tanggal_surat": ""}]}
        )
        self.assertIn("nomor_surat", problems)
        self.assertIn("perihal", problems)
        self.assertIn("item:0:uraian_informasi", problems)
        self.assertEqual(len(problems), 3)

    def test_sekre_payload_flags_missing_items(self) -> None:
        problems = validate_sekre_payload({"common": dict(SEKRE_OK), "items": []})
        self.assertIn("items", problems)

    def test_manual_kk_2027_fields_are_never_required(self) -> None:
        problems = validate_sekre_payload(
            {
                "common": {**SEKRE_OK, "year_fields": {"tujuan": "", "status": ""}},
                "items": [{"uraian": "Uraian"}],
            }
        )
        self.assertEqual(problems, {})

    def test_tu_payload_reports_header_and_item_fields(self) -> None:
        payload = {
            "kode_klasifikasi": "",
            "items": [dict(TU_ITEM_OK, kepada="")],
        }
        problems = validate_tu_payload(payload)
        self.assertIn("kode_klasifikasi", problems)
        self.assertIn("item:0:tujuan_surat", problems)

    def test_tu_payload_accepts_complete_data(self) -> None:
        payload = {"kode_klasifikasi": "KU.01.02", "items": [dict(TU_ITEM_OK)]}
        self.assertEqual(validate_tu_payload(payload), {})

    def test_required_spec_has_single_source(self) -> None:
        self.assertIn("uraian_informasi", REQUIRED_FIELD_SPECS)
        self.assertIn("kode_klasifikasi", REQUIRED_FIELD_SPECS)


class ServiceGuardTests(unittest.TestCase):
    def test_sekre_service_rejects_incomplete_bundle(self) -> None:
        from modules.sekre.service import SekreService, SekreServiceError

        service = SekreService()
        with self.assertRaises(SekreServiceError) as ctx:
            service.save_bundle(
                {
                    "common": {"tanggal_agenda": "2026-05-04"},
                    "items": [{"uraian": ""}],
                }
            )
        self.assertIn("belum lengkap", str(ctx.exception))

    def test_tu_service_rejects_incomplete_payload(self) -> None:
        from modules.tu.service import TuInvalidStateError, TuService

        service = TuService()
        job = {
            "id": "job-x",
            "status": "review",
            "drive_url": "",
            "document_id": None,
        }
        with patch("modules.tu.service.get_job", return_value=job):
            with self.assertRaises(TuInvalidStateError) as ctx:
                service.save_job(
                    "job-x",
                    {
                        "kode_klasifikasi": "",
                        "items": [dict(TU_ITEM_OK, uraian_informasi="")],
                    },
                )
        self.assertIn("belum lengkap", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
