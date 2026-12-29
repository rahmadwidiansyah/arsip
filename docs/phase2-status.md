# Status Fase 2 — OCR Arsip Desktop

Tanggal cek: 2026-12-29 (lingkungan kerja lokal)

## Ruang lingkup Fase 2 (selesai sebagian, belum Fase 3)
- Layanan domain TU dipisahkan dari FastAPI: `modules/tu/service.py` (`TuService`) menangani init data, job (buat/klaim/cancel/retry/delete/cleanup/recover), simpan review, baris DIB tersortir, build TSV, ekspor XLSX, reset output, dan pipeline proses URL.
- Endpoint web lama di `src/app.py` didelegasikan ke `TuService` tanpa mengubah bentuk respons/endpoint utama (`/api/init`, `/api/jobs*`, `/api/process-url`, `/api/save-record`, `/api/saved-rows`, `/api/build-tsv`, `/api/download-xlsx`, `/api/reset-xlsx`).
- Pipeline OCR/AI/validasi diperbaiki:
  - `src/ocr_processor.py`: inisialisasi RapidOCR lazy + lock, error `OcrEngineError` yang jelas, text layer dipakai dulu dan OCR hanya untuk halaman scan, `doc.close()` di `finally`.
  - `src/validator.py`: confidence `0.0` tidak diubah menjadi default `0.85`; floor skor gabungan tetap `max(0.10, min(llm_conf, ocr_conf) - penalty)`; normalisasi kode/nomor; notifikasi desktop timeout 3 detik dan tidak menggagalkan alur.
  - `src/archive_agent.py`: guard prompt injection (`<DOKUMEN_OCR>` + sanitasi teks OCR), validasi skema, normalisasi nomor/kode, dukungan `nomor_surat` Disposisi, pilihan uraian Disposisi (`sekre_uraian_disposisi_nomor`: `nomor_surat` default / `nomor_agenda`), fallback nomor surat dari surat induk.
  - Skill extractor (`skills/arsip_tvri_extractor.md` dan `skills/defaults/arsip_tvri_extractor.md`) diperbarui untuk field `nomor_surat` Disposisi.
- Normalisasi/sanitasi: `src/normalization.py` (normalisasi nomor berkas/kode/nomor surat, sanitasi formula injection).
- Ekspor aman: `src/dib_export.py` dan `src/xlsx_exporter.py` menyanitasi sel teks user untuk XLSX/TSV; formula internal (`=MID`, VLOOKUP/IFERROR) tetap dipertahankan.
- Master hilang: pesan panduan diperkuat (`src/master_loader.py`) agar mengarah ke `config/master_reference.xlsx`.

## Terverifikasi (otomatis)
Perintah:
```bash
OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```
Hasil: **64 test lulus** (52 baseline + 12 test Fase 2).

Cakupan test Fase 2 yang lulus:
- `tests/test_phase2_fixes.py`: normalisasi nomor surat berspasi internal; confidence `0.0` tidak menjadi default (floor 0.10 tetap); OCR text-layer tidak memanggil engine; halaman scan gagal dengan error OCR jelas; uraian Disposisi ikut setting nomor surat/agenda; validasi skema menormalisasi nomor Disposisi; sanitasi formula injection untuk XLSX/TSV (formula internal tetap).
- `tests/test_phase2_tu.py`: karakterisasi layanan TU terisolasi (buat job, klaim, recover orphan, simpan review ke DIB, list rows, build TSV, cleanup job tidak menghapus data permanen DIB).

## Belum diverifikasi / batasan
- Belum ada uji manual UI desktop/FastAPI end-to-end setelah refactor (Fase 3 akan mengganti UI web).
- Belum ada uji dengan mesin RapidOCR/onnxruntime nyata pada PDF scan nyata di lingkungan ini.
- Belum ada uji dengan provider AI nyata / kunci nyata.
- Build/packaging Windows belum diverifikasi (Linux only).
- `config/master_reference.xlsx` di workspace masih template awal; perilaku master final kantor perlu dicek dengan workbook kantor asli.
- Belum lanjut Fase 3 (pensiun FastAPI/CORS/SSE/`web/`/Docker) sesuai instruksi.
