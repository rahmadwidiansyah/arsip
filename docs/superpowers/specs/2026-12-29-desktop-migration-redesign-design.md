# Design Doc: Restrukturisasi Migrasi Desktop OCR Arsip (UI & Backend Compliance)

Tanggal: 2026-12-29
Status: Menunggu review & persetujuan user

## 1. Latar Belakang & Tujuan

Migrasi awal dari aplikasi web FastAPI/HTML (`web/`) ke PySide6 telah memensiunkan server web dan memisahkan layanan domain (`core/`, `modules/tu/`, `modules/sekre/`), tetapi melewatkan struktur navigasi, sub-halaman modul, sejumlah fitur web yang sudah ada, serta sebagian logika OCR/centang Sekre.

Tujuan desain ini adalah menyelaraskan aplikasi desktop dengan spesifikasi migrasi tanpa merusak database yang sudah berjalan (`575` baris DIB, `189` job, `5` akun AI, `1` konfigurasi Telegram) dan mempertahankan seluruh `66` unit test yang sudah lulus.

### Non-Goals & Anti-Goals
- **Non-goals:** Tidak ada server HTTP lokal, tidak ada login/multi-user, tidak ada integrasi jaringan ke Google Apps Script (tetap mengacu pada `docs/rencana-apps-script-sekre.md`).
- **Anti-goals:** Jangan menumpuk seluruh fitur modul ke satu halaman datar; jangan memblokir UI thread saat proses OCR/AI; jangan menyentuh atau menghapus data permanen pengguna saat membersihkan tugas.

## 2. Kendala (Constraints)
- Runtime: Python 3.12, PySide6 (Qt), SQLite lokal, RapidOCR + ONNX Runtime, PyMuPDF (`import pymupdf`).
- Teks antarmuka sepenuhnya berbahasa Indonesia dan nyaman dipakai di layar minimum `1366×768` (minimum window `1020×650`).
- Seluruh rahasia (API key, token Telegram) tetap di `core.secrets.SecretStore` (OS keyring + fallback Fernet).
- Pengaturan tunggal di `settings.json`; variabel `.env` tidak boleh menimpa pilihan user di UI.
- Data contoh di `referensi/` dan rahasia lokal tidak boleh di-commit.

## 3. Pendekatan yang Dipilih

**Pendekatan 1 (Dipilih) — Perombakan bertahap dalam 2 fase di atas `core/` & `modules/` yang ada:**
- **Fase A:** Restrukturisasi shell navigasi (Beranda 3 kartu + Pengaturan Global) serta pemulihan penuh seluruh sub-halaman & fitur UI (TU, Sekre, Global, PDF Viewer, Tema Terang/Gelap).
- **Fase B:** Pemenuhan kepatuhan backend & uji penerimaan (deteksi centang vektor Sekre, klasifikasi halaman/vision bagian 10, uji 3 PDF nyata `referensi/`, `platformdirs`, dan pembaruan `README.md`/packaging).

**Alternatif yang ditolak:**
- *Fokus TU + Beranda saja tanpa Sekre/Global:* Menghasilkan pengalaman antar-modul yang tidak konsisten dan membiarkan `SekrePage.process_pdf()` tetap memblokir UI.
- *Menulis ulang struktur direktori menjadi `app/` dari nol:* Memicu churn besar tanpa nilai tambah arsitektural karena pemisahan `core/`, `modules/`, dan `ui/` saat ini sudah bersih.

---

## 4. Desain Fase A — Shell, Navigasi, & UI Lengkap

### 4.1 Navigasi Utama (`ui/main_window.py`)

```text
[Sidebar Ringkas]              [Main Window]
• Beranda                      Halaman Beranda (default saat app dibuka):
• Pengaturan Global            - Kartu Tata Usaha (jumlah menunggu review + tombol Buka)
                               - Kartu Sekretariat (jumlah tersimpan + tombol Buka)
(Saat di dalam modul,          - Kartu Humas (status persiapan + tombol Buka)
 tampil header modul +         - 5 Tugas Terakhir (klik untuk langsung ke detail/review)
 tombol "← Beranda")
```

