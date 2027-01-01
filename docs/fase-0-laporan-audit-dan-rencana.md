# Laporan Fase 0 — Audit, Uji Mekanisme Update, dan Rencana Teknis

Tanggal: 1 Januari 2027  
Status: **disetujui dengan koreksi** (1 Januari 2027). Fase 0 dijalankan read-only — tidak ada kode, konfigurasi, atau data aplikasi yang diubah; `data/`, `.env`, dan `referensi/` tidak disentuh.

---

## 1. Kesimpulan Singkat

1. **Baseline `main` adalah v0.2.0 (`6bbf142`)**. Branch aktif `feat/setup-permodul-redesign-ui` (`2f8eb45`) sudah berisi calon implementasi Fase 1, Fase 2, dan redesain UI sekaligus — **belum boleh di-merge apa adanya** karena mencampur fase dan masih ada gap acceptance.
2. **Suite test saat ini lulus: 169 passed, 1 warning** (dijalankan dengan database/runtime terisolasi di `/tmp/opencode/phase0-xdg`).
3. **Kriteria 5.1 (preview permanen)** sebagian besar sudah diimplementasikan dan teruji, tetapi ada celah keandalan: kegagalan migrasi dokumen lama ditelan diam-diam dan kegagalan penyimpanan dokumen per-kode `except: pass`.
4. **Kriteria 5.2 (form bersama + antrean Sekre)** sudah terbentuk, tetapi **nama tugas tertimpa** oleh pipeline/worker dan **nomor berkas pilihan pengguna diabaikan untuk Sekre**; baris file lokal juga belum punya kolom nama/no. berkas.
5. **Mekanisme update belum teruji end-to-end di perangkat asli** dan audit kode menemukan bug nyata: tombol **Batal** pada dialog review belum disimpan tetap memicu unduhan, pembaruan UI progres dipanggil dari thread latar, dan penerapan update/restart dijalankan dari thread pool Qt.
6. **Struktur target belum ada**: `desktop/`, `server/`, `design/tokens.json`, `deploy/` belum ada; `src/` masih dipakai bersama; masih ada pelanggaran batas impor `core/`/`modules/`; `docker/` lama menunjuk folder yang sudah tidak ada.
7. **Acuan visual Fase 4 adalah `referensi/sampel-ui.html`** (dikonfirmasi pengguna), dengan **sidebar mengikuti modul**. `referensi/ui/contoh.jpg` tidak ada di workspace.

---

## 2. Kondisi Repository Saat Ini

| Hal | Kondisi |
|---|---|
| `main` | `6bbf142`, tag `v0.2.0` |
| Branch aktif | `feat/setup-permodul-redesign-ui`, HEAD `2f8eb45`, working tree bersih |
| Isi branch aktif dibanding `main` | 49 file, +6771/−1309; 6 commit: |
| | `8198a95` fix: dokumen permanen (calon Fase 1) |
| | `b7acf25` feat: form bersama + antrean Sekre (calon Fase 2) |
| | `13a6adc`, `080ef54`, `8504570`, `2f8eb45` redesain + audit UI |
| `main` vs origin | Sinkron; belum ada push/merge dari branch aktif |
| Struktur sekarang | `core/`, `modules/{tu,sekre,humas}`, `src/` (36 file), `ui/`, `apps_script/`, `packaging/`, `docker/`, `skills/`, `docs/` |
| Belum ada | `desktop/`, `server/`, `design/`, `deploy/` |
| File lama bermasalah | `docker/Dockerfile` dan `docker/entrypoint.sh` masih menunjuk `web/`, `run.py`, `src.worker` yang sudah tidak ada |
| Rilis GitHub | Terbaru `v0.2.0` (19 aset, termasuk `.deb amd64/arm64`, `SHA256SUMS`, AppImage, Setup Windows); `v0.1.1` dan `v0.1.0` belum punya `.deb`/`SHA256SUMS` |
| Visual reference | `referensi/sampel-ui.html` (acuan disetujui, sidebar mengikuti modul); `referensi/ui/contoh.jpg` tidak ada |

