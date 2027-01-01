# Ringkasan Fase 1–9 — laporan penutup

Branch: `feat/fase-1-sampai-9` (dari `main`, commit `43a9222` updater fix
disertakan sebagai `a0eb0d4`). Pull request dibuka sebagai **DRAFT**; tidak
di-merge. PR: https://github.com/rahmadwidiansyah/arsip/pull/4

Suite akhir: **344 test lulus** (Linux lokal), CI Windows + Linux lulus,
1 warning (Starlette TestClient). `ruff check .` bersih.

> **Status server (Fase 7–9): EKSPERIMENTAL, BELUM SIAP DIPAKAI.**
> Fase 7–9 berstatus **sebagian** (lihat daftar yang belum ada di bawah).
> Jangan memasang server ini sebagai layanan produksi sebelum item
> BELUM TERVERIFIKASI diselesaikan dan diuji di PC kantor.

## Commit per fase

| Fase | Isi | Commit |
| --- | --- | --- |
| Pra | Updater fix `43a9222` | `a0eb0d4` |
| 1 | Migrasi dokumen tidak ditelan, backup dipulihkan; uji migrasi DB v0.2.0 | `ca04b0e`, `797f64c`, `7bced39` |
| 2 | Identitas tugas (`task_label`), nama tugas tidak tertimpa; duplikat dilewati | `7e431ce`, `88dfba7`, `368eebc` |
| 3 | Wizard setup per modul, akun AI tetap global | `94524a9`, `742d7a6` |
| 4 | Redesain UI, token di `design/tokens.json` | `39d0e9b`…`d36f635`, `7fe642d` |
| 5 | Google OAuth Desktop PKCE + Sheets API langsung; gating tanpa Client ID + secret; `trigger_onepick` dihapus; kredensial ditanam dari GitHub Secrets | `d23e79b`, `5a8fd6e`, `58e37ce`, `fa7910f`, `c4ca8eb`, `fd9830b` |
| 6 | `src/` → `core/engine/`, `desktop/`, batas arsitektur | `4606c1a`, `6fea1ad`, `5b2ca16`, `ba91189`, `113bdd1`, `248a25e` |
| 7 | **⚠ Sebagian** — server dasar FastAPI (Argon2, sesi, CSRF, rate-limit, skema portabel) | `7b35601`, `a20bf40` |
| 8 | **⚠ Sebagian** — server Sekre + service account + worker antrean | `b8745b2`, `df8901a`, `ef0d2f8` |
| 9 | **⚠ Sebagian** — deploy systemd/nginx, backup/restore, panduan | `00d1ce5`, `843b268` |
| Akhir | Alat screenshot (semua halaman terang/gelap) + status; perbaikan CI/packaging | `d472499`, `d594444`, `d21107f`, `8a0b9d0`, `ae48de3`, `a425e5b`, `5e6a247`, `2b53521` |
| Revisi | Sekre tanpa form PDF lama (`＋ Tugas baru`), ikon menu aktif sidebar ciut, Sheets satu `batchUpdate` + ID unik anti-dobel/agenda ganda/dropdown, penandaan server eksperimental | `c07dc51`, `403915e`, `a859520` |

## Revisi terbaru (4 poin)

1. **Form "Sumber dokumen PDF" lama di Tugas Sekre dihapus** (`c07dc51`):
   `SekreTasksTab` kini hanya antrean + riwayat; satu pintu lewat tombol
   header `＋ Tugas baru` (`NewJobDialog`, modul `sekre`). Retry tugas gagal
   lewat aksi tabel antrean (`retry_job`). Test: `tests/test_phase4_sekre.py`.
2. **Ikon menu aktif terlihat saat sidebar ciut** (`403915e`): ikon tombol
   navigasi/submodul yang tercentang memakai warna teks aktif
   (`sidebar_active_text`) dan disinkronkan saat centang/tema berubah; test
   memeriksa piksel ikon untuk tema Terang & Gelap (`tests/test_phase1_ui.py`).
