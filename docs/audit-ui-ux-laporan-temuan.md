# Laporan Temuan Audit UI/UX — Sebelum Perbaikan

Tanggal audit: 1 Januari 2027
Acuan visual: `referensi/sampel-ui.html`
Cakupan: seluruh halaman utama (Beranda, TU 4 tab, Sekre 4 tab, Humas) dalam mode Terang dan Gelap, termasuk state hover, dialog, dropdown, dan drawer.
Metode: review kode sumber + stylesheet + tangkapan layar nyata aplikasi (offscreen Qt, data fiktif, DB terisolasi `XDG_DATA_HOME=/tmp/opencode/ocr-arsip-audit`; folder `data/` tidak disentuh).

## Ringkasan

- Baseline test sebelum perubahan: **160 passed, 1 warning**.
- Tidak ada temuan Critical.
- Temuan High: 7 butir, Medium: 8 butir, Low: 5 butir (total 20 temuan).
- Seluruh 20 temuan diperbaiki pada batch ini; divergensi yang sengaja tidak diubah didokumentasikan pada laporan akhir.

## Tabel Temuan

| No | Halaman/Komponen | Masalah | Penyebab | Prioritas | Rencana Perbaikan |
|---:|---|---|---|---|---|
| 1 | Humas — kartu "Segera hadir" | Teks bantuan terpotong/menumpuk di tepi bawah kartu pada mode Terang dan Gelap | `QLabel` dengan `wordWrap` di dalam layout `AlignCenter` tidak mendapat tinggi sesuai lebar; label tidak punya kebijakan ukuran vertikal yang benar | High | Hapus `setAlignment` layout, set `wordWrap` judul + `QSizePolicy(Expanding, Preferred)` untuk judul dan label bantuan; verifikasi ulang di dua tema |
| 2 | Sekre — tab Tugas, kolom Aksi | Tombol aksi kolom terpotong menjadi "iri"/"api"/"yu"; dua tombol ("Kirim ulang" + "Hapus") tidak muat | Lebar kolom Aksi tetap 108px; padding tombol diatur lewat inline stylesheet sehingga tidak terhitung dalam layout | High | Lebarkan kolom Aksi (200px), tambahkan stretch di layout aksi, pindahkan padding/radius tombol ke QSS `QPushButton[tableAction="true"]` |
| 3 | Sekre — tab Tugas, kartu Sumber | Tombol "Tugas Baru" ganda: satu di kartu sumber, satu di header halaman | Tombol lama tertinggal di kartu sumber; grep memastikan tidak ada referensi lain | High | Hapus `new_job_btn` dari kartu sumber; pertahankan CTA "＋ Tugas baru" di header |
| 4 | TU — tab Tugas (tabel, drawer, log peristiwa) | Identifier tahap/status mentah berbahasa Inggris tampil ke pengguna: `extracting`, `queued`, `review`, `completed`, `[running]` | Nilai identifier pipeline/DB ditampilkan langsung tanpa lapisan pemetaan UI | High | Tambahkan `STAGE_LABELS` + `_stage_text()` khusus tampilan (nilai DB/konstanta `STAGE_*` tidak diubah), normalisasi `_status_text()`; pakai di kolom Tahap, drawer, dan log peristiwa |
| 5 | TU/Sekre/global — label UI | Sisa label berbahasa Inggris campur Indonesia: "Preview", "Download", aksi "Review", "Reset output", "Link …", "Timeout AI", "Error:", "scan" | Copy UI belum dilokalkan konsisten; internal identifier dipertahankan | High | Terjemahkan hanya lapisan tampilan: "Pratinjau", "Unduh", "Tinjau", "Reset keluaran", "Tautan …", "Batas waktu AI", "Kesalahan:", "pindaian"; label tab struktur "Review" tetap sesuai spesifikasi |
| 6 | Tombol solid mode Gelap (`warnSolid`, `successSolid`, `dangerSolid`) | Kontras teks putih di atas latar pastel gelap rendah; hover danger memakai hex keras `#B91C1C` yang tidak sesuai palet | Token `amber`/`success`/`danger` dipakai ulang untuk latar solid dan teks; hover tidak punya token khusus | High | Tambahkan token solid per tema (`warn/success/danger_solid`, `_hover`, `on_*_solid`) yang lolos kontras AA; ganti QSS memakai token; hapus hex keras |
| 7 | Dialog "Tugas Baru" — input URL | Field tidak valid tidak punya tampilan error meski `invalid` diset | QSS tidak punya rule `QLineEdit[invalid="true"]` | High | Tambahkan rule border `@danger` + latar `@danger_soft`; verifikasi dengan screenshot baris error |
| 8 | Sidebar, filter tab, badge status, tab, chip | Bentuk pil sesuai sampel tidak tergambar; aktif sidebar/filter/badge tampak persegi; radius item sidebar 10px (bukan pil) | Qt mengabaikan `border-radius: 999px` yang jauh melebihi setengah tinggi widget | Medium | Ganti ke radius konkret ≤ setengah tinggi (sidebar/role sidebar 17px, filter tabs 15–18px, segment/tab 15–16px, badge 12px, chip 14px); verifikasi visual di dua tema |
| 9 | Tabel di dalam kartu (Beranda, TU, Sekre) | Bingkai dan sudut tabel ganda di dalam kartu | Rule global `QTableWidget/QTableView` memberi border + radius 16px, padahal kartu sudah membingkai | Medium | Tambahkan `QFrame[card="true"] QTableWidget, QFrame[card="true"] QTableView { border: none; }`; tabel mandiri tetap berbingkai |
| 10 | Tabel data (TU, Sekre, Beranda) | Hover baris tidak terlihat; hanya seleksi baris yang berubah | Qt tidak mewarnai seluruh baris saat hover secara default; delegate Beranda tidak memeriksa state hover | Medium | Buat `ui/widgets/row_hover.py` (`RowHoverController`, `TableRowHover`) berbasis event filter viewport + background item; integrasikan ke tabel TU Tugas, Sekre Tugas/Data, dan delegate riwayat Beranda |
| 11 | Dropdown `QComboBox` | Popup memakai tampilan default; item tanpa padding/hover; warna seleksi tidak konsisten dengan tema | `QComboBox QAbstractItemView` hanya mengatur warna dasar | Medium | Atur padding, radius, warna seleksi via token, rule `::item` (tinggi minimum, padding, radius); catat batasan sudut popup OS Qt |
| 12 | Sekre Data, Sekre Review, TU Data | Combo "Pemisah TSV" terlalu sempit; teks pemisah terpotong/tampak kosong | `setMaximumWidth(56/64)` menekan combo hingga panah menutupi teks | Medium | Samakan lebar tetap 76px di ketiga lokasi; verifikasi muat di toolbar 1366px |
| 13 | Dialog "Tugas Baru" | Area daftar tautan kosong sangat lapang tanpa penjelasan; pengguna tidak tahu harus menambah baris | Area scroll ber-stretch 2 tanpa empty state saat `_rows` kosong | Medium | Tambahkan label empty state terpusat yang muncul hanya saat belum ada baris; tambah/ hapus baris tetap mempertahankan API |
| 14 | Kontras token mode Terang | `warnSolid` putih di atas `#B87A00` = 3.61:1; teks subtle `#6B7690` = 3.67–4.13:1; ikon peringatan putih di atas border kuning | Token belum diuji kontras; beberapa warna teks/ikon memakai putih hardcoded | Medium | Ubah `warn_solid` menjadi `#9A6400` (5.0:1) / hover `#7F4F00`; `subtle` `#5C6880` (4.53–5.09:1); ikon peringatan memakai `warn_text`; tambah tes kontras AA |
| 15 | QSS & komponen — sumber warna | Warna hex/rgba masih tersebar di QSS (`#FFFFFF`, `#FCD34D`, `#B91C1C`, `rgba(...)`) dan fallback hex di Python (`home_page.py`, `icons.py`) | Token belum mencakup warna solid/overlay/ikon sidebar | Medium | Pindahkan semua ke token palet di `ui/theme.py`; jadikan parameter warna `make_icon` wajib; tambah tes yang memastikan `_STYLESHEET` bebas hex/rgba |
| 16 | Tombol aksi tabel & label error (TU/Sekre) | Inline stylesheet tombol aksi; label error 11px melanggar batas minimum 12px | Sisa styling lama sebelum token/QSS | Low | Ganti dengan properti `tableAction` / `errorText` dan rule QSS (radius 8px, font 12px) |
| 17 | Log peristiwa drawer TU | Setelah tahap diterjemahkan, label tahap dan status yang sama tampil berulang ("Perlu review Perlu review", "Selesai Selesai") | Format log selalu menulis status + tahap + detail | Low | Hapus penulisan tahap bila teks tahap sama dengan teks status; detail tetap dipertahankan |
| 18 | Kode mati | `ui/pages/placeholder.py` dan ikon `"dashboard"` tidak dipakai | Sisa halaman/desain lama; diverifikasi lewat grep seluruh repo (di luar `.venv`) | Low | Hapus `placeholder.py` dan entri ikon `dashboard` |
| 19 | Sidebar — hover status kartu | `QLabel#sidebarStatusMuted[tone="warn"]` memakai hex `#FCD34D` yang tidak mengikuti palet | Warna belum ditokenkan | Low | Tambahkan token `sidebar_warn` per tema dan pakai di QSS |
| 20 | Pengujian visual hover (alat audit) | Tangkapan hover sidebar/filter sebelumnya identik dengan state normal | Skrip screenshot mengirim event mouse ke window, bukan widget target | Low | Perbaiki skrip agar mengirim `QTest.mouseMove` ke widget/aksi target dan clear hover antar-tangkapan; verifikasi diff piksel hover sidebar, filter, tombol utama, chip, baris tabel, tombol aksi |

## Catatan Audit

- Skrip tangkapan layar sebelum perbaikan: `/tmp/opencode/audit-screenshots/before/` (26 berkas).
- Catatan divergensi yang sengaja belum diubah pada batch ini dicatat di laporan akhir (antara lain: chip filter 6 tombol pada tab Tugas berbeda dari 3 pill tab pada sampel; popup combo memiliki sudut kotak karena batasan jendela popup OS Qt; dua tombol simpan pada Pengaturan TU memiliki cakupan fungsi berbeda).