---

## 3. Hasil Audit per Area

### 3.1 Mekanisme Update Saat Ini

**Yang sudah ada:**
- Windows/AppImage: Velopack 1.2.161 (versi paket Python dikunci sama dengan `vpk`), `GithubSource` tanpa token, `run_velopack_startup()` dipanggil paling awal di `main.py`, cek otomatis saat buka + tiap 6 jam, banner `UpdateBanner` dengan aksi “Update sekarang / Nanti / Lihat perubahan”.
- Linux `.deb`: deteksi `/usr/share/ocr-arsip/install-method` atau lokasi `/opt/ocr-arsip`, cek GitHub Releases, unduh `.deb` sesuai arsitektur, verifikasi `SHA256SUMS`, pasang via `pkexec dpkg -i`, lalu restart.
- Guardrail: job berjalan ditunda sampai selesai; banner “Nanti” hilang sampai aplikasi dibuka lagi; gagal unduh menampilkan “Coba lagi”.
- CI rilis: test → semantic-release → build matrix Windows/Linux x64 + ARM eksperimental → `vpk pack` → smoke build → build `.deb` → uji pasang `.deb` + `--smoke` → unggah ke draft → buat `SHA256SUMS` → terbitkan paling akhir.

**Bug/kekurangan yang ditemukan dari audit kode:**
1. **Tombol Batal tidak membatalkan update** — di `ui/main_window.py` `_on_update_requested()`, bila `_unsaved_review_prompt()` mengembalikan `False` (pengguna pilih Batal), alur tetap jatuh ke `_start_update_download()`.
2. **Pembaruan progres dari thread latar** — callback `progress` memanggil `UpdateBanner.show_download_progress()` langsung dari worker thread, bukan lewat signal utama Qt.
3. **Apply/restart berjalan di thread pool** — `submit_task(apply_step, ...)` menjalankan `apply_and_restart()` di thread latar; untuk `.deb` ini memanggil `os.execv` dari thread non-utama, dan untuk Velopack penerapan update/restart sebaiknya dijalankan dari alur utama setelah UI ditutup.
4. **Jalur “tunda karena job” melewati cek review belum disimpan** — saat job selesai, `on_jobs_finished_check()` langsung memanggil `_start_update_download()` tanpa memeriksa review yang mungkin masih terbuka.
5. **`.deb` belum pernah punya rilis lama untuk diuji upgrade nyata** — `v0.1.x` tidak punya `.deb`; jalur `.deb` selama ini hanya teruji lewat mock unit test.
6. **Velopack di Linux (AppImage) belum terbukti di perangkat asli**; ARM64 berstatus eksperimental dan belum diuji.
7. **Test updater hanya mock** (`tests/test_updater.py`, 14 test) — tidak ada test untuk bug Cancel di atas maupun thread safety.

**Catatan verifikasi live (read-only, sudah dijalankan):**
- Release terbaru terbaca `v0.2.0`, draft=False, prerelease=False.
- `ocr-arsip_0.2.0_amd64.deb` ada (308.185.124 byte); checksum dari `SHA256SUMS` (`03df9ef26e…`) **cocok** dengan `digest` aset GitHub.
- Updater dari source mengembalikan `supported=False` sesuai rancangan; pemanggilan Velopack langsung dari interpreter non-terpasang gagal dengan pesan “application is not properly installed” — sesuai harapan, bukan kegagalan rilis.

**Status uji update:**

| Sudah terverifikasi | Belum terverifikasi |
|---|---|
| Logika versi, checksum, arsitektur, deteksi `.deb`, mock `pkexec`, mock restart, smoke mode | Upgrade terpasang → versi baru di Windows asli |
| Metadata rilis live v0.2.0 + kecocokan SHA256 | Upgrade terpasang → versi baru di Linux AppImage asli |
| CI membangun `.deb`, memasang, dan menjalankan `--smoke` di runner | Upgrade `.deb` nyata (termasuk dialog `pkexec`, restart, data tetap aman) |
| — | Perilaku GUI update pada perangkat asli (banner, progres, Cancel, guard review/job, gagal checksum/offline) |