3. **Penulis Google Sheets diperkuat** (`a859520`):
   - KK (`DISPOSISI`) + DIB (`Master DIB`) ditulis dalam **satu**
     `spreadsheets.batchUpdate` atomik (bukan dua `values.append`), termasuk
     `updateCells`, `copyPaste` dropdown/format, dan metadata.
   - **ID unik** permintaan disimpan sebagai developer metadata di baris KK
     dan DIB; retry/klik ganda dengan ID sama mengembalikan baris yang sudah
     ada (`deduplicated: True`) tanpa menulis ulang. ID unik diteruskan dari
     `sync_request_id` desktop dan `server-sekre-job-<id>` server.
   - **Nomor agenda duplikat ditolak** dengan pesan jelas (baris yang sudah
     ada disebutkan) bila ID permintaan berbeda.
   - **Dropdown/validasi + format disalin dari baris contoh tetap**:
     baris **2** (`DISPOSISI`) dan baris **17** (`Master DIB`), dapat diubah di
     Pengaturan Sekre (kunci `sekre_sheet_kk_example_row` /
     `sekre_sheet_dib_example_row`), lalu diteruskan service & server; memakai
     `copyPaste` `PASTE_DATA_VALIDATION`/`PASTE_FORMAT`.
   - **Tanpa apostrof pengaman di jalur `updateCells`**: teks ditulis
     `stringValue` apa adanya (`"-"` tetap `"-"`, teks pengguna berawalan
     `=` tetap teks); hanya rumus buatan aplikasi (`_SheetFormula`) yang
     ditulis sebagai `formulaValue`.
   - Ekspor XLSX/TSV mempertahankan placeholder `"-"` (bukan `"'-"`);
     karakter pemicu rumus lain tetap diberi pengaman.
   - Test pembuktian: `tests/test_fase5_google_sheets.py` (satu batchUpdate,
     isi KK/DIB, `"-"`/teks `=` literal tanpa apostrof, penolakan agenda
     ganda, retry `deduplicated`, salinan dropdown dari baris 2/17 yang bisa
     diubah, `request_id` & baris contoh diteruskan service, klik ganda tidak
     memanggil penulis lagi), `tests/test_phase2_tu.py` (ekspor XLSX & TSV
     `"-"`), `tests/test_phase4_sekre.py` (TSV `"-"` dan pengaturan UI baris
     contoh), serta `tests/test_fase8_sheets_sync.py`.
4. **Server ditandai eksperimental, Fase 7–9 sebagian** di README, laporan
   ini, `docs/progres.md`, dan body PR #4 beserta daftar yang belum ada.

## Revisi lanjutan (3 poin)

1. **`updateCells` tanpa apostrof pengaman** (`5ee4b99`): `stringValue` tidak
   dianggap rumus sehingga teks disimpan literal; `"-"` tetap `"-"` dan
   `"=SUM(...)"` dari pengguna tetap teks, sedangkan rumus buatan aplikasi
   ditandai `_SheetFormula` dan ditulis sebagai `formulaValue`.
2. **Baris contoh dropdown/format tetap** (`5ee4b99`): bawaan baris 2
   (`DISPOSISI`) dan 17 (`Master DIB`); dapat diubah di Pengaturan Sekre
   (dua spin box di kartu Default Nilai Sekre) dan diteruskan service/server.
3. **Ekspor XLSX & TSV menjaga `"-"`** (`5ee4b99`): sanitasi teks tidak lagi
   memberi apostrof pada placeholder `"-"`, sehingga XLSX dan TSV berisi
   `"-"` bukan `"'-"`.

