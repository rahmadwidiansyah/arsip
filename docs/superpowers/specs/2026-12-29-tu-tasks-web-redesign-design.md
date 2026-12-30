# Short Design Doc: Redesain Halaman Tugas TU (Ala Web + Highlight Status)

Tanggal: 2026-12-29
Status: Menunggu persetujuan user

## Tujuan & Masalah
Halaman Tugas TU saat ini menampilkan `List Tugas` dan `Detail Tugas` berdampingan secara permanen, sehingga nama PDF panjang mudah terpotong dan area detail kosong menyita ruang. Status hanya teks polos, progres tanpa bar visual, dan tombol aksi utama selalu indigo tanpa mengikuti status job.

## Non-Goals & Anti-Goals
- **Non-goals:** Tidak mengubah skema DB, backend `tu_service`, atau halaman selain tab Tugas TU dan token tema terkait.
- **Anti-goals:** Tidak memakai efek glow/neon/animasi looping; tidak menyulitkan pengujian headless (`QT_QPA_PLATFORM=offscreen`); tidak memutus kontrak publik yang sudah dipakai `tests/test_phase3_tu_ui.py` (`jobs_table`, `filter_edit`, `status_filter`, `detail_label`, `label_edit`, `stage_label`, `routing_label`, `events_box`, `cleanup_check`, `cleanup_result`, `open_review_requested`, `request_review`, `save_label`, `run_cleanup`, `apply_filters`, `refresh`).

## Pendekatan yang Dipilih
1. **Pendekatan A (Dipilih):** Tabel penuh 100% + **slide-over drawer** Detail Tugas dari kanan (tutup dengan `×` atau `Esc`), ditambah filter chip status berhitung dan tombol aksi cepat per baris. *Alasan:* paling mirip pola web modern, nama dokumen lega saat browsing, inspeksi detail tetap tanpa meninggalkan daftar.
2. *Pendekatan B (Ditolak):* Tabel penuh + ganti halaman penuh ke Detail. *Alasan:* kehilangan konteks daftar saat memeriksa beberapa job.
3. *Pendekatan C (Ditolak):* Split view yang disembunyikan default. *Alasan:* tetap sempit saat dibuka di layar `1020–1366px`.

## Rincian Desain

### 1. Bahasa Warna Status (Soft Tint + 1 Tombol Solid Utama)
Menambahkan token status di `ui/theme.py` (light & dark, kontras >= 4.5:1):
- `running` (**Diproses**): indigo (`accent_soft` / `accent_soft_text`) — progress bar indigo, tombol cepat **`Batalkan`** soft danger/warn.
- `queued` (**Antre**): netral (`card_alt` / `muted`) — progress bar netral, tombol cepat **`Batalkan`** secondary.
- `review` (**Perlu review**): amber (`warn_bg` / `warn_text` / `warn_border`) — progress bar amber, tombol **`Buka Review`** highlighted (amber/primary solid).
- `completed` (**Selesai**): hijau (`success_soft` / `success_text` / `success`) — progress bar hijau, tombol **`Preview`** soft success (atau solid saat jadi aksi utama di drawer).
- `failed` (**Gagal**): merah (`danger_soft` / `danger` / `danger_border`) — progress bar merah + cuplikan pesan error 1 baris di bawah nama file, tombol **`Ulangi`** highlighted solid danger.
- `cancelled` (**Dibatalkan**): muted (`card_alt` / `subtle`) — tombol **`Ulangi`** secondary.

### 2. Layout Tab Tugas TU (`ui/pages/tu/tasks_tab.py`)
- **Bar filter atas:** Input `Cari tugas` + bar filter pill/chip dengan hitungan live (`Semua N`, `Diproses N`, `Perlu review N`, `Selesai N`, `Gagal N`, `Antre N`, `Dibatalkan N`). `self.status_filter` (`QComboBox`) tetap disinkronkan agar kompatibel dengan pemanggil/test lama (atau disembunyikan rapi dan tetap sinkron dua arah).
- **Tabel tugas penuh (6 kolom, header rata kiri):**
  1. `Nama` (Stretch): nama dokumen + sub-teks error 1 baris (merah redup) jika status `failed`
  2. `Status` (128px): badge pill soft tint dengan dot warna
  3. `Tahap` (92px): teks mono halus
  4. `Progres` (124px): mini progress bar berwarna status + angka `%` tabular
  5. `Diperbarui` (104px): timestamp ringkas
  6. `Aksi` (116px): tombol aksi cepat kontekstual (`Buka Review` / `Preview` / `Ulangi` / `Batalkan`) dengan highlight lembut sesuai status
- **Bar cleanup bawah:** Tetap ringkas (`Hapus juga berkas cache PDF`, `Bersihkan tugas selesai`, label hasil).
- **Slide-over Drawer Detail Tugas (overlay kanan di atas tab, lebar `420px`, maks 55% lebar tab):**
  - Default **tertutup** saat halaman dibuka; terbuka otomatis ketika baris dipilih/diklik, dan bisa ditutup lewat tombol `×`, tombol `Esc`, atau klik area backdrop tipis di kiri drawer.
  - Animasi buka/tutup ringan (`QPropertyAnimation` pada `pos` <= 160ms, atau instan saat headless agar deterministik).
  - Isi drawer:
    - Header: nama tugas + badge status berwarna + tombol tutup `×`
    - **Strip 4 tahap** (`Download → OCR → AI → Validasi`) dengan status visual selesai/aktif/gagal
    - Box error jelas (berwarna `danger_soft`) bila status `failed`
    - Input `Label` + `Simpan Label`
    - Info `Tahap` & `Routing AI`
    - Log peristiwa (`events_box`, mono)
    - Bar aksi kontekstual di bagian bawah: tombol utama **di-highlight solid sesuai status** (`Buka Review` untuk `review`, `Preview` untuk `completed`, `Ulangi` untuk `failed`, `Batalkan` untuk `running`/`queued`), sementara aksi lain tampil soft-tint/secondary/danger.

### 3. Yang Diserahkan ke Implementasi
- Cara merender cell widget tabel (`QTableWidget.setCellWidget`) vs delegate dengan tetap menjaga performa untuk ~100 baris.
- Perilaku sinkronisasi polling 2 detik agar drawer tetap terbuka pada job terpilih dan tidak berkedip/kehilangan fokus input `label_edit`.