**Matriks uji yang dibutuhkan sebelum Fase 1:**
- **Windows x64**: pasang v0.1.1/v0.1.0 Setup → update ke v0.2.0 (menguji alur rilis yang ada). Untuk menguji kode updater v0.2.0 terhadap versi lebih baru, perlu rilis/feed uji terkontrol.
- **Linux AppImage**: jalankan v0.1.x → update ke v0.2.0; lalu verifikasi v0.2.0 terhadap versi lebih baru.
- **Linux `.deb`**: pasang v0.2.0 → verifikasi cek “sudah versi terbaru”; upgrade nyata v0.2.0 → rilis berikutnya setelah perbaikan updater; uji batal `pkexec`, offline, checksum salah, dan data (`data/ocr_arsip.db`, `documents/`) tetap utuh.

---

### 3.2 Audit Calon Fase 1 — Dokumen Permanen & Preview (5.1)

**Sudah ada dan teruji (8 test di `tests/test_phase7_documents.py`):**
- Tabel `documents` + penyimpanan berkas content-addressed di `<runtime>/documents/<sha256>.pdf`, hanya path relatif di DB.
- Resolver `resolve_document`, `relink_document`, `redownload_document` (khusus Drive), pesan “tidak ditemukan” + tawaran tautkan ulang/unduh ulang.
- Migrasi data lama (`jobs`, `review_corrections`, `dib_rows`, `sekre_bundles`) ke `document_id`; menemukan cache lama atau menandai hilang.
- Cleanup job selesai mempertahankan dokumen yang masih dirujuk dan menghapus yang tidak dirujuk; backup/restore menyertakan `documents/` secara rekursif.
- Input PDF lokal disalin permanen saat job dibuat; pipeline TU dan Sekre menyimpan dokumen hasil unduhan/OCR; preview TU/Sekre/Beranda/Data memakai resolver yang sama.
- Acceptance test membuktikan preview tetap tampil setelah file asli dihapus, service dibuat ulang (simulasi buka ulang), dan cleanup dijalankan; tombol relink/redownload tersambung di kedua tab Review.

**Gap yang perlu diselesaikan di PR Fase 1 (jangan merge branch apa adanya):**
1. Di `core/db.py`, pemanggilan `migrate_legacy_documents()` dan `sekre_service.ensure_tables()` dibungkus `try/except` di dalam langkah migrasi. Jika gagal, exception ditelan tetapi `user_version` tetap naik — tidak memicu restore backup dan tidak mencoba ulang. Ini melemahkan jaminan migrasi.
2. Di `src/pipeline.py` dan `modules/sekre/service.py`, kegagalan `store_document_from_file` ditelan tanpa log; job lanjut dengan `document_id` kosong sehingga preview bergantung lagi pada cache sementara. Perlu log/error yang jelas, minimal tidak silent.
3. Fallback preview membaca cache langsung hanya untuk data tanpa `document_id`; setelah migrasi seharusnya tidak terjadi. Perlu test migrasi dari DB v0.2.0 nyata (bukan hanya DB uji), termasuk restart kedua.
4. Penulisan dokumen ganda (saat buat job lokal lalu disimpan lagi oleh worker) perlu dipastikan aman/dedup dan tidak menimpa metadata nama asli.

---

### 3.3 Audit Calon Fase 2 — Form Bersama & Antrean Sekre (5.2)

