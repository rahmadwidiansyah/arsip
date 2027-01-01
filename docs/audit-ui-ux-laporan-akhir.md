# Laporan Akhir Audit & Penyelarasan UI/UX OCR Arsip

Tanggal: 1 Januari 2027
Acuan visual: `referensi/sampel-ui.html`
Branch: `feat/setup-permodul-redesign-ui`
Laporan temuan sebelum perbaikan: `docs/audit-ui-ux-laporan-temuan.md`

## 1. Ringkasan

- Audit difokuskan pada konsistensi visual terhadap `referensi/sampel-ui.html`, state interaksi (hover, fokus, pressed, disabled, selected) pada mode Terang dan Gelap, sumber warna, radius, sisa elemen lama, dan teks UI berbahasa Inggris.
- Baseline sebelum perubahan: **160 passed, 1 warning**.
- Setelah perubahan: **169 passed, 1 warning** (160 test lama + 9 test regresi baru di `tests/test_ui_consistency_audit.py`).
- Seluruh 20 temuan audit (7 High, 8 Medium, 5 Low) diperbaiki. Tidak ada perubahan skema DB, pipeline, atau alur bisnis; pemetaan label tahap/status hanya dilakukan di lapisan tampilan.
- Verifikasi dilakukan pada aplikasi yang benar-benar berjalan (Qt offscreen) dengan data fiktif dan database terisolasi `XDG_DATA_HOME=/tmp/opencode/ocr-arsip-audit`; folder `data/` repositori tidak disentuh.
- Commit dibuat pada branch `feat/setup-permodul-redesign-ui`; **tidak ada merge maupun push**. Pekerjaan berhenti di sini untuk review pengguna.

## 2. Peran Review

- **Lead/implementer (Agnes 2.55)**: melakukan audit kode + screenshot, implementasi perbaikan, dan penulisan test regresi.
- **Reviewer independen (Agnes 2.5)**: upaya menjalankan reviewer sebagai subagent/model terpisah tidak memungkinkan karena model "Agnes 2.5 Flash" tidak tersedia di lingkungan ini (`tools.opencode.models` dengan query `Agnes` mengembalikan 0 provider). Sesuai kompromi yang disetujui, peran reviewer dijalankan **secara berurutan di sesi yang sama** setelah implementasi selesai. Reviewer memeriksa ulang `git diff`, seluruh screenshot akhir, aturan QSS, token warna, dan sisa string Inggris. Temuan reviewer dicatat pada Bagian 8 dan sudah diperbaiki sebelum commit.

## 3. Perbaikan yang Dilakukan

