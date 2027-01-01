# Ringkasan Fase 1–9 — laporan penutup

Branch: `feat/fase-1-sampai-9` (dari `main`, commit `43a9222` updater fix
disertakan sebagai `a0eb0d4`). Status: **belum di-push**, belum ada PR.

Suite akhir: **312 test lulus**, 2 warning (pytest-asyncio loop scope,
`QDragEnterEvent` deprecated). `ruff check .` bersih.

## Commit per fase

| Fase | Isi | Commit |
| --- | --- | --- |
| Pra | Updater fix `43a9222` | `a0eb0d4` |
| 1 | Migrasi dokumen tidak ditelan, backup dipulihkan | `ca04b0e`, `797f64c` |
| 2 | Identitas tugas (`task_label`), nama tugas tidak tertimpa | `7e431ce`, `88dfba7` |
| 3 | Wizard setup per modul, akun AI tetap global | `94524a9`, `742d7a6` |
| 4 | Redesain UI, token di `design/tokens.json` | `39d0e9b`…`d36f635`, `7fe642d` |
| 5 | Google OAuth Desktop PKCE + Sheets API langsung | `d23e79b`, `5a8fd6e`, `58e37ce` |
| 6 | `src/` → `core/engine/`, `desktop/`, batas arsitektur | `4606c1a`, `6fea1ad`, `5b2ca16`, `ba91189`, `113bdd1`, `248a25e` |
| 7 | Server dasar FastAPI (Argon2, sesi, CSRF, rate-limit, skema portabel) | `7b35601`, `a20bf40` |
| 8 | Server Sekre + service account + worker antrean | `b8745b2`, `df8901a`, `ef0d2f8` |
| 9 | Deploy systemd/nginx, backup/restore, panduan | `00d1ce5`, `843b268` |
| Akhir | Alat screenshot + status | `d472499`, `d594444`, `d21107f` |

## TERVERIFIKASI (diuji otomatis)

- Migrasi dokumen gagal tidak menelan galat; backup otomatis dipulihkan.
- Nama tugas tidak tertimpa saat sinkronisasi label berkas.
- Wizard setup per modul: status `tu_setup_completed`/`sekre_setup_completed`.
- Token desain sebagai sumber tunggal; jarak kelipatan 4; baris tabel 52px;
  chip radius pil; tema Terang/Gelap.
- Google OAuth Desktop PKCE + kontrak HTTP Sheets (transport palsu).
- Batas arsitektur: `core`/`modules` bebas PySide6/UI; `src` hilang;
  `core/db.py` bebas `modules`; migrasi Sekre di `core/sekre_schema.py`
  (Inspector, bukan `PRAGMA table_info`).
- Pemisahan dependensi: inti tanpa PySide6/Velopack; desktop; dev; server.
- Server: konfigurasi wajib aman (SQLite ditolak kecuali opt-in uji), Argon2id,
  hash token sesi, CSRF, rate-limit 5 gagal/15 menit, cookie HttpOnly +
  SameSite + Secure, `/docs` mati, tanpa CORS `*`, validasi PDF (magic, 20 MB,
  100 halaman), batas divisi (detail divisi lain 404), field review terbatas,
  viewer tidak boleh unggah/review.
- Service account: JWT RS256, tukar token, cache, private key tidak masuk log,
  `repr` aman, pesan galat tidak memuat isi berkas.
- Worker antrean: ekstraksi via pipeline inti, kegagalan jadi `state=failed`
  dengan pesan, hanya job `queued` diproses, path traversal ditolak.
- Backup/restore: argv tanpa kata sandi (lewat `PGPASSWORD`), `--clean
  --if-exists`, arsip dokumen, penolakan path traversal saat extract,
  `prune --keep`.
- Artefak deploy: unit systemd (NoNewPrivileges, ProtectSystem=strict,
  loopback), timer worker/backup, nginx (21 MB, tanpa CORS), contoh env tanpa
  rahasia asli.

## BELUM TERVERIFIKASI (butuh kredensial/perangkat pengguna)

1. **Google OAuth & Sheets sungguhan** — uji memakai transport HTTP palsu.
   Perlu `client_id` OAuth dan spreadsheet uji.
2. **Google service account sungguhan** — perlu berkas JSON service account
   dan spreadsheet yang di-share ke `client_email`.
3. **PostgreSQL nyata** — skema portabel (`schema_migrations`) diuji pada
   SQLite; `db.create_all` + `inspector` dipilih agar portabel, tetapi belum
   dijalankan di PostgreSQL.
4. **`pg_dump`/`pg_restore` nyata** — uji memakai runner palsu.
5. **systemd, nginx, HTTPS, Certbot** — artefak diperiksa isinya, belum
   dijalankan di server.
6. **Ekstraksi OCR di server** — worker diuji dengan pipeline dipalsukan;
   RapidOCR nyata di server belum dijalankan.
7. **Updater di perangkat asli** (Windows/AppImage/`.deb`) — menunggu rilis.
8. **Screenshot di layar fisik** — gambar diambil offscreen
   (`/tmp/opencode/screenshots-final/beranda-{light,dark}.png`); tampilan di
   monitor HiDPI/Windows perlu dicek pengguna.

## Catatan terbuka

- Perilaku duplikat di dialog Tugas Baru (laporan Fase 0 §3.3.4) masih
  memblokir seluruh batch; menunggu keputusan pengguna apakah cukup
  memblokir baris yang duplikat.
- `core/worker.py` masih memanggil `modules.sekre.service` untuk pipeline
  Sekre; dicatat sebagai pengecualian tunggal di
  `tests/test_fase6_architecture.py`.
- Template Apps Script legacy dipertahankan (tidak dihapus) sampai Google
  Sheets API terbukti jalan di kantor.
- Folder `docker/` lama dihapus karena menunjuk `web/`/`run.py` yang tidak ada;
  deploy resmi sekarang `deploy/` (systemd + nginx).

## Perintah PR (setelah push disetujui)

```bash
git push -u origin feat/fase-1-sampai-9
gh pr create --base main --head feat/fase-1-sampai-9 \
  --title "feat: Fase 1-9 — dokumen, tugas, setup, UI, Sheets, inti/UI, server, Sekre server, deploy" \
  --body-file docs/fase-1-9-ringkasan-laporan.md
```