**Sudah ada dan teruji (12 test di `tests/test_phase8_shared_queue.py`):**
- Satu widget `ui/widgets/new_job_dialog.py` untuk TU dan Sekre (TU memakai re-export kompatibilitas).
- Campuran tautan Drive + PDF lokal, maksimal 10 entri, tempel banyak tautan sekaligus, drag & drop PDF lokal, validasi per baris, kegagalan sebagian tidak membatalkan baris valid.
- Kolom `module` pada `jobs` (default `tu` untuk data lama), filter per modul, cleanup per modul, recovery global.
- Worker yang sama memproses job Sekre (`module='sekre'`) melalui pipeline Sekre, menyimpan bundle, lalu review; antrean Sekre ditampilkan di tab Tugas.
- Pemilih nama & nomor berkas per baris tautan sudah ada di UI, dan `no_berkas_override` tersimpan di job.

**Gap yang perlu diselesaikan di PR Fase 2:**
1. **Nama tugas pengguna tertimpa**: `src/pipeline.py` (TU) dan `core/worker.py` (Sekre) memanggil `update_job(..., name=display_name)` sehingga nama opsional dari dialog hilang setelah diproses.
2. **`no_berkas_override` diabaikan untuk Sekre**: `_run_sekre_pipeline` memanggil `sekre_service.process_pdf(...)` tanpa meneruskan override, dan `process_pdf` meng-hardcode `no_berkas_override=""`.
3. **Baris file lokal belum punya input nama & no. berkas per baris** — saat ini hanya daftar nama file.
4. **Duplikat di dialog memblokir seluruh batch** (tombol Buat Tugas dinonaktifkan sampai duplikat dihapus), berbeda dari semangat “validasi/gagal per baris”; perlu diselaraskan atau dikonfirmasi perilaku yang diinginkan.
5. Test belum memverifikasi nama tugas dan no. berkas override sampai ke hasil proses.

Kesimpulan: kerangka besar 5.2 sudah benar, tetapi belum memenuhi acceptance “nama tugas & nomor berkas opsional per baris” secara end-to-end.

---

### 3.4 Audit Fase 3–6 dan Kesenjangan UI

| Area | Kondisi sekarang | Gap terhadap rencana induk |
|---|---|---|
| Fase 3 setup per modul | Wizard awal global 3 langkah (akun AI, tes koneksi, impor master TU), muncul hanya jika belum ada akun AI dan belum selesai. Pengaturan TU dan Sekre ada di tab masing-masing. Peringatan master hanya di TU. | **Akun AI, model, dan routing tetap GLOBAL** di Pengaturan (bukan bagian setup TU). Belum ada alur setup per modul yang lengkap/terpisah; Sekre belum punya setup awal terpadu; wizard masih global. Detail aturan bisnis harus diambil dari dokumen/master, bukan dikarang. |
| Fase 4 UI | 20 temuan audit UI lama sudah diperbaiki (169 test, kontras ≥4.5:1 teruji, palet Terang/Gelap sesuai sampel, font Plus Jakarta Sans + OFL ada dan ikut terpaket, sidebar kontekstual 232px, Home `QTableView` + delegate + riwayat per hari, Review PDF+form bersebelahan, hover baris, label Indonesia). | `design/tokens.json` belum ada (token masih di `ui/theme.py`); skala font masih 12/13/14/15/20/22/24/28 + inline 16 (target 22/15/13/12); spacing belum seragam ×4; sebagian besar tabel masih `QTableWidget` (bukan `QTableView` + delegate), tinggi baris belum 52px (TU 44/54, DIB 34), paginasi baru di DIB TU; state loading belum konsisten; `NoFocus` pada tabel Tugas TU/Sekre mengurangi akses keyboard; kesiapan 1366×768 pada skala 125%/150% belum terverifikasi; acuan visual `referensi/sampel-ui.html` dengan sidebar mengikuti modul. |
| Fase 5 Google + spreadsheet | Integrasi Sekre masih **Apps Script legacy** (`modules/sekre/sheets_client.py`, template `apps_script/sekre_api_template.gs`, URL di settings + token di SecretStore — token tidak bocor ke `settings.json`). Drive diunduh via tautan publik `httpx`, belum OAuth. Sanitasi formula XLSX/TSV sudah ada di `src/normalization.py`. | Belum ada OAuth Desktop app + PKCE loopback, scope `drive.file` + `trigger_onepick`, Google Sheets API baca/tulis langsung, maupun pembuktian percobaan kecil sebelumnya. Perlu rencana penggantian Apps Script dan pengujian keamanan formula. |
| Fase 6 batas inti/UI | Ditemukan pelanggaran impor: `core/ocr_smoke.py` impor PySide6/ui; `modules/*/module.py` impor halaman UI; `core/*` dan `modules/*` masih banyak impor `src.*`; `core/db.py` impor `modules.sekre.service`; `modules/*` impor `src.*`. Tidak ada test batas arsitektur. | Belum ada pemisahan `src/` → `core/`, belum ada test larangan impor, belum ada dependensi terpisah. |
| Dependensi | Satu daftar di `requirements.txt` + `pyproject.toml` (PySide6, keyring, onnxruntime, pymupdf, rapidocr, pillow, openpyxl, sqlalchemy, cryptography, httpx, platformdirs, velopack, pytest). Tidak ada dependensi server. | Belum dipisah inti/desktop/server; spec PyInstaller masih mengecualikan fastapi/uvicorn/pydantic. |
| Fase 7–9 server/deploy | Belum ada `server/`, `deploy/`. Skema/migrasi masih SQLite-centric: `PRAGMA user_version` di `core/schema.py`, `PRAGMA table_info` di `SekreService.ensure_tables()`, hack `IN_DOCKER` di `core/db.py`; `docker/` lama rusak. | Perlu server FastAPI + Jinja2/HTMX/PDF.js, PostgreSQL, satu skema/migrasi portable SQLite+PostgreSQL, auth Argon2 + cookie aman + CSRF + rate-limit, service account, dan deploy/backup/restore/update. |
| Fase 10 Humas | Placeholder “Segera hadir”. | Menunggu format dari pengguna. |