| No Temuan | Perbaikan | File Utama | Akar Masalah |
|---:|---|---|---|
| 1 | Kartu Humas: judul + teks bantuan `wordWrap` dan `QSizePolicy(Expanding, Preferred)`, alignment layout dihapus | `ui/pages/humas_page.py` | `AlignCenter` pada layout + `wordWrap` tanpa kebijakan vertikal membuat tinggi label tidak terhitung |
| 2 | Kolom Aksi Sekre dilebarkan ke 200px, tombol aksi memakai properti `tableAction`, stretch ditambahkan | `ui/pages/sekre/tasks_tab.py`, `ui/theme.py` | Lebar kolom 108px dan inline padding membuat teks tombol terpotong |
| 3 | Tombol "Tugas Baru" duplikat di kartu sumber Sekre dihapus; CTA header dipertahankan | `ui/pages/sekre/tasks_tab.py` | Tombol lama tertinggal setelah CTA header ditambahkan |
| 4 | `STAGE_LABELS`, `_stage_text()`, `_status_text()` untuk tampilan; kolom Tahap, drawer, dan log memakai label Indonesia; identifier DB/`STAGE_*` tetap | `ui/pages/tu/tasks_tab.py` | Nilai identifier internal ditampilkan mentah |
| 5 | Label UI dilokalkan: Pratinjau, Unduh, Tinjau, Reset keluaran, Tautan PDF/Drive/digitalisasi, Batas waktu AI, Kesalahan:, pindaian/pindai | `ui/pages/tu/tasks_tab.py`, `ui/pages/tu/review_tab.py`, `ui/pages/tu/saved_rows_tab.py`, `ui/pages/tu/settings_tab.py`, `ui/pages/sekre/tasks_tab.py`, `ui/pages/sekre/review_tab.py`, `ui/pages/settings_global.py`, `ui/pages/tu_page.py` | Copy UI belum konsisten berbahasa Indonesia |
| 6 | Token solid per tema (`warn/success/danger_solid`, `_hover`, `on_*_solid`) menggantikan hex keras dan pasangan warna lama; kontras AA terverifikasi | `ui/theme.py` | Warna solid memakai ulang token soft/solid tanpa uji kontras |
| 7 | Rule `QLineEdit[invalid="true"]` dan `:focus` ditambahkan | `ui/theme.py` | Properti `invalid` tidak punya styling QSS |
| 8 | Radius pil diganti nilai konkret ≤ setengah tinggi (sidebar 17px, segmen/tab 15–16px, filter tabs 15–18px, search 16px, badge/stage 12px, chip 14px) | `ui/theme.py` | Qt mengabaikan `border-radius: 999px` |
| 9 | Rule `QFrame[card="true"] QTableWidget/QTableView { border: none; }` | `ui/theme.py` | Bingkai tabel ganda di dalam kartu |
| 10 | Controller hover baris baru `RowHoverController`/`TableRowHover`; dipasang di tabel TU Tugas, Sekre Tugas & Data, dan delegate riwayat Beranda | `ui/widgets/row_hover.py`, `ui/pages/tu/tasks_tab.py`, `ui/pages/sekre/tasks_tab.py`, `ui/pages/sekre/data_tab.py`, `ui/pages/home_page.py` | Qt tidak memberi highlight seluruh baris saat hover |
| 11 | Popup `QComboBox` diberi padding, radius, warna seleksi, dan rule `::item` | `ui/theme.py` | Popup memakai tampilan default |
| 12 | Combo "Pemisah TSV" disamakan lebar tetap 76px (TU Data, Sekre Data, Sekre Review) | `ui/pages/tu/saved_rows_tab.py`, `ui/pages/sekre/data_tab.py`, `ui/pages/sekre/review_tab.py` | `setMaximumWidth(56/64)` memotong teks |
| 13 | Empty state di area tautan Dialog "Tugas Baru" yang muncul hanya saat belum ada baris | `ui/widgets/new_job_dialog.py` | Area kosong tanpa panduan |
| 14 | `warn_solid` terang menjadi `#9A6400` (5.0:1) / hover `#7F4F00`; `subtle` terang `#5C6880` (≥4.5:1); ikon peringatan memakai `warn_text` | `ui/theme.py` | Token belum diuji kontras |
| 15 | Semua hex/rgba dipindah ke token palet; `make_icon` mewajibkan parameter warna; fallback hex `home_page.py` dihapus | `ui/theme.py`, `ui/icons.py`, `ui/pages/home_page.py` | Warna tersebar di QSS dan Python |
| 16 | Inline stylesheet tombol aksi diganti properti `tableAction`; label error memakai properti `errorText` (12px) | `ui/theme.py`, `ui/pages/tu/tasks_tab.py`, `ui/pages/sekre/tasks_tab.py` | Sisa styling lama dan font 11px |
| 17 | Log peristiwa TU tidak mengulang tahap bila teksnya sama dengan status | `ui/pages/tu/tasks_tab.py` | Format log selalu menulis keduanya |
| 18 | `ui/pages/placeholder.py` dihapus; ikon `"dashboard"` yang tidak terpakai dihapus | `ui/pages/placeholder.py` (dihapus), `ui/icons.py` | Kode mati sisa desain lama |
| 19 | Token `sidebar_warn` per tema menggantikan `#FCD34D` | `ui/theme.py` | Warna belum ditokenkan |
| 20 | Skrip screenshot audit diperbaiki memakai `QTest.mouseMove` ke widget target dan membersihkan hover antar-capture | `/tmp/opencode/audit_shots.py` (alat audit, tidak di-commit) | Event hover sintetis tidak memicu QSS `:hover` |

## 4. Daftar File

Diubah:
- `ui/theme.py`
- `ui/icons.py`
- `ui/pages/home_page.py`
- `ui/pages/humas_page.py`
- `ui/pages/settings_global.py`
- `ui/pages/tu_page.py`
- `ui/pages/tu/tasks_tab.py`
- `ui/pages/tu/review_tab.py`
- `ui/pages/tu/saved_rows_tab.py`
- `ui/pages/tu/settings_tab.py`
- `ui/pages/sekre/tasks_tab.py`
- `ui/pages/sekre/data_tab.py`
- `ui/pages/sekre/review_tab.py`
- `ui/widgets/new_job_dialog.py`

Ditambahkan:
- `ui/widgets/row_hover.py`
- `tests/test_ui_consistency_audit.py`
- `docs/audit-ui-ux-laporan-temuan.md`
- `docs/audit-ui-ux-laporan-akhir.md`

Dihapus:
- `ui/pages/placeholder.py`

