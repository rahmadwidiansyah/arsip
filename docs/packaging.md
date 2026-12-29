# Packaging & Backup (Fase 6)

## Packaging (desktop)

Target runtime: Python 3.12. Build harus dilakukan di OS target.

### Windows
```powershell
powershell -ExecutionPolicy Bypass -File packaging/build_windows.ps1
```
Output: `dist/OCRArsip/`

### Linux
```bash
./packaging/build_linux.sh
```
Output: `dist/OCRArsip/`

Catatan:
- Build Windows **belum diverifikasi di lingkungan Linux ini**; jalankan smoke test di Windows target.
- Folder runtime (`data/`, `cache/`, `output/`, `config/`) harus dapat ditulis oleh user.
- Kunci API di keyring OS tidak ikut dalam bundle; vault lokal (`data/secrets.vault` + `data/secret.key`) ikut jika dibackup.

## Backup / Restore

Backup menyimpan data permanen lokal (zip):
- `config/settings.json`
- `config/master_reference.xlsx` (jika ada)
- `skills/arsip_tvri_extractor.md`
- `data/ocr_arsip.db` (snapshot konsisten SQLite)
- `data/secrets.vault` dan `data/secret.key` (jika ada) — **sensitif**

Perintah:
```bash
.venv/bin/python -m core.backup backup --output /tmp/ocr-arsip-backup.zip
.venv/bin/python -m core.backup restore /tmp/ocr-arsip-backup.zip
```

Peringatan:
- File backup bersifat sensitif karena bisa berisi vault rahasia dan data arsip.
- Restore menimpa file target yang ada. Tutup aplikasi sebelum restore.
- Backup tidak termasuk cache PDF (`cache/`) dan output sementara kecuali ditambahkan manual.

## Audit akhir (ringkas)
- Jalankan test otomatis: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v`
- Smoke test manual desktop: buka app, cek Pengaturan, buat job TU, proses PDF, review, simpan, ekspor TSV/XLSX, backup/restore.
- Pastikan `config/master_reference.xlsx` kantor asli dipasang sebelum operasi produksi.
- Jangan commit rahasia, PDF sampel, Excel kantor, `referensi/`, atau backup.