**Keamanan saat ini:** SecretStore/keyring + vault lokal sudah memisahkan token dari `settings.json`; CI build memeriksa kebocoran data internal/pola API key; sanitasi formula sudah ada. Kontrol keamanan server (auth, sesi, CSRF, rate limit, CORS, isolasi PostgreSQL, validasi PDF/halaman/ukuran) belum ada karena server belum dibangun.

---

## 4. Rencana Teknis per Fase

Prinsip: **satu fase per PR**, branch baru dari `main` berurutan, commit `fix:`/`feat:`/`refactor:` sesuai fase, merge hanya atas persetujuan (merge ke `main` menerbitkan rilis). Branch `feat/setup-permodul-redesign-ui` saat ini dipertahankan sebagai referensi — commit-nya dipakai ulang secara selektif, bukan di-merge utuh.

### Fase 0 — Audit, uji update, rencana (selesai, disetujui dengan koreksi)
- Hasil: laporan ini.
- Tidak ada perubahan kode aplikasi.
- Keputusan pengguna dan checklist uji perangkat ada di bagian 6 dan 8.

### Pra-Fase 1 — Perbaikan & uji nyata mekanisme update (`fix:`, disetujui)
Dikerjakan sebagai PR `fix:` terpisah sebelum Fase 1, karena update terpasang→baru wajib terverifikasi sebelum Fase 1 dan bug update di atas perlu diperbaiki lebih dulu.
- Perbaiki 4 bug 3.1: Cancel review benar-benar membatalkan; progres unduhan ke UI lewat signal thread-safe; apply/restart dari alur utama setelah UI ditutup; jalur tunda-job tetap memeriksa review belum disimpan. Masing-masing dengan test.
- `.deb`: pemasangan memakai `pkexec` + `apt-get install -y <path>` (setara `apt install ./file.deb`; CLI stabil untuk skrip) agar dependensi ikut terpasang, dengan `DEBIAN_FRONTEND=noninteractive` lewat `env` karena `pkexec` membersihkan environment; fallback `dpkg -i` bila `apt-get` tidak tersedia. CI juga menguji `.deb` via `apt-get install`.
- Uji di perangkat asli oleh pengguna: Windows, AppImage, `.deb` (checklist bagian 8). Setelah PR di-merge dan rilis v0.2.1 terbit, uji v0.2.0 → v0.2.1 (mekanisme rilis lama). Uji perbaikan dilakukan pada v0.2.1 → rilis Fase 1.
- Catatan: merge `fix:` ke `main` menerbitkan rilis baru (`v0.2.1`).