Test baru untuk ketiganya: `test_fase5_google_sheets.py`
(`test_tulis_bundle_satu_batch_update...`, `test_baris_contoh_dropdown...`),
`test_phase2_tu.py`
(`test_export_xlsx_dan_tsv_mempertahankan_placeholder_min`), dan
`test_phase4_sekre.py` (`test_sekre_settings_tab_menyimpan_baris_contoh_dropdown`
serta assertion TSV `"-"`). Suite saat itu: **331 lulus**, 1 warning,
`ruff check .` bersih. Screenshot pengaturan Sekre diperbarui (`c01905f`).

## Revisi Google (3 poin: secret, trigger_onepick, build)

1. **Client secret OAuth ditambahkan** (`fd9830b`): isian baru di Pengaturan
   Sekre (mode password), disimpan di SecretStore
   (`SECRET_GOOGLE_CLIENT_SECRET`), **dikirim** pada
   `exchange_authorization_code` dan `refresh_access_token`; tanpa itu Google
   membalas `client_secret is missing`. `get_access_token` memakai kredensial
   efektif saat refresh otomatis.
2. **`trigger_onepick` dihapus** (`fd9830b`): dokumentasi resmi OAuth 2.0
   untuk native/desktop app tidak mendefinisikan parameter tersebut (daftar
   parameter resmi: `client_id`, `redirect_uri`, `response_type`, `scope`,
   `code_challenge(_method)`, `state`, `login_hint`), sehingga tidak boleh
   digabung dengan scope `spreadsheets`. URL otorisasi kini hanya parameter
   resmi; pemilihan spreadsheet tetap lewat URL yang ditempel.
3. **Client ID + secret ditanam saat build** (`fd9830b`): workflow Release
   menjalankan `packaging/embed_google_credentials.py` dengan env
   `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` (GitHub Secrets) yang menulis
   `core/engine/_google_build_config.py` — berkas diabaikan `.gitignore`,
   tidak di-commit, dan tidak mencetak nilai ke log; workflow memverifikasi
   berkas tidak ter-track. Skrip build lokal juga memanggilnya. Isian di
   Pengaturan Sekre menjadi **opsi lanjutan** untuk menimpa bawaan build
   (SecretStore, tidak pre-filled). Bila Client ID dan secret kosong (tanpa
   bawaan build dan tanpa isian), tombol Google nonaktif dan jalur Apps
   Script tetap tersedia.

Test baru/perubahan: `tests/test_fase5_google_sheets.py` (secret dikirim
menukar & refresh token, secret hanya di SecretStore dan tidak bocor ke
`load_config`, kredensial bawaan build + timpa isian, nonaktif tanpa
kredensial, skrip build menulis modul tanpa mencetak nilai, URL tanpa
`trigger_onepick`) dan `tests/test_fase5_google_gating.py` (gating membutuhkan
Client ID **dan** secret, bawaan build menghidupkan tombol, simpan secret dari
UI, `connect_google` meneruskan secret). Suite: **340 lulus**, 1 warning,
`ruff check .` bersih. CI lulus pada `1e704ca` (lint, pr-title, Test
ubuntu-22.04, Test windows-latest — run 53095528847), build-only Release
juga lulus untuk x64 Linux/Windows + linux-arm64 (run 53095528841,
`publish=skipped`; `win-arm64` eksperimental gagal dan diabaikan).

## Ikon aplikasi baru

Ikon aplikasi diganti memakai aset 512px pilihan pengguna (varian ukuran
terbesar, `ready.png`; empat berkas lain hanya versi turunan ukuran sama dan
tidak dipakai). Turunan yang dipakai:

| Berkas | Ukuran | Dipakai oleh |
|---|---|---|
| `ui/assets/app-icon.png` | 512×512 | window icon/taskbar via `desktop/app.py` (`setWindowIcon`), ikut paket `ui/assets` |
| `packaging/ocr-arsip.ico` | 16–256 multi-ukuran | `packaging/ocr-arsip.spec` (`icon=`) untuk exe Windows |
| `packaging/ocr-arsip.png` | 256×256 | `packaging/nfpm.yaml.template` → `/usr/share/icons/hicolor/256x256/apps/ocr-arsip.png` |