- **Saat aplikasi dibuka:** Halaman aktif adalah **Beranda**, menampilkan **3 kartu modul** (`Tata Usaha`, `Sekretariat`, `Humas`) di area utama (bukan langsung di sidebar), lengkap dengan ringkasan status/jumlah tugas menunggu review serta daftar 5 tugas terakhir.
- **Masuk ke modul:** Mengklik salah satu kartu modul membuka workspace modul tersebut dengan header breadcrumb `← Beranda` dan bar sub-tab internal modul.
- **Sidebar kiri:** Cukup memuat `Beranda`, tombol cepat `Pengaturan Global`, switcher cepat tema Terang/Gelap, serta kartu status **Worker** & **Master Referensi**.
- **Wizard Pembuka (First-Run):** Ditampilkan opsional sebagai dialog saat belum ada akun AI di database atau master masih kosong; setiap langkah (tambah akun AI, tes koneksi, impor master) dapat dilewati tanpa error, dan tidak muncul lagi setelah ditutup/selesai.

### 4.2 Tema & Palet (`ui/theme.py`)
- Mendukung mode **Terang** dan **Gelap**, disimpan ke pengaturan lokal dan dapat diganti langsung dari sidebar maupun **Pengaturan Global**.
- Palet warna dasar mengikuti web Sekre: navy `#0f172a`, indigo `#4f46e5`, amber `#f59e0b`, sukses `#0f9d76`, bahaya `#e11d48`, dengan sudut membulat (`8–12px`) dan jarak komponen yang lega.

### 4.3 Sub-halaman Modul Tata Usaha (`ui/pages/tu/`)
`TuPage` dipecah menjadi 5 sub-halaman nyata melalui tab/sub-navigasi internal:

1. **Dashboard TU:**
   - 4 kartu statistik nyata dari DB: `Total tugas`, `Perlu review`, `Gagal`, `Baris tersimpan`.
   - Daftar 5 aktivitas tugas terakhir + tombol ke `Tugas` dan `Buat Tugas Baru`.
2. **Tugas TU:**
   - Toolbar pencarian nama PDF + filter status (`Semua`, `Antre`, `Diproses`, `Perlu review`, `Selesai`, `Gagal`, `Dibatalkan`).
   - Dialog/panel **Buat Tugas Baru**:
     - Tab/opsi **Link Google Drive** (hingga 10 tautan sekaligus, deteksi duplikat `file_id` via `TuService.file_index()`, input opsional `Override No. Berkas`, checkbox `Unduh ulang abaikan cache`).
     - Tab/opsi **File PDF Lokal** (pilih 1 atau banyak file PDF via file dialog atau drag-and-drop; file disalin/dikelola di `CACHE_DIR` dan `Job` memakai skema sumber lokal seperti `local://<id>` sehingga `pipeline.py` dan `Worker` memprosesnya seragam tanpa perlu server HTTP).
   - **Bersihkan Tugas** (batch): checkbox hapus tugas selesai, hapus gagal/dibatalkan, dan hapus PDF cache yang tidak dipakai.
   - Tabel tugas menampilkan nama, status, progres, ringkasan skor (`Skor Keyakinan: X% · N hal · M scan`), dan waktu diperbarui.
   - Panel **Detail Tugas** (atau drawer/pane): diagram alur 4 tahap (`Download → OCR → AI → Validasi`), info routing AI, log `job_events`, edit `Label Tugas` (`TuService.update_label`), tombol `Batalkan`, `Ulangi`, `Hapus`, `Simpan Langsung` (`TuService.save_job_result`), `Buka Review`, dan `Preview` (untuk tugas selesai).