### Fase 1 — Preview & pembersihan (`fix:`)
- Branch dari `main`; ambil ulang `8198a95` sebagai referensi.
- Perbaiki gap 3.2: migrasi dokumen tidak boleh ditelan (kegagalan harus memicu restore/laporan), kegagalan simpan dokumen dilaporkan, tambah test migrasi dari DB v0.2.0 dan restart berulang.
- Acceptance 5.1: preview tetap tampil setelah file asli dihapus, aplikasi dibuka ulang, dan pembersihan dijalankan; relink/redownload berfungsi; backup/restore menyertakan dokumen.
- Jalankan full test, laporkan terverifikasi vs belum, berhenti.

### Fase 2 — Form bersama & antrean Sekre (`feat:`)
- Branch setelah Fase 1; ambil ulang `b7acf25` sebagai referensi.
- Perbaiki gap 3.3: pertahankan nama tugas pengguna (pisahkan nama file asli), teruskan `no_berkas_override` ke pipeline Sekre, tambah input nama/no. berkas untuk baris file lokal bila disepakati, selaraskan perilaku duplikat per baris, tambah test end-to-end nama & no. berkas.
- Pastikan Sekre berjalan lewat antrean/worker yang sama dengan kolom `module`.
- Full test, laporan, berhenti.

### Fase 3 — Setup per modul (`feat:` / sesuai konvensi)
- **Akun AI, model, dan routing tetap GLOBAL** di Pengaturan, bukan bagian setup TU.
- Memindahkan/menyempurnakan wizard menjadi setup per modul: TU (master referensi, skill, kebutuhan TU) dan Sekre (pengaturan dasar yang sudah ada) tanpa aturan bisnis karangan.
- Peringatan master tetap hanya TU; status setup tersimpan per modul; jalur lewati tetap tersedia.
- Test UI + laporan, berhenti.

### Fase 4 — Redesain UI (`feat:`)
- Branch dari hasil Fase 3; gunakan commit UI branch lama sebagai referensi, bukan merge utuh.
- Keluarkan token ke `design/tokens.json`; skala font 22/15/13/12; spacing ×4; radius kartu 16/kontrol 10/chip penuh; sidebar kontekstual 232px; tabel `QTableView` + delegate, header berwarna, baris 52px, paginasi; Beranda riwayat gabungan per hari; Review PDF+form bersebelahan per dokumen; state kosong/muat/gagal; akses keyboard; kontras ≥4.5:1; mode Terang tanpa bidang besar `#FFFFFF`.
- Verifikasi 1366×768 pada 125% dan 150%.
- Wajib screenshot Terang & Gelap untuk persetujuan pengguna sebelum merge.
- Full test, laporan, berhenti.

### Fase 5 — Google + tulis spreadsheet (`feat:`)
- **Bukti percobaan kecil lebih dulu** (Desktop OAuth + PKCE loopback, scope `drive.file` + `trigger_onepick`, baca/tulis file Sheet terpilih) sebelum implementasi produksi.
- Ganti integrasi Apps Script legacy dengan Google Sheets API langsung; token/refresh token hanya di SecretStore/keyring, tidak pernah ke file/log/browser.
- Sanitasi teks PDF/AI agar tidak pernah menjadi rumus di Sheets/TSV/XLSX.
- Test dengan fake/mock; uji nyata terbatas; laporan, berhenti.