`packaging/ocr-arsip.svg` lama dihapus. Test baru
`tests/test_fase4_app_icon.py` (aset + ukuran, isi `.ico`, spec/nfpm/desktop
memakai ikon baru, `_apply_app_icon` dipanggil saat startup). Suite:
**344 lulus**, 1 warning, `ruff check .` bersih.

## Hasil CI & build-only (PR #4)

- **CI** — https://github.com/rahmadwidiansyah/arsip/actions/runs/53082717122 :
  `lint`, `pr-title`, `Test (ubuntu-22.04)`, `Test (windows-latest)` semua
  **lulus**.
- **Build-only Windows/Linux** — Release workflow pada PR berjalan tanpa
  `vpk pack` dan tanpa `publish` (mode build-only):
  https://github.com/rahmadwidiansyah/arsip/actions/runs/53082716891
  - `build (windows-latest, win-x64)` ✅ + smoke test build beku ✅
  - `build (ubuntu-22.04, linux-x64)` ✅ (termasuk `.deb`, uji pasang, smoke) ✅
  - `build (ubuntu-22.04-arm, linux-arm64)` ✅
  - `build (windows-11-arm, win-arm64)` eksperimental gagal (diabaikan
    `continue-on-error`, tidak memengaruhi x64)
  - Artifact (unduh dari halaman run):
    - `ocr-arsip-win-x64-v0.2.0` — ±250 MB
      https://github.com/rahmadwidiansyah/arsip/actions/runs/53082716891/artifacts/18377764122
    - `ocr-arsip-linux-x64-v0.2.0` — ±736 MB
      https://github.com/rahmadwidiansyah/arsip/actions/runs/53082716891/artifacts/18378599627
    - `ocr-arsip-linux-arm64-v0.2.0` — ±668 MB
      https://github.com/rahmadwidiansyah/arsip/actions/runs/53082716891/artifacts/18378961627
- Perbaikan yang diperlukan agar CI/packaging lulus: `requirements-dev.txt`
  memuat dependensi server; `_atomic_copy` memakai handle tulis + `fsync`
  (Windows menolak `fsync` pada handle `rb`); engine SQLite uji di-dispose
  sebelum folder sementara dihapus; viewer PDF ditutup sebelum cleanup;
  tujuan data `design/tokens.json` di spec PyInstaller adalah folder `design`
  (bukan `design/tokens.json` yang membuat direktori).

## Daftar screenshot (`docs/screenshots/`, 34 berkas, Terang & Gelap)

Beranda; Pengaturan Global (Akun & Model, Routing AI, Notifikasi Telegram,
Tampilan/OCR/Data); TU (Tugas, Review, Data, Pengaturan + bawah); Sekre
(Tugas — tanpa form PDF lama, Review, Data KK, Data DIB, Pengaturan + kartu
Google/Apps Script); Humas (placeholder). Nama berkas `*-light.png` dan
`*-dark.png`, dibuat dengan data rekaan oleh `tools/screenshots.py`.
Screenshot `sekre-tugas-*` diperbarui setelah form lama dihapus.

## Keputusan atas pertanyaan pengguna

- **Duplikat di dialog Tugas Baru (poin 3)** — baris duplikat **dilewati
  dengan peringatan** (`DILEWATI`), baris valid lain tetap dibuat (bukan lagi
  memblokir seluruh batch). Uji: `tests/test_fase2_duplicate_skip.py`.
- **Google tanpa Client ID (poin 5)** — tombol "Hubungkan Google" dan "Uji
  Akses Spreadsheet" **nonaktif** disertai pesan yang mengarahkan ke Apps
  Script; kartu Integrasi Apps Script tetap aktif. Template Apps Script tidak
  dihapus. Uji: `tests/test_fase5_google_gating.py`.