3. **Review & Preview TU:**
   - Menggunakan `QSplitter` dua panel:
     - **Panel Kiri — Penampil PDF:** Render halaman PDF via `pymupdf` (`CACHE_DIR/<file_id>.pdf`), kontrol zoom (`-`, `+`, `Fit`), navigasi halaman (`<`, `>`), dan lompat otomatis ke `page_start` saat kartu/item dokumen dipilih. Jika file PDF cache sudah dihapus, tampilkan pesan ramah beserta tombol unduh ulang (untuk link Drive).
     - **Panel Kanan — Form Review:**
       - Mode **Preview (read-only)** untuk tugas berstatus `completed`.
       - Banner skor keyakinan, reasoning AI, daftar flag review, serta toggle **Lihat Teks OCR Mentah**.
       - Metadata berkas lengkap: `No. Berkas`, `Kode Klasifikasi` (autocomplete dari master + chip saran kode), `Indeks 2` (autocomplete dari master + checkbox `Simpan istilah baru ke Master Indeks 2`). *(Catatan: `row_override` ditiadakan karena `src/dib_export.py` selalu membangun ulang XLSX terurut `no_berkas` mulai baris 10.)*
       - Editor **Per Dokumen/Item** dengan navigasi `Sebelumnya` / `Berikutnya`, `Tambah Item`, `Hapus Item`, `Gabung ke item sebelumnya` / `Pisah halaman ke item baru`, serta field lengkap (`jenis_dokumen`, `nama_jenis_surat`, `nomor_dokumen`, `tanggal_iso`, `page_start`, `page_end`, `jumlah`, `dari`, `kepada`, `perihal`, `uraian_informasi`).
       - Tombol **Susun Ulang Uraian** per item; pengeditan manual pada `uraian_informasi` menandai item agar tidak tertimpa otomatis saat field lain diubah.
       - Penyimpanan & tautan bukti: `Tingkat Perkembangan` (`Copy`, `Asli`, `Asli & Copy`), `Unit Pengolah` (dropdown dari master), `Lokasi Simpan`, `No. Rak`, `No. Box`, `No. Folder`, `Link Drive PDF`.
       - Pratinjau baris DIB sebelum simpan + kotak hasil TSV setelah simpan.
       - Pintasan keyboard: `Ctrl+S` (Simpan), `Alt+Right`/`Alt+Left` (Dokumen berikutnya/sebelumnya), `PgDown`/`PgUp` (Halaman PDF berikutnya/sebelumnya).
4. **Baris Tersimpan (Data TU):**
   - Tabel paginated (`TuService.list_saved_rows`) dengan pencarian teks dan filter tanggal.
   - Tombol **Salin TSV** membuka dialog TSV dengan pilihan pemisah rumus (`;` atau `,`), rentang baris (`Dari` – `Sampai`), dan pratinjau teks.
   - Tombol **Ekspor XLSX** dan **Reset Output XLSX** (hanya mengosongkan file output, data DB aman).
5. **Pengaturan TU:**
   - Default Arsip (`default_disposition_from`, `default_disposition_to`, `default_development`, `default_unit`, `default_location`, `default_rack`), `confidence_threshold`, `send_vision_page1`, `llm_timeout`, `desktop_notification`.
   - **Impor / Muat Ulang Master Referensi** (file dialog untuk mengganti/memeriksa `master_reference.xlsx`).
   - **Editor Skill & System Prompt** (`src/skills_store.py`): edit isi markdown aturan kantor, tampilkan metadata ukuran/waktu, tombol `Simpan`, `Muat Ulang`, dan `Kembalikan ke Bawaan`.

### 4.4 Sub-halaman Modul Sekre (`ui/pages/sekre/`)
Menyeragamkan struktur navigasi dengan TU:
1. **Tugas / Proses Sekre:** Pilih/seret PDF lokal (atau link Drive), jalankan `sekre_service.process_pdf` di background thread via `ui/async_utils.py` (`submit_task`) dengan indikator proses agar UI tetap responsif.
2. **Review Sekre:** `QSplitter` kiri Penampil PDF + kanan Form KK & DIB (termasuk flag centang/field meragukan, edit item, pratinjau KK/DIB, dan simpan ke DB lokal).
3. **Data Tersimpan Sekre:** Tabel `sekre_bundles`, status pengiriman (`Belum terkirim` / lokal), tombol `Salin TSV KK` & `Salin TSV DIB` (opsi pemisah `;`/`,`).
4. **Pengaturan Sekre:** `No. berkas terakhir`, `Uraian disposisi pakai` (`nomor_surat` / `nomor_agenda`), serta preview kesiapan/status rencana Apps Script.

### 4.5 Modul Humas (`ui/pages/humas_page.py`)
- Tetap berupa kartu persiapan ("Segera hadir") dengan informasi rencana format data yang selaras dengan palet tema baru.