### Fase 6 — Pisahkan inti dari UI (`refactor:` / `fix:` bila perlu)
- Pindahkan `src/` → `core/` bertahap; entry point ke `desktop/`; pecah dependensi inti/desktop/server.
- Hilangkan pelanggaran impor: `core/ocr_smoke.py` ke UI, `modules/*/module.py` impor halaman UI, `core/db.py` impor service Sekre, ketergantungan bolak-balik `core`/`modules` ↔ `src`.
- Tambah test batas arsitektur otomatis; hapus `docker/` lama yang rusak; pastikan perilaku tetap sama.
- Full test, laporan, berhenti.

### Fase 7 — Server dasar (mulai hanya setelah desktop dipakai di kantor & diminta pengguna)
- `server/` FastAPI + Jinja2 + HTMX + PDF.js; PostgreSQL; satu model skema & migrasi portable SQLite+PostgreSQL (ganti `PRAGMA user_version`/`PRAGMA table_info` dengan tabel versi migrasi).
- Login/peran/divisi, Argon2, cookie HttpOnly/Secure/SameSite, CSRF, rate-limit login, tanpa CORS `*`, PostgreSQL tidak terbuka, validasi PDF/ukuran/halaman, admin pertama lewat perintah server.
- Test & deploy dasar; laporan, berhenti.

### Fase 8 — Server Sekre + service account
- Sekre di server: antrean, form/review, tulis spreadsheet lewat service account (kredensial di luar browser, tidak di log).
- Batasan divisi (data divisi lain hanya admin), hak akses per peran; test & laporan, berhenti.

### Fase 9 — Deploy, backup, restore, update, panduan
- `deploy/` untuk PC kantor, systemd/konfigurasi, backup/restore PostgreSQL + dokumen, update rilis, panduan pengguna/admin, uji restore berkala.

### Fase 10 — Humas
- Dikerjakan setelah format Humas tersedia dari pengguna; sampai saat itu tetap placeholder.

---

## 5. Risiko Utama

1. **Rilis tidak sengaja terbit** setiap merge `fix:`/`feat:` ke `main` — semua perbaikan harus lewat PR fase yang disetujui.
2. **Update belum terbukti di perangkat asli** dan `.deb` belum pernah mengalami siklus upgrade nyata.
3. **Branch WIP mencampur Fase 1, 2, 4** — merge utuh akan menerbitkan rilis berisi perubahan lintas fase yang belum diverifikasi.
4. **Migrasi dokumen lama** berisiko silent-partial; harus diuji dengan salinan DB v0.2.0 nyata.
5. **UI belum memenuhi target tabel/aksesibilitas/skala 1366×768 125–150%**; screenshot persetujuan wajib sebelum merge Fase 4.
6. **Skema SQLite-centric** akan menghambat PostgreSQL; harus disentralkan sebelum Fase 7.
7. **Apps Script legacy** masih menjadi jalur tulis Sheets dan akan digantikan; jangan menambah ketergantungan baru padanya.

---

## 6. Keputusan Pengguna & Asumsi Terbuka

**Keputusan pengguna (1 Januari 2027):**
1. Laporan Fase 0 **disetujui dengan koreksi**: akun AI, model, dan routing tetap **GLOBAL** (bukan setup TU); parameter pemilih file adalah **`trigger_onepick`**.
2. Acuan UI: **`referensi/sampel-ui.html`**, dengan **sidebar mengikuti modul**.
3. Perbaikan updater dikerjakan sebagai **PR `fix:` terpisah sebelum Fase 1**.
4. Branch WIP (`feat/setup-permodul-redesign-ui` dan branch WIP lain) disimpan sebagai referensi; **branch baru per fase dibuat dari `main`**.
5. Uji di perangkat asli dijalankan **pengguna**; checklist ada di bagian 8.