## 5. Pengujian dan Hasil

Perintah:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q --disable-warnings
```

Hasil:
- Baseline: `160 passed, 1 warning`
- Akhir: `169 passed, 1 warning` (waktu ±17 detik)

Test regresi baru (`tests/test_ui_consistency_audit.py`, 9 test):
1. `test_palettes_expose_same_tokens_and_readable_contrast` — set token terang/gelap identik dan seluruh pasangan teks/latar penting (termasuk tombol solid, badge, aksi tabel, sidebar) memenuhi kontras ≥ 4.5:1.
2. `test_stylesheet_uses_tokens_only_and_audit_rules` — `_STYLESHEET` bebas hex/rgba, tidak ada `999px`, rule `invalid`, `tableAction`, combo popup, radius sidebar 17px, radius aksi tabel 8px, dan tidak ada token tersisa yang belum terganti.
3. `test_tu_stage_and_status_display_mapping_is_indonesian` — pemetaan tahap/status Indonesia tanpa mengubah identifier internal.
4. `test_tu_tasks_shows_indonesian_stage_labels_actions_and_log` — kolom Tahap, label aksi Pratinjau/Tinjau, drawer, dan log peristiwa tanpa duplikasi tahap/status.
5. `test_table_row_hover_controller_highlights_and_clears_row` — hover baris penuh, pembersihan saat pindah baris, dan pembersihan background basi saat baris lama terseleksi.
6. `test_sekre_tasks_action_column_fits_labels_and_has_no_duplicate_cta` — tombol duplikat hilang, lebar Aksi ≥ 200px, label "Tinjau", properti `tableAction`.
7. `test_new_job_dialog_empty_state_and_invalid_row_styling` — empty state tampil/sembunyi sesuai baris dan properti `invalid` pada input error.
8. `test_humas_helper_text_fits_inside_card_when_wrapped` — teks bantuan Humas tidak terpotong pada lebar sempit.
9. `test_unused_placeholder_module_removed` — `placeholder.py` dan ikon `dashboard` benar-benar tidak ada.

## 6. Verifikasi Visual

Screenshot sebelum perbaikan: `/tmp/opencode/audit-screenshots/before/` (26 PNG).
Screenshot setelah perbaikan: `/tmp/opencode/audit-screenshots/after/` (41 PNG).
Keduanya berada di luar repositori (tidak di-commit) dan dihasilkan dengan data fiktif serta DB terisolasi.

Cakupan screenshot akhir:

- Beranda: `L-beranda.png`, `D-beranda.png`, hover sidebar (`L/D-beranda-hover-sidebar.png`), hover filter (`L/D-beranda-hover-filter.png`), state filter terpilih.
- TU 4 tab × 2 tema: `L/D-tu-tugas.png`, `L/D-tu-review.png`, `L/D-tu-data.png`, `L/D-tu-pengaturan.png`.
- TU tambahan: drawer (`L/D-tu-tugas-drawer.png`), tombol solid drawer (`D-tu-drawer-review-warnsolid.png`, `D-tu-drawer-selesai-successsolid.png`), hover tombol/baris/chip (`L/D-tu-tugas-hover-tombol.png`, `L/D-tu-tugas-hover-baris.png`, `L/D-tu-tugas-hover-chip.png`), dropdown (`L/D-tu-dropdown.png`).
- Sekre 4 tab: Terang `L-sekre-tugas.png`, `L-sekre-review.png`, `L-sekre-data.png`, `L-sekre-pengaturan.png`; Gelap `D-sekre-tugas.png`, `D-sekre-review.png`, `D-sekre-data.png`, `D-sekre-pengaturan.png`; hover tombol/aksi (`L/D-sekre-tugas-hover-tombol.png`, `L/D-sekre-tugas-hover-aksi.png`).
- Humas: `L-humas.png`, `D-humas.png`.
- Dialog Tugas Baru: `L-dialog-tugas-baru.png`, `L-dialog-invalid.png`.

Verifikasi hover dilakukan dengan diff piksel antara state normal dan hover (sidebar ±7.356 px berubah, filter ±3.291 px, tombol aksi Sekre ±182 px, baris/chip/tombol TU berubah pada area target), bukan hanya asumsi visual. Seluruh screenshot akhir diperiksa ulang setelah perubahan terakhir.

## 7. Belum Diperbaiki / Divergensi yang Didokumentasikan

Tidak ada temuan audit yang dibiarkan tanpa perbaikan. Divergensi berikut disengaja karena batasan struktur, kompatibilitas test, atau perilaku platform:

1. Tab Tugas modul memakai 6 chip filter (Semua/Diproses/Perlu review/Selesai/Gagal/Antre/Dibatalkan) sesuai kebutuhan fungsional dan test yang ada, bukan 3 pill tab seperti sampel.
2. Sudut luar popup `QComboBox` tetap mengikuti jendela popup OS Qt; isi popup (padding, radius item, warna seleksi) sudah mengikuti tema.
3. Pengaturan TU memiliki tombol simpan sticky "Simpan Pengaturan" dan tombol simpan di dalam kartu pengaturan; keduanya memiliki cakupan fungsi berbeda dan dipertahankan.
4. Istilah serapan/teknis dipertahankan: "File", "Skill", "Prompt", "Routing", "Reset" (dengan padanan dijelaskan pada dialog), "byte", serta nama produk/format (OCR, AI, PDF, Google Drive, XLSX, TSV).
5. Nama tab "Review" dan label status/filter "Perlu review" dipertahankan sesuai struktur wajib dan test yang ada; aksi diubah menjadi "Tinjau" dan tab pratinjau TU menampilkan "Pratinjau" saat mode pratinjau.
6. Nilai enum DB `"Copy"` / `"Asli & Copy"` tidak diubah karena merupakan data/domain DB, bukan copy UI.

## 8. Temuan Reviewer

Reviewer (peran Agnes 2.5, dijalankan berurutan di sesi yang sama) menemukan dan memperbaiki hal berikut sebelum commit:

1. **Hover basi pada baris yang menjadi terpilih** — `TableRowHover._paint_row` sebelumnya berhenti lebih awal untuk baris terseleksi sehingga background hover lama bisa tertinggal. Diperbaiki dengan selalu membersihkan `BackgroundRole` untuk baris terseleksi; ditambah asersi regresi pada test hover.
2. **Warna default hardcoded pada ikon** — `make_icon` masih punya default `#E5E7EB`. Default dihapus sehingga semua pemanggil wajib memberi warna dari palet; seluruh 9 pemanggil sudah memverifikasi warna.
3. **Tipe parameter controller** — `RowHoverController` menganotasi `QAbstractItemView` padahal memanggil `rowAt`; diperbaiki menjadi `QTableView`.
4. **Sisa label Inggris** — "Link digitalisasi" pada Review Sekre ditemukan saat sweep ulang dan diubah menjadi "Tautan digitalisasi".
5. **Ketidaksesuaian angka laporan temuan** — jumlah screenshot sebelum (26, bukan 27) dan jumlah temuan Low (5, bukan 6) dikoreksi di laporan temuan; screenshot yang belum lengkap untuk kombinasi tab Gelap (TU Tugas polos, dropdown Gelap, Sekre Pengaturan Gelap) ditambahkan.