- **UI Google (v0.3.2)** — kartu "Hubungkan Google" pindah ke **Pengaturan
  Global → Tampilan, OCR dan Data** (koneksi Google bersifat aplikasi);
  Pengaturan Sekre hanya menampilkan ringkasan + tombol menuju Pengaturan
  Global. Form Client ID/secret disembunyikan karena kredensial ditanam saat
  build (GitHub Secrets); hanya muncul pada build tanpa kredensial. Otorisasi
  berjalan di thread latar sehingga klik "Hubungkan Google" tidak membekukan
  jendela. Uji: `tests/test_fase5_google_gating.py`.
- **Migrasi dari v0.2.0 (poin 6)** — fixture DB dibuat dari tag `v0.2.0`
  (`user_version=3`, data dummy) dan `init_db()` diuji: naik ke versi 5, kolom
  baru tersedia, data lama utuh, migrasi `documents` berjalan, dan idempoten.
  Uji: `tests/test_fase1_migrasi_v020.py`.
- **Screenshot (poin 2)** — semua halaman utama diambil Terang & Gelap dengan
  data rekaan (34 berkas) di `docs/screenshots/`; dapat dibuat ulang dengan
  `QT_QPA_PLATFORM=offscreen .venv/bin/python -m tools.screenshots --out docs/screenshots`.
- **Build-only (poin 1)** — `.github/workflows/release.yml` kini mengunggah
  artifact juga untuk PR/build_only (`dist/OCRArsip/**` dan `releases/**`),
  sehingga hasil build Windows/Linux dapat diunduh tanpa menerbitkan rilis.

## Yang belum ada pada server (Fase 7–9 — sebagian)

Server **eksperimental, belum siap dipakai**; bagian berikut belum ada atau
belum diuji nyata:

- PostgreSQL nyata (test server memakai SQLite opt-in `OCR_ARSIP_SERVER_ALLOW_SQLITE`).
- Google service account + Google Sheets nyata (service account diuji dengan
  transport palsu; tulis Sheets kini via `batchUpdate` + metadata, belum
  diuji ke Google).
- `pg_dump`/`pg_restore` nyata dan uji restore di server (test memakai runner palsu).
- systemd, nginx, HTTPS/Certbot nyata di PC kantor (baru artefak yang diperiksa).
- OCR/AI worker server nyata: pipeline desktop diimpor dan diuji dengan
  pipeline dipalsukan; ekstraksi PDF nyata di server belum dijalankan.
- UI server lengkap: baru login, beranda, daftar/detail Sekre; belum ada
  HTMX/PDF.js interaktif, modul TU/Humas, serta manajemen pengguna/divisi
  lewat UI.
- Endpoint `/uploads` generik baru memvalidasi PDF; belum menyimpan berkas
  atau memasukkan job ke antrean (unggahan Sekre lewat `/sekre/jobs` sudah).
- Notifikasi/fitur operasional lain di luar alur Sekre dasar.

## Mengapa systemd + nginx, bukan Docker Compose + Caddy (poin 4)

Rekomendasi saat ini **tanpa mengubah kode**:

1. **Konteks PC kantor** — server berjalan di satu PC kantor bersama layanan
   lain; tim/Dinas sudah familier `systemd` dan `nginx`. Menambah Docker
   berarti memasang & memelihara runtime container, izin volume, dan
   pembaruan image. Tidak ada kebutuhan orkestrasi multi-host.
2. **Unit yang sudah ada** — `ocr-arsip-server.service` memakai
   `NoNewPrivileges`, `ProtectSystem=strict`, hanya bind ke loopback;
   `worker` dan `backup` sudah berupa timer systemd. Ini setara batas
   keamanan container untuk kebutuhan saat ini.
3. **Backup/restore sederhana** — PostgreSQL & dokumen dipanggil langsung
   dari host lewat `pg_dump`/`pg_restore` dan folder dokumen; tidak perlu
   backup volume Docker atau menjembatani pg_dump ke container.