### 4.6 Pengaturan Global (`ui/pages/settings_global.py`)
Melengkapi tab yang sudah ada menjadi:
1. **Akun & Model AI** (sudah ada, dipertahankan).
2. **Routing AI** (sudah ada + tambahkan box **Kandidat aktif saat ini** dari `ai_manager.get_status()`).
3. **Notifikasi Telegram** (`src/notifications.py`: aktifkan, Bot Token, Chat ID, pilih event selesai/gagal, status pengiriman terakhir, dan tombol **Tes kirim** async).
4. **Tampilan, OCR & Data:** Pilih Tema (`Terang` / `Gelap`), lokasi folder data aktif, status mesin OCR (`RapidOCR` siap / error detail + tombol uji inisialisasi), dan tombol **Backup (.zip)** / **Restore** memanggil `core/backup.py`.

---

## 5. Desain Fase B — Kepatuhan Backend, Sampel PDF, & Packaging

1. **Pembacaan Centang Vektor & Mapping Sekre (Bagian 7.3–7.4):**
   - Pada PDF digital (`modules/sekre/`), deteksi kotak vektor persegi berukuran `8–16 pt` di area **Sifat** (`Biasa`, `Segera`, `Penting`, `Rahasia`) dan sel kiri daftar **Penerima** lembar disposisi menggunakan `pymupdf` (`page.get_drawings()`).
   - Render bagian dalam kotak dalam grayscale perbesaran `4×`, hitung rasio piksel gelap, dan gunakan ambang sekitar `0.10`.
   - Untuk **Sifat**: 0 atau >1 kotak tercentang (atau halaman scan) dianggap ambigu → fallback ke model vision dan beri flag review.
   - Untuk **Penerima**: banyak penerima tercentang adalah valid; daftar penerima tercentang disimpan pada field `penerima` di `SekreBundle` / form review dan otomatis membentuk bagian `Kepada {daftar penerima}` pada uraian item Disposisi (`Disposisi {pejabat} Nomor {nomor} Tanggal {tanggal} Dari {dari} Kepada {kepada} Perihal {perihal}`), sementara kolom K DIB `unit_pengolah` tetap memakai default `"Tata Usaha"` sesuai Bagian 7.2.

2. **Pipeline OCR & Klasifikasi AI (Bagian 10):**
   - Ambil text layer lebih dulu; jalankan RapidOCR hanya pada halaman minim teks.
   - Halaman yang tetap minim teks setelah OCR diklasifikasikan gambarnya lewat panggilan vision (`foto`, `lampiran`, `kosong`, `scan_buram`); hanya `scan_buram` yang menurunkan skor kualitas OCR. Halaman pertama tetap dikirim sebagai gambar bila `send_vision_page1=True`. Bila model aktif tidak mendukung vision, proses tetap lanjut dengan flag review yang jelas.
   - Setiap halaman dilabeli `dokumen_baru`, `lanjutan`, atau `lampiran`, lalu kode mengelompokkannya dan memvalidasi bahwa seluruh halaman tercakup tepat satu dokumen, tanggal valid, dan kode klasifikasi ada di master.
   - Bungkus konten dokumen dengan `<dokumen>...</dokumen>` (dan bersihkan tag `<dokumen>`/`</dokumen>` serta `<DOKUMEN_OCR>` dari teks OCR). Deteksi upaya instruksi ke AI / tag pembungkus palsu dan beri flag review `TEKS_MENCURIGAKAN` tanpa memblokir review operator.
   - Paksa keluaran JSON schema jika provider mendukung dan tetap validasi melalui Pydantic/skema ketat.
   - Kunci aturan keamanan & format keluaran JSON di `src/archive_agent.py` / header-footer terkunci pada `src/skills_store.py`; pengguna di UI hanya menyunting bagian aturan kantor.