Tidak ada temuan reviewer yang masih terbuka.

## 9. Risiko Regresi dan Mitigasi

- **Perubahan token global (`ui/theme.py`)**: memengaruhi seluruh QSS. Mitigasi: test kontras dan larangan hex/rgba, screenshot penuh 41 state di dua tema, serta suite 160 test lama tetap lulus.
- **Penghapusan border tabel di dalam kartu**: hanya menyasar `QTableWidget/QTableView` di dalam `QFrame[card="true"]`; tabel mandiri tetap berbingkai. Terverifikasi di Beranda, TU, Sekre.
- **Hover baris berbasis background item**: dapat bersinggungan dengan seleksi baris. Sudah diuji untuk perpindahan baris dan baris terseleksi; controller menangani widget yang sudah dihapus tanpa error.
- **Pemetaan label tahap** (`STAGE_LABELS`): identifikasi tahap baru di masa depan akan tampil apa adanya (fallback) dan tidak merusak pipeline; test memastikan nilai `STAGE_*`/DB tidak berubah.
- **Perubahan copy UI**: beberapa string tidak diuji langsung oleh test lama; test baru memeriksa label utama TU/Sekre. Pencarian ulang memastikan tidak ada sisa istilah Inggris yang terlewat selain daftar divergensi.
- **Screenshot audit** bergantung pada skrip eksternal `/tmp/opencode/audit_shots.py` dan lingkungan offscreen; tidak memengaruhi aplikasi produksi. Jika `/tmp/opencode` dibersihkan, screenshot perlu diregenerasi.
- **Kontras tema terang**: token `subtle` dan `warn_solid` diubah; test regresi mengunci rasio ≥ 4.5:1 untuk pasangan penting.

## 10. Status Git

- Branch: `feat/setup-permodul-redesign-ui`
- Commit berisi seluruh perubahan kode, test, dan laporan ini.
- Tidak ada push atau merge; menunggu review pengguna.