4. **Caddy vs nginx** — Caddy memang lebih otomatis untuk HTTPS (ACME),
   tetapi nginx sudah dipahami tim dan konfigurasi TLS/Certbot teruji manual;
   nginx juga menangani `client_max_body_size 21m`, buffering, dan header
   keamanan secara eksplisit. Caddy belum diperlukan untuk satu domain internal.
5. **PostgreSQL native** — instalasi apt/distro sudah menyediakan
   `postgresql`, `pg_dump`, dan `pg_restore`; memakai container menambah
   lapisan kerumitan tanpa manfaat fungsional.

**Kapan beralih ke Docker Compose + Caddy**: bila server dipindah ke mesin
baru yang dikelola tim ops berbasis container, butuh beberapa layanan
terpisah/lingkungan staging-produksi identik, butuh HTTPS otomatis ACME
tanpa pengelolaan manual, atau instalasi harus sepenuhnya portabel dipindah
antar-OS. Perubahan itu tidak dilakukan sekarang.

## TERVERIFIKASI (diuji otomatis)

- Migrasi dokumen gagal tidak menelan galat; backup otomatis dipulihkan;
  migrasi dari fixture DB v0.2.0 (skema 3 → 5) mempertahankan data lama dan
  idempoten.
- Nama tugas tidak tertimpa saat sinkronisasi label berkas; baris duplikat
  dilewati dengan peringatan dan baris valid lain tetap dibuat.
- Wizard setup per modul: status `tu_setup_completed`/`sekre_setup_completed`.
- Token desain sebagai sumber tunggal; jarak kelipatan 4; baris tabel 52px;
  chip radius pil; tema Terang/Gelap.
- Google OAuth Desktop PKCE + kontrak HTTP Sheets (transport palsu); tanpa
  Client ID + Client secret tombol Google nonaktif sedangkan Apps Script tetap
  aktif; secret dikirim saat tukar/refresh token; kredensial build ditanam
  dari GitHub Secrets tanpa di-commit/log.
- Penulis Sheets: KK+DIB satu `batchUpdate` atomik, ID unik metadata
  anti-dobel/retry, tolak nomor agenda duplikat, salin dropdown+format dari
  baris contoh; teks tetap disanitasi dan rumus hanya dari `formulas.py`
  (semua dengan transport palsu).
- UI Sekre: form sumber PDF lama sudah hilang; `＋ Tugas baru` membuka dialog
  bersama; ikon menu aktif kontras saat sidebar ciut pada tema Terang/Gelap.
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
- Screenshot offscreen semua halaman (Beranda, TU, Sekre, Pengaturan Global,
  Humas) dalam mode Terang & Gelap dengan data rekaan, bukan data pengguna.
- CI Windows + Linux lulus; build PyInstaller + smoke beku Windows dan Linux
  lulus; `design/tokens.json` ikut terpaket sebagai berkas; `.deb` Linux
  terpasang dan smoke lulus di CI.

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
8. **Screenshot di layar fisik** — gambar diambil offscreen; tampilan di
   monitor HiDPI/Windows perlu dicek pengguna.

## Catatan terbuka

- `core/worker.py` masih memanggil `modules.sekre.service` untuk pipeline
  Sekre; dicatat sebagai pengecualian tunggal di
  `tests/test_fase6_architecture.py`.
- Template Apps Script legacy dipertahankan (tidak dihapus) sampai Google
  Sheets API terbukti jalan di kantor.
- Folder `docker/` lama dihapus karena menunjuk `web/`/`run.py` yang tidak ada;
  deploy resmi sekarang `deploy/` (systemd + nginx).
- Artifact build-only/PR berisi `dist/OCRArsip/**` (hasil PyInstaller) dan
  `releases/**` (`.deb` Linux); paket Velopack tetap hanya dibuat saat rilis
  sungguhan.