3. **Uji Penerimaan 3 Sampel Nyata (`referensi/` — Bagian 12):**
   - Tambah suite uji penerimaan untuk `1898`, `1900`, `1901` (berjalan otomatis saat folder `referensi/` tersedia, skip aman jika tidak ada di CI), memverifikasi:
     - **1901:** Tanggal agenda & surat `21 Des 2026`, Sifat `Penting`, Nomor `1237/KP.16.04/II.3.1/XII/2026`, Kode `KP.16.04`, Penerima `Kasubag TU, Katim PP Keuangan, PPK 1, PPK 2`, Dokumen: Disposisi (1), Nota Dinas (1). Jebakan: isi surat menyebut agenda `1899` (diabaikan).
     - **1900:** Tanggal agenda & surat `18 Des 2026`, Sifat `Segera`, Nomor `1233/TU.02.01/II.3.1/XII/2026`, Kode `TU.02.01`, Penerima `Kasubag TU, Katim PP Keuangan, Teknik, PU, Berita, PPK 1, PPK 2`, Dokumen: Disposisi (1), Nota Dinas (1), Lampiran (1). Jebakan: tanggal TTD disposisi `21 Des` (ambil field Tanggal `18 Des`), Media Order `PU.01.01` adalah lampiran (bukan sumber kode).
     - **1898:** Tanggal agenda & surat `19 Des 2026`, Sifat `Biasa`, Nomor `16119/KP.16.04/I.5/XII/2026`, Kode `KP.16.04`, Penerima `Kasubag TU, Katim PP Keuangan`, Dokumen: Disposisi (1), Nota Dinas (1). Jebakan: halaman 2 hasil scan tanpa text layer. *(Perbaiki juga mock `KP.04.02` di `tests/test_phase4_sekre.py` agar konsisten dengan `KP.16.04`.)*

4. **`platformdirs` & Pemisahan Folder Runtime (`core/paths.py`, `core/backup.py`):**
   - Tambahkan `platformdirs` ke `requirements.txt`.
   - Saat aplikasi berjalan dalam mode terinstal/frozen (`sys.frozen` atau `OCR_ARSIP_USE_PLATFORMDIRS=1`), seluruh folder writable (`data/`, `config/`, `skills/`, `cache/`, `output/`) diarahkan ke `user_data_dir("ocr-arsip", "TVRI")`, dengan menyalin template awal dari folder bundle read-only pada start pertama.
   - Saat dijalankan langsung dari repo pengembangan (`python main.py`), aplikasi tetap memakai folder lokal repo (`./data/`, `./config/`, `./skills/`, `./cache/`, `./output/`) agar database kerja dan unit test tetap terisolasi.
   - `core/backup.py` diperbarui agar memetakan path relatif terhadap akar runtime aktif (bukan selalu `BASE_DIR`).

5. **Kompatibilitas Test, Dokumentasi, & Packaging:**
   - Perbarui `tests/test_phase1_ui.py` agar menguji kontrak navigasi baru (`Beranda` dengan 3 kartu modul + `Pengaturan Global` di sidebar).
   - Perbarui `README.md` (hapus instruksi Docker/web/SSE, dokumentasikan alur desktop & backup), hapus konstanta mati `WEB_DIR`, ganti `import fitz` ke `import pymupdf`, dan sesuaikan `packaging/build_linux.sh` agar kompatibel dengan `.venv` berbasis `uv` atau `pip`.

---

## 6. Keputusan Desain yang Ditetapkan & Yang Diserahkan ke Implementer

### Keputusan Implementasi yang Ditetapkan di Dokumen Ini
- `row_override` dihilangkan dari form Review TU karena ekspor DB selalu menyusun ulang seluruh baris terurut `no_berkas` mulai baris 10.
- `tests/test_phase1_ui.py` diperbarui menyesuaikan struktur `Beranda` + sidebar baru.
- `penerima` tercentang disimpan pada `SekreBundle` untuk membentuk `Kepada ...` di uraian Disposisi, tanpa mengubah default `unit_pengolah = "Tata Usaha"` pada kolom K DIB.
- Klasifikasi halaman minim teks memakai helper vision tersendiri yang aman jika model tidak mendukung vision.
- Aturan keamanan prompt dan kontrak skema JSON dikunci di kode; editor UI hanya menyunting aturan kantor.

### Yang Diserahkan ke Implementer / Plan
- Susunan widget/layout PySide6 spesifik per tab (lebar splitter default, ukuran ikon, pengelompokan card) selama memenuhi target layar `1366×768` dan alur di atas.
- Struktur penamaan sub-file di `ui/pages/` (misalnya memisah `ui/pages/tu/` dan `ui/pages/sekre/` agar tiap file tetap ringkas).
- Detail pembuatan fixture/mock untuk unit test UI headless (`QT_QPA_PLATFORM=offscreen`).