**Asumsi terbuka (ditandai di rencana):**
1. Spreadsheet yang dipakai adalah Google Sheet asli.
2. PDF sumber berupa tautan Google Drive publik atau file lokal.
3. Server kantor berjalan di PC kantor.
4. Antarmuka web server memakai HTMX.
5. Data divisi lain hanya dapat diakses admin.
6. Format Humas belum tersedia — Fase 10 menunggu.

---

## 7. Status Penutup Fase 0

- **Terverifikasi:** kondisi git v0.2.0, 169 test lulus, audit Fase 1/2/4/6, pelanggaran batas impor, 14 test updater lulus, metadata rilis v0.2.0 live, kecocokan SHA256 `.deb` dengan `digest` GitHub, CI build/install smoke `.deb`.
- **Belum terverifikasi:** upgrade nyata terpasang→baru di Windows dan Linux, AppImage/Velopack di perangkat asli, `pkexec`/restart `.deb`, perilaku GUI update pada perangkat asli, kesiapan 1366×768 125%/150%.
- **Fase 0 selesai.** Tidak ada perubahan kode pada Fase 0; tindak lanjut dilakukan di PR updater terpisah.

---

## 8. Checklist Uji Update di Perangkat Asli (dijalankan pengguna)

Persiapan singkat (semua platform): cadangkan/config uji berisi 1 tugas selesai, 1 review dengan perubahan belum disimpan, dan 1 PDF yang sudah diproses. Catat versi awal.

**Tahap A — setelah v0.2.1 terbit: uji mekanisme rilis v0.2.0 → v0.2.1** *(v0.2.0 masih memakai kode updater lama; ini menguji jalur rilis, bukan perbaikan)*
- **Windows (Setup x64)**: pasang v0.2.0 → buka app → banner v0.2.1 muncul → `Update sekarang` → unduh dan restart → versi tampil 0.2.1; data dan pengaturan utuh. Cek `Nanti` menyembunyikan banner sampai app dibuka ulang.
- **AppImage (x64)**: jalankan v0.2.0 → banner v0.2.1 → update dan restart → versi 0.2.1; data di folder data pengguna utuh.
- **`.deb` (amd64)**: `dpkg -l ocr-arsip` menunjukkan 0.2.0 → buka app → banner v0.2.1 → `Update sekarang` → masukkan sandi `pkexec` → `dpkg -l` menunjukkan 0.2.1 dan app terbuka kembali; data utuh.

**Tahap B — setelah rilis Fase 1 terbit: uji perbaikan dari v0.2.1 → rilis Fase 1**
- **Windows & AppImage**:
  - Review belum disimpan → `Update sekarang` → pilih **Batal** → tidak ada unduhan, banner tetap bisa dipakai.
  - Ulangi pilih **Simpan** → unduh; progres tampil dan UI tidak crash; setelah 100% jendela menutup, update Velopack diterapkan, app versi baru terbuka, data utuh.
  - Ada job berjalan → klik `Update sekarang` → banner menunggu; setelah job selesai dan review masih belum disimpan → prompt review muncul; **Batal** tidak mengunduh dan banner kembali aktif.
  - Offline atau checksum gagal → pesan jelas + `Coba lagi`; app versi lama tetap berjalan.
- **`.deb`**:
  - Status awal `dpkg -l ocr-arsip` = 0.2.1. Ulangi skenario **Batal** pada review (tidak mengunduh) dan skenario job berjalan → prompt review.
  - Lanjutkan update → jendela menutup, dialog `pkexec` muncul untuk `apt-get install -y <file.deb>` → masukkan sandi → paket terpasang versi Fase 1 (`dpkg -l ocr-arsip`), app restart, data utuh. Opsional: cek `/var/log/apt/history.log` mencatat pemasangan `.deb` lewat `apt-get`.
  - Batal `pkexec` atau offline → jendela/app kembali dengan pesan gagal, versi tetap 0.2.1, data utuh.
- **Semua platform**: pastikan riwayat tugas, dokumen/preview, pengaturan akun AI/model/routing global, dan data lain tetap sama setelah update.
