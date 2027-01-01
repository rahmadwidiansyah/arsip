# Progres Fase 1–9 (satu branch: `feat/fase-1-sampai-9`)

Instruksi pengguna (1 Jan 2027): Fase 1–9 dikerjakan berurutan di **satu branch**
dari `main`, tanpa berhenti antar fase. Fase 10 (Humas) **tidak** dikerjakan.
Commit updater `43a9222` disertakan (dicherry-pick). Minimal **satu commit per
fase**, semua test harus lulus sebelum lanjut. Satu PR `feat:` di akhir; jangan
merge. Koreksi laporan berlaku: akun AI/model/routing **GLOBAL**,
`trigger_onepick` (kini DIHAPUS karena bukan parameter OAuth resmi dan tidak
boleh digabung dengan scope `spreadsheets`). Yang butuh kredensial user
dibangun dengan mock, ditandai **BELUM TERVERIFIKASI**; template Apps Script
tidak dihapus sebelum Google terbukti jalan. Screenshot UI Terang/Gelap
disiapkan di akhir.

Terakhir diperbarui: 2027-01-01 — Fase 1–6 selesai; **Fase 7–9 sebagian**
(server **eksperimental, belum siap dipakai**); revisi pengguna (poin 1–6 dan
4 poin terbaru); screenshot semua halaman; PR draft #4.

## Status fase

| Fase | Status | Commit |
|---|---|---|
| Pra (updater) | ✅ cherry-pick `43a9222` → `a0eb0d4` | `a0eb0d4` |
| 1 Dokumen permanen & preview | ✅ 149 test lulus | `ca04b0e`, `797f64c` |
| 2 Form bersama + antrean Sekre | ✅ 166 test lulus | `7e431ce`, `88dfba7` |
| 3 Setup per modul | ✅ 171 test lulus | `94524a9` |
| 4 Redesain UI | ✅ 203 test lulus | `39d0e9b`, `13dbbd9`, `249a260`, `ce9849a`, `7c29af2`, `0c55523`, `00147b1`, `b8af7d6`, `d36f635` |
| 5 Google + Sheets | ✅ 214 test lulus | `d23e79b` |
| 6 Pisahkan inti/UI | ✅ 227 test lulus | `4606c1a`, `6fea1ad`, `5b2ca16`, `ba91189`, `113bdd1` |
| 7 Server dasar | ⚠ **Sebagian** (258 test saat itu) — server **eksperimental, belum siap dipakai** | `7b35601` |
| 8 Server Sekre + service account | ⚠ **Sebagian** (293 test saat itu) — mock Google, worker/server belum terverifikasi | `b8745b2`, `df8901a` |
| 9 Deploy/backup/panduan | ⚠ **Sebagian** (312 test saat itu) — belum diuji di server/systemd/nginx/PostgreSQL nyata | `00d1ce5` |
| Screenshot & PR | ✅ 34 screenshot Terang/Gelap; PR draft #4 (tidak di-merge) | `d472499`, `8a0b9d0`, `2b53521` |
| Revisi 4 poin terbaru | ✅ Sekre tanpa form PDF lama, ikon menu aktif sidebar ciut, Sheets satu `batchUpdate` + ID unik + tolak agenda ganda + salin dropdown, penandaan server eksperimental | `c07dc51`, `403915e`, `a859520` |
| Revisi lanjutan 3 poin | ✅ `updateCells` tanpa apostrof (`"-"` tetap `"-"`), baris contoh tetap 2/17 (bisa diubah di Pengaturan Sekre), XLSX/TSV `"-"` tidak menjadi `"'-"`; suite **331 lulus** | `5ee4b99`, `c01905f` |
| Revisi Google 3 poin | ✅ Client secret di SecretStore dikirim saat tukar/refresh token, `trigger_onepick` dihapus (bukan parameter resmi), Client ID/secret ditanam dari GitHub Secrets saat build (`GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, tidak di-commit/log); tanpa keduanya fitur Google nonaktif; suite **340 lulus** | `fd9830b` |

> **Server (Fase 7–9): EKSPERIMENTAL, BELUM SIAP DIPAKAI.** Fase 7–9
> berstatus **sebagian**. Yang belum ada/belum terverifikasi: PostgreSQL
> nyata, Google service account/Sheets nyata (termasuk `batchUpdate` +
> developer metadata), `pg_dump`/`pg_restore` nyata, systemd/nginx/HTTPS
> nyata, OCR/AI worker server nyata, UI server lengkap (HTMX/PDF.js, modul
> TU/Humas, manajemen pengguna/divisi via UI), serta `/uploads` generik yang
> belum menyimpan ke antrean.

## Referensi commit WIP (dipakai ulang selektif, bukan merge)

- `8198a95` fix: dokumen permanen (Fase 1)
- `b7acf25` feat: form bersama + antrean Sekre (Fase 2)
- `13a6adc`, `080ef54`, `8504570`, `2f8eb45` redesain UI (Fase 4)
- Branch `feat/setup-permodul-redesign-ui` tetap ada sebagai referensi.

## Catatan lingkungan test

- Env: `QT_QPA_PLATFORM=offscreen`, `OCR_ARSIP_DISABLE_KEYRING=1`,
  `OCR_ARSIP_USE_PLATFORMDIRS=1`, XDG (`XDG_DATA_HOME`, `XDG_CONFIG_HOME`,
  `XDG_CACHE_HOME`) menunjuk folder sementara di `/tmp/opencode/...`.
- Baseline di `main` (v0.2.0): **134 test lulus** (pytest, 1 warning).
- Laporan Fase 0: `docs/fase-0-laporan-audit-dan-rencana.md` (untracked,
  disetujui dengan koreksi; bagian 3.2/3.3/3.4 berisi gap per fase).

## Rencana kerja per fase (dari laporan Fase 0)

### Fase 1 — fix: dokumen permanen & preview
Gap (3.2): migrasi dokumen tidak boleh ditelan diam (`core/db.py` try/except
menelan kegagalan `migrate_legacy_documents()`), kegagalan simpan dokumen di
`src/pipeline.py` & `modules/sekre/service.py` harus dilog/dilaporkan, test
migrasi dari DB mirip v0.2.0 + restart berulang, dedup penulisan dokumen.
Acceptance 5.1: preview tetap tampil setelah file asli dihapus, dibuka ulang,
cleanup dijalankan; relink/redownload; backup/restore menyertakan dokumen.

### Fase 2 — feat: form bersama + antrean Sekre
Gap (3.3): nama tugas pengguna tertimpa oleh pipeline (`src/pipeline.py`,
`core/worker.py`), `no_berkas_override` tidak diteruskan ke pipeline Sekre,
baris file lokal belum punya input nama/no. berkas, perilaku duplikat per
baris, test end-to-end.

### Fase 3 — feat: setup per modul
Akun AI/model/routing tetap GLOBAL. Wizard per modul: TU (master referensi,
skill), Sekre (pengaturan dasar). Status setup per modul, jalur lewati,
peringatan master hanya TU.

### Fase 4 — feat: redesain UI
Token ke `design/tokens.json`; font 22/15/13/12; spacing ×4; radius kartu 16 /
kontrol 10; sidebar kontekstual 232px; tabel `QTableView`+delegate, baris 52px,
paginasi; Review PDF+form bersebelahan; state kosong/muat/gagal; akses
keyboard; kontras ≥4.5:1. Acuan `referensi/sampel-ui.html` (di-ignore, hanya
dibaca). Screenshot Terang/Gelap di akhir (1366×768, skala 100/125/150%).

### Fase 5 — feat: Google + Sheets
OAuth Desktop + PKCE loopback, scope `drive.file` + `trigger_onepick`, Sheets
API baca/tulis. Token hanya di SecretStore/keyring. Sanitasi formula.
**Semua mock; BELUM TERVERIFIKASI** tanpa kredensial user. Template Apps Script
tidak dihapus.

### Fase 6 — refactor: pisahkan inti/UI
`src/` → `core/`, entry point ke `desktop/`, test batas arsitektur, hapus
`docker/` rusak.

### Fase 7 — feat: server dasar
`server/` FastAPI + Jinja2 + HTMX + PDF.js; PostgreSQL; skema/migrasi portabel
SQLite+PostgreSQL; auth Argon2, cookie HttpOnly/Secure/SameSite, CSRF,
rate-limit login, admin pertama via CLI. Jalankan test dengan SQLite mock;
PostgreSQL nyata BELUM TERVERIFIKASI.

### Fase 8 — feat: server Sekre + service account
Antrean/form/review Sekre di server; tulis Sheets via service account
(kredensial di luar browser); batasan divisi; hak akses per peran. Mock untuk
Google; BELUM TERVERIFIKASI.

### Fase 9 — feat: deploy/backup/panduan
`deploy/` (PC kantor, systemd), backup/restore PostgreSQL + dokumen, update
rilis, panduan pengguna/admin, uji restore berkala (script + test).

## Log

- 2027-01-01: branch `feat/fase-1-sampai-9` dibuat dari `main` (`6bbf142`);
  cherry-pick `43a9222` → `a0eb0d4` (fix updater). Suite: 134 lulus.
- 2027-01-01 Fase 1: cherry-pick `8198a95` → `ca04b0e`; lalu `797f64c`:
  migrasi dokumen wajib lulus (tidak ditelan) sehingga backup otomatis
  dipulihkan dan startup gagal dengan pesan; kegagalan simpan dokumen di
  pipeline TU/Sekre dicatat `logger.exception`; `migrate_schema` melempar
  error jelas bila restore juga gagal; test DB legacy v0.2.0 (skema 3),
  restart berulang, restart saat versi sudah tujuan, dedup nama asli, dan
  log kegagalan TU/Sekre. Suite: 149 lulus, 1 warning.
  BELUM TERVERIFIKASI: migrasi memakai salinan DB v0.2.0 nyata milik
  pengguna (test memakai DB sintetis dengan subset skema v0.2.0).
- 2027-01-01 Fase 2: cherry-pick `b7acf25` → `7e431ce`; lalu `88dfba7`:
  nama tugas pengguna tidak lagi tertimpa (kolom baru `jobs.task_label`
  menyimpan nama berkas; review menampilkan keduanya); `no_berkas_override`
  diteruskan worker Sekre ke `process_pdf` (tidak lagi hardcode `""`);
  baris file lokal di dialog Tugas Baru kini punya input nama & no. berkas
  (`_LocalFileRow`); duplikat tetap memblokir batch dan dijaga ulang di
  `_create_jobs`. Test baru `tests/test_fase2_task_identity.py` (5 test).
  Suite: 166 lulus, 1 warning.
  BELUM TERVERIFIKASI: pilihan duplikat-memblokir menunggu konfirmasi
  pengguna (laporan Fase 0 3.3.4).
- 2027-01-01 Fase 3: `94524a9` — wizard setup per modul
  (`ui/pages/module_setup.py`) dengan langkah akun AI **global** (ringkasan +
  tautan ke Pengaturan Global; wizard tidak menerima API key), master TU,
  skill TU, atau pengaturan dasar Sekre; status setup per modul
  (`tu_setup_completed`/`sekre_setup_completed`) tersimpan di settings.json;
  jalur lewati menandai selesai; banner setup di halaman TU & Sekre hilang
  setelah selesai; peringatan master tetap berscope TU. Test baru
  `tests/test_fase3_setup_permodul.py` (5 test). Suite: 171 lulus, 1 warning.
- 2027-01-01 Fase 4: cherry-pick `13a6adc`→`39d0e9b`, `080ef54`→`13dbbd9`,
  `8504570`→`249a260`, `2f8eb45`→`ce9849a` (redesain: token biru TVRI, sidebar
  232px, font Plus Jakarta Sans + OFL, Beranda riwayat gabungan QTableView +
  delegate, Review PDF+form, hover baris, label Indonesia). Lanjutan atas gap
  audit: token dipindah ke `design/tokens.json` (`7c29af2`) dan `ui/theme.py`
  membacanya (gagal keras dengan pesan jelas bila hilang; ikut dipaket di
  `packaging/ocr-arsip.spec`); skala huruf dipaksa 22/15/13/12 (+ display
  statistik 28/skor 24); jarak semua `setSpacing`/`setContentsMargins` di `ui/`
  dibulatkan ke kelipatan 4 (`0c55523`); tinggi baris tabel 52px lewat token
  `ROW_HEIGHT` dan tabel Tugas TU/Sekre kembali bisa difokus keyboard
  (`00147b1`); paginasi bersama `ui/widgets/pagination.py` dipakai Baris
  Tersimpan DIB; chip/pil memakai radius 999 dari token (`d36f635`). Test baru
  `tests/test_fase4_design_tokens.py` (9 test) termasuk render offscreen
  Beranda Terang/Gelap. Suite: 203 lulus, 1 warning.
  BELUM TERVERIFIKASI: tampilan pada perangkat asli 1366×768 skala 125%/150%
  (hanya render offscreen) dan persetujuan pengguna atas screenshot Terang &
  Gelap. Screenshot sementara: `/tmp/opencode/screenshots-fase4/beranda-{light,dark}.png`.
- 2027-01-01 Fase 5: `d23e79b` — Google OAuth Desktop (PKCE S256, tanpa client
  secret) + loopback `127.0.0.1` (`src/google_sheets.py`), scope `drive.file` +
  `spreadsheets` dengan parameter `trigger_onepick`; token/refresh token hanya
  di SecretStore (`src/google_credentials.py`), client ID & tautan spreadsheet
  boleh di `settings.json`. Penulisan langsung ke Google Sheets API v4
  (`modules/sekre/sheets_writer.py`): baris tujuan dihitung dari nomor terakhir,
  rumus KK/DIB dari `modules/sekre/formulas.py`, semua teks PDF/AI disanitasi
  (`src/sheet_sanitize.py`). `SekreService.sync_bundle_to_sheets` memakai API
  langsung bila Google terhubung dan jatuh ke Apps Script legacy bila belum
  (template tidak dihapus). Tab Pengaturan Sekre dapat Client ID, tautan
  spreadsheet, Hubungkan/Putuskan, dan uji akses. Test baru
  `tests/test_fase5_google_sheets.py` (11 test, transport HTTP palsu). Suite:
  214 lulus, 1 warning.
  BELUM TERVERIFIKASI: OAuth nyata ke Google, penulisan ke spreadsheet asli,
  dan Picker file (hanya tempel URL/ID); semuanya menunggu kredensial pengguna.
- 2027-01-01 Fase 6: pemisahan inti/UI. `main.py` kini hanya delegasi ke paket
  baru `desktop/` (`desktop/app.py`, `desktop/smoke.py` — smoke test pindah dari
  `core/ocr_smoke.py`). Paket `src/` dihapus; seluruh mesin pindah ke
  `core/engine/` (`jobs`, `pipeline`, `ocr_processor`, `dib_export`,
  `xlsx_exporter`, `validator`, `llm*`, `google_*`, `notifications`,
  `drive_fetcher`, `skills_store`, ...). Model & skema Sekre naik ke inti
  (`core/sekre_models.py`, `core/sekre_schema.py`) sehingga `core/db.py` tidak
  lagi mengimpor `modules` dan migrasi memakai SQLAlchemy Inspector (portable
  SQLite/PostgreSQL) alih-alih `PRAGMA table_info`. Halaman UI didaftarkan di
  `ui/module_pages.py`; `modules/*/module.py` hanya memanggil registry itu.
  Hack `IN_DOCKER` dibuang; `docker/` lama yang menunjuk `web/`/`run.py`
  dihapus. Dependensi dipisah: `requirements-core.txt` (tanpa PySide6),
  `requirements-desktop.txt`, `requirements-dev.txt`; `pyproject.toml` memakai
  extra `desktop`/`dev`; CI/release memakai `requirements-dev.txt`. Test baru
  `tests/test_fase6_architecture.py` (9 test, AST-based) dan
  `tests/test_fase6_dependencies.py` (4 test). Suite: 227 lulus, 1 warning.
  Catatan: `core/worker.py` masih memanggil `modules.sekre.service` untuk
  pipeline Sekre (dicatat sebagai pengecualian tunggal di test batas).
- 2027-01-01 Fase 7: server dasar. Paket baru `server/` (FastAPI + Jinja2 +
  static): `config.py` (env-only, tanpa rahasia di kode; SQLite ditolak kecuali
  opt-in uji), `models.py` (users/divisions/sessions/login_attempts, metadata
  terpisah dari desktop), `db.py`, `security.py` (Argon2id, hash token sesi
  SHA-256, CSRF, rate-limit 5 gagal/15 menit), `policies.py` (admin/uploader/
  viewer), `uploads.py` (validasi PDF: magic, 20 MB, 100 halaman,
  safe_filename), `app.py` (login/logout/home/upload, cookie HttpOnly
  SameSite=Lax Secure produksi, tanpa CORS, /docs dimatikan), `cli.py`
  (create-admin / create-secret-key / check-config). Skema versi portabel
  `core/server_schema.py` (tabel `schema_migrations`, bukan `PRAGMA
  user_version`) dengan divisi bawaan TU/Sekre/Humas. Dependensi:
  `requirements-server.txt` + extra `server` di pyproject (psycopg 3). Uji:
  `tests/test_fase7_{server_config,server_security,server_app,server_schema}.py`
  (29 test). Suite: 258 lulus. Catatan: penyimpanan/antrean unggah nyata dan
  HTMX penuh menyusul Fase 8; deploy menyusul Fase 9. BELUM TERVERIFIKASI di
  PostgreSQL nyata (uji memakai SQLite via opt-in OCR_ARSIP_SERVER_ALLOW_SQLITE).
- 2027-01-01 Fase 8: Sekre di server + service account. Berkas baru:
  `server/sekre_models.py` (tabel `sekre_jobs` dengan `division_id`, state
  queued/extracted/reviewed/synced/failed, `bundle_json`, field review
  terbatas `REVIEW_FIELDS`), `server/storage.py` (folder dokumen server +
  proteksi path traversal), `server/service_account.py` (JWT RS256 via
  `cryptography`, tukar token ke oauth2.googleapis.com, cache token, log hanya
  `client_email`, `__repr__` tidak memuat private key), `server/sheets_sync.py`
  (tulis KK/DIB memakai perancang baris desktop tetapi token service account).
  Rute baru: `GET /sekre`, `POST /sekre/jobs` (admin pilih divisi; non-admin
  terikat divisinya), `GET /sekre/jobs/{id}`, `POST /sekre/jobs/{id}/review`
  (action=save|sync). Batas divisi ditegakkan di server: pengguna hanya melihat
  divisinya, detail divisi lain 404, viewer tidak boleh unggah/review. Skema
  server naik ke versi 2 (tabel Sekre ditambahkan idempoten). Template:
  `sekre_list.html`, `sekre_detail.html`. Uji:
  `tests/test_fase8_{service_account,sekre_server,sheets_sync}.py` (29 test).
  Suite: 287 lulus. BELUM TERVERIFIKASI: (a) Google Sheets sungguhan — uji
  memakai `httpx.MockTransport`; (b) ekstraksi OCR di server — job berhenti di
  state `queued` karena worker server belum dijalankan (menyusul Fase 9/deploy).
- 2027-01-01 Fase 9: deploy, backup, restore, update, panduan. Berkas baru:
  `server/backup.py` (pg_dump/pg_restore format custom via argv list tanpa
  kata sandi di argumen — lewat PGPASSWORD; arsip tar.gz dokumen; penolakan
  path traversal saat extract dengan filter `data`; `prune --keep`;
  CLI `backup`/`restore`/`prune`), `deploy/PANDUAN-DEPLOY.md`,
  `deploy/README.md` (jadwal backup, uji restore berkala wajib, update rilis,
  pemulihan cepat), `deploy/server.env.example` (chmod 600, tanpa rahasia
  asli), unit systemd `ocr-arsip-server.service` (NoNewPrivileges/
  ProtectSystem=strict, loopback saja), timer worker (process-jobs tiap 2
  menit) dan backup harian 02:30, `deploy/nginx-ocr-arsip.conf` (HTTPS,
  client_max_body_size 21m, tanpa CORS). Uji:
  `tests/test_fase9_{backup,deploy_artifacts}.py` (19 test). Suite: 312 lulus.
  BELUM TERVERIFIKASI: pg_dump/pg_restore nyata, systemd, nginx+HTTPS, dan
  Google Sheets — perlu uji di server kantor sesuai panduan deploy.
- 2027-01-01 Screenshot akhir: UI Terang & Gelap diambil headless via
  `tools/screenshots.py` (PySide6 offscreen, `init_db` dipanggil dulu agar
  beranda bersih): `/tmp/opencode/screenshots-final/beranda-light.png` dan
  `beranda-dark.png`. Tombol tema memakai siklus
  terang→gelap→sistem (label berubah sesuai mode) — perilaku lama dipertahankan.

- 2027-01-01 Revisi pengguna (poin 3): `368eebc` — baris duplikat di dialog
  Tugas Baru dilewati dengan peringatan (`DILEWATI`), baris valid lain tetap
  dibuat (menggantikan blokir batch). Test `tests/test_fase2_duplicate_skip.py`
  (4 test). BELUM TERVERIFIKASI: keputusan ini menunggu konfirmasi akhir
  pengguna; perilaku lama memblokir batch sudah tidak dipakai.
- 2027-01-01 Revisi pengguna (poin 5): `fa7910f`, `c4ca8eb` — tanpa OAuth
  Client ID, tombol "Hubungkan Google" dan "Uji Akses Spreadsheet" nonaktif
  dengan pesan yang mengarahkan ke Apps Script; kartu Apps Script tetap
  aktif dan template tidak dihapus. Test `tests/test_fase5_google_gating.py`
  (5 test).
- 2027-01-01 Revisi pengguna (poin 6): `7bced39` — fixture
  `tests/fixtures/v0.2.0-ocr_arsip.db` dibuat dari tag `v0.2.0` (user_version
  3, data dummy) dan `tests/test_fase1_migrasi_v020.py` (3 test subprocess
  `init_db`) memverifikasi user_version 5, kolom baru, data lama, migrasi
  `documents`, dan idempotensi. Suite: 324 lulus.
- 2027-01-01 Revisi pengguna (poin 2): `tools/screenshots.py` diperluas —
  runtime sementara + data rekaan (job TU/Sekre beragam status, baris DIB,
  bundle KK/DIB, akun AI palsu, Telegram nonaktif, PDF rekaan) dan mengambil
  17 tampilan × 2 tema = 34 PNG ke `docs/screenshots/` (Beranda; Pengaturan
  Global 4 tab; TU Tugas/Review/Data/Pengaturan + bagian bawah; Sekre
  Tugas/Review/Data KK/DIB/Pengaturan + kartu Google; Humas). Perubahan kecil
  `ui/widgets/module_shell.py`: `set_current_tab` memancarkan `nav_changed`
  agar sorotan sidebar ikut berpindah. Suite tetap 324 lulus, ruff bersih.
- 2027-01-01 Revisi pengguna (poin 1): `.github/workflows/release.yml` —
  upload artifact kini juga berjalan untuk PR dan `workflow_dispatch`
  `build_only=true`, berisi `dist/OCRArsip/**` dan `releases/**` (`.deb`).
- 2027-01-01 Perbaikan CI (PR #4):
  - `ae48de3` `requirements-dev.txt` menyertakan `requirements-server.txt`
    agar test server (fastapi/argon2) terpasang di CI.
  - `a425e5b` `_atomic_copy` memakai handle tulis + `fsync` (di Windows
    handle `rb` menolak `fsync`), `server/db.py` meng-cache engine URL
    eksplisit dan `reset_server_state_for_tests` men-dispose semuanya,
    test server membersihkan engine sebelum folder sementara dihapus.
  - `5e6a247` test preview PDF menutup viewer sebelum folder sementara
    dihapus (handle PDF terkunci di Windows).
  - Packaging `packaging/ocr-arsip.spec`: tujuan data `design/tokens.json`
    diperbaiki menjadi folder `design` (sebelumnya membuat
    `_internal/design/tokens.json` sebagai direktori sehingga smoke build
    beku gagal).
- 2027-01-01 CI PR #4 lulus: lint, pr-title, Test ubuntu-22.04 dan
  windows-latest. Release PR (mode build-only, publish di-skip) lulus untuk
  `build (windows-latest, win-x64)` dan `build (ubuntu-22.04, linux-x64)`,
  `linux-arm64` juga sukses; `win-arm64` eksperimental tetap gagal dan
  diabaikan (`continue-on-error`). Artifact terunggah
  (`ocr-arsip-win-x64-v0.2.0`, `ocr-arsip-linux-x64-v0.2.0`,
  `ocr-arsip-linux-arm64-v0.2.0`).
- 2027-01-01 Revisi pengguna (poin 4): penjelasan systemd+nginx vs Docker
  Compose+Caddy ditulis di `docs/fase-1-9-ringkasan-laporan.md`; tidak ada
  perubahan kode deploy.

- 2027-01-01 CI PR #4 setelah revisi 4 poin (push `71ffe67`) lulus:
  - CI run https://github.com/rahmadwidiansyah/arsip/actions/runs/53088938463
    (lint, pr-title, Test ubuntu-22.04, Test windows-latest).
  - Release PR mode build-only (publish di-skip) run
    https://github.com/rahmadwidiansyah/arsip/actions/runs/53088938457 lulus;
    artifact `ocr-arsip-win-x64-v0.2.0` (238 MB),
    `ocr-arsip-linux-x64-v0.2.0` (701 MB),
    `ocr-arsip-linux-arm64-v0.2.0` (637 MB); `win-arm64` eksperimental gagal
    dan diabaikan (`continue-on-error`).
- 2027-01-01 Revisi pengguna (4 poin terbaru):
  - `c07dc51` — form "Sumber dokumen PDF" lama di tab Tugas Sekre dihapus
    (tanpa `source_edit`/`process_btn`/drag-drop); satu pintu lewat tombol
    header `＋ Tugas baru` (`NewJobDialog` modul `sekre`), retry lewat antrean
    (`retry_job`). Test `tests/test_phase4_sekre.py` diperbarui.
  - `403915e` — ikon menu/submodul aktif memakai warna kontras
    `sidebar_active_text` saat sidebar ciut, disinkronkan saat centang/tema
    berubah; test piksel ikon Terang/Gelap di `tests/test_phase1_ui.py`.
  - `a859520` — penulis Sheets: KK+DIB dalam **satu** `spreadsheets.batchUpdate`
    atomik (`updateCells` + `copyPaste` + `createDeveloperMetadata`); ID unik
    permintaan (developer metadata) membuat retry/klik ganda `deduplicated`
    tanpa tulis ulang; nomor agenda duplikat di `DISPOSISI` ditolak; dropdown
    + format disalin dari baris contoh (`PASTE_DATA_VALIDATION`/
    `PASTE_FORMAT`); `request_id` diteruskan service & server; test pembuktian
    di `tests/test_fase5_google_sheets.py` dan `tests/test_fase8_sheets_sync.py`.
    Suite: **328 lulus**, 1 warning, `ruff check .` bersih.
    BELUM TERVERIFIKASI ke Google sungguhan.
  - README, laporan, progres, dan body PR #4 ditandai server **eksperimental,
    belum siap dipakai** dan Fase 7–9 **sebagian** beserta daftar yang belum
    ada.

- 2027-01-01 Revisi pengguna (3 poin lanjutan) — commit `5ee4b99`:
  - `updateCells` tidak menyimpan apostrof pengaman: `_cell_data` menulis
    teks literal sebagai `stringValue` (`"-"` tetap `"-"`, `"=SUM(...)"`
    pengguna tetap teks); hanya rumus buatan aplikasi yang ditandai
    `_SheetFormula` menjadi `formulaValue`.
  - Baris contoh dropdown/format tetap: bawaan **baris 2** (`DISPOSISI`) dan
    **baris 17** (`Master DIB`), bisa diubah di Pengaturan Sekre
    (`sekre_sheet_kk_example_row` / `sekre_sheet_dib_example_row`, spin box di
    kartu Default Nilai Sekre) dan diteruskan lewat service & server.
  - Ekspor XLSX dan TSV: sanitasi tidak memberi apostrof pada placeholder
    `"-"` (tetap `"-"`, bukan `"'-"`); pemicu rumus lain tetap diamankan.
  - Test baru: `test_fase5_google_sheets.py` (literal `"-"`/`"="` di
    `updateCells`, baris contoh 2/17 + custom + settings), `test_phase2_tu.py`
    (XLSX & TSV `"-"`), `test_phase4_sekre.py` (TSV `"-"` + simpan/muat
    pengaturan baris contoh). Suite: **331 lulus**, 1 warning,
    `ruff check .` bersih. Screenshot pengaturan diperbarui (`c01905f`).

- 2027-01-01 Revisi pengguna (3 poin Google) — commit `fd9830b`:
  - **Client secret OAuth** (`SECRET_GOOGLE_CLIENT_SECRET` di SecretStore)
    dikirim pada `exchange_authorization_code` dan `refresh_access_token`
    (Google menolak dengan `client_secret is missing` tanpa itu). Refresh
    otomatis `get_access_token` memakai kredensial efektif
    (`resolve_client_credentials`).
  - **`trigger_onepick` dihapus** dari URL otorisasi, kode, UI, dan docs;
    dokumentasi resmi OAuth 2.0 Desktop tidak mendefinisikan parameter itu.
  - **Kredensial ditanam saat build** dari GitHub Secrets
    `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` lewat
    `packaging/embed_google_credentials.py` → `core/engine/_google_build_config.py`
    (diabaikan `.gitignore`, tidak di-commit, tidak dicetak ke log; workflow
    Release memeriksa kedua hal). Isian Client ID/secret di Pengaturan Sekre
    jadi **opsi lanjutan** yang menimpa bawaan build (secret hanya
    ditambahkan bila diisi; tidak pernah pre-filled). Kalau keduanya kosong
    (tanpa build dan tanpa isian), tombol Google nonaktif dan jalur Apps
    Script tetap dipakai.
  - Test baru/perubahan: `tests/test_fase5_google_sheets.py` (secret dikirim
    saat tukar & refresh, secret hanya di SecretStore, bawaan build + timpa,
    nonaktif tanpa kredensial, skrip build tidak mencetak nilai, URL tanpa
    `trigger_onepick`) dan `tests/test_fase5_google_gating.py` (gating dua
    kredensial, bawaan build, UI simpan secret, `connect_google` meneruskan
    secret). Suite: **340 lulus**, 1 warning, `ruff check .` bersih.
    Screenshot diperbarui.
- 2027-01-01 Ikon aplikasi baru (`ready.png` 512px): satu sumber
  `ui/assets/app-icon.png` (ikut paket PyInstaller lewat `ui/assets`), diturunkan
  jadi `packaging/ocr-arsip.ico` (16/24/32/48/64/128/256 untuk exe Windows) dan
  `packaging/ocr-arsip.png` (256px, hicolor Linux di nfpm). `desktop/app.py`
  memasangnya sebagai window icon (`setWindowIcon`), `packaging/ocr-arsip.svg`
  lama dihapus. Test baru `tests/test_fase4_app_icon.py` (4 test). Suite:
  **344 lulus**, 1 warning, `ruff check .` bersih.

- 2027-01-01 Perbaikan UI Google (rilis v0.3.2, lanjutan keluhan AppImage
  v0.3.1): koneksi Google dipindah ke **Pengaturan Global → Tampilan, OCR dan
  Data** (`ui/widgets/google_connection.py`, `GoogleConnectionCard`). Form
  Client ID/secret **tidak lagi ditampilkan** karena kredensial ditanam saat
  build dari GitHub Secrets; form hanya muncul pada build tanpa kredensial
  (dev/lokal). Kartu di Pengaturan Sekre kini hanya ringkasan status + tombol
  "Buka Pengaturan Global" (menghapus `google_client_edit`,
  `google_secret_edit`, `connect_google`, `test_google_access`,
  `save_google_config`, `disconnect_google` dari `settings_tab.py`).
  Penyebab "crash" saat klik "Hubungkan Google": `LoopbackServer.wait_result`
  (busy-wait hingga 180 dtk) dijalankan di thread GUI sehingga jendela
  membeku; kini seluruh alur OAuth + uji akses berjalan di thread latar
  (`submit_task`) dengan `on_error`, dan `state` OAuth benar-benar diisi
  (`expected_state`) sehingga callback tidak selalu ditolak. Gating tombol
  memakai cache kredensial per `refresh()` agar `textChanged` tidak menyentuh
  SecretStore tiap ketikan. Test `tests/test_fase5_google_gating.py` ditulis
  ulang (16 test: penempatan, form tersembunyi, thread latar, error aman,
  Apps Script tetap aktif). Suite: **351 lulus**, `ruff check .` bersih.
  BELUM TERVERIFIKASI: OAuth/Sheets Google sungguhan di mesin pengguna.

## Status akhir sesi (2027-01-01)

- Fase 1–6 selesai; **Fase 7–9 sebagian** (server **eksperimental, belum siap
  dipakai**). Branch `feat/fase-1-sampai-9`; suite penuh **328 test lulus**
  (Linux), `ruff check .` bersih. CI Windows + Linux dijalankan ulang setelah
  push revisi terbaru (catatan hasil di bawah).
- Screenshot akhir semua halaman (Terang/Gelap) ada di `docs/screenshots/`
  (34 berkas). Dapat dibuat ulang dengan
  `QT_QPA_PLATFORM=offscreen .venv/bin/python -m tools.screenshots --out docs/screenshots`.
- Branch di-push ke `origin`; PR **DRAFT**:
  https://github.com/rahmadwidiansyah/arsip/pull/4 (tidak di-merge).
- CI PR (revisi terbaru):
  https://github.com/rahmadwidiansyah/arsip/actions/runs/53088938463
  (lint, pr-title, test Linux + Windows).
- Build-only Windows/Linux (Release PR, publish di-skip):
  https://github.com/rahmadwidiansyah/arsip/actions/runs/53088938457
  - artifact `ocr-arsip-win-x64-v0.2.0` (238 MB)
  - artifact `ocr-arsip-linux-x64-v0.2.0` (701 MB)
  - artifact `ocr-arsip-linux-arm64-v0.2.0` (637 MB)
  - `win-arm64` eksperimental gagal (diabaikan, `continue-on-error`).
- Ringkasan TERVERIFIKASI vs BELUM TERVERIFIKASI ada di
  `docs/fase-1-9-ringkasan-laporan.md` dan `deploy/README.md`.
