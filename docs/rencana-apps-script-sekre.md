# Rencana Apps Script Sekre (API Terpisah) — Fase 5

Dokumen ini adalah **rencana implementasi**. Belum ada integrasi aktif dari aplikasi desktop ke Google Sheets produksi.

## 1. Tujuan
- Menyediakan endpoint Apps Script khusus API untuk menerima data Sekre dari aplikasi desktop/webform secara aman.
- Menulis data ke spreadsheet **salinan uji** dulu (bukan produksi).
- Menjaga kompatibilitas dengan struktur KK/DIB dan rumus setara `Formulas.gs`.

## 2. Arsitektur (project terpisah khusus API)
- **Project Apps Script baru (terpisah)** dari script spreadsheet manual yang ada.
- Spreadsheet target: salinan uji dari KK 2026 / DIB (jangan produksi).
- Aplikasi desktop Sekre tetap menyimpan DB lokal dulu; pengiriman ke API adalah langkah opsional berikutnya.
- Lapisan ekspor di desktop dipisah (`build_export` / payload JSON) agar pengirim API tidak mencampur logika UI.

## 3. Endpoint (`doPost`)
Satu endpoint `doPost(e)` dengan aksi berbasis JSON:

### Aksi `status`
Request:
```json
{
  "action": "status",
  "token": "<SECRET>",
  "requestId": "uuid-..."
}
```
Response:
```json
{ "ok": true, "service": "sekre-api", "version": "1", "time": "2026-..." }
```

### Aksi `save`
Request (ringkas):
```json
{
  "action": "save",
  "token": "<SECRET>",
  "requestId": "uuid-wajib-unik",
  "payload": {
    "common": {
      "agenda_number": 1900,
      "no_berkas": 123,
      "tanggal_agenda": "2026-12-18",
      "asal_surat": "Kepala Sub Bagian Tata Usaha",
      "nomor_surat": "1233/TU.02.01/II.3.1/XII/2026",
      "hal": "Permohonan...",
      "jenis_surat": "Surat",
      "sifat": "Biasa",
      "kategori": "Intern",
      "tingkat_perkembangan": "Asli",
      "bentuk_surat": "Pdf",
      "unit_pengolah": "Tata Usaha",
      "lokasi_simpan": "Drive Kesekretariatan",
      "kode_klasifikasi": "TU.02.01",
      "link_url": "https://..."
    },
    "items": [
      {
        "no_item": 1,
        "uraian": "...",
        "tanggal_surat": "2026-12-18",
        "jumlah": 3,
        "tingkat": "Asli"
      }
    ]
  }
}
```
Response sukses:
```json
{ "ok": true, "requestId": "...", "agenda_number": 1900, "no_berkas": 123, "kkRow": 123, "dibRows": [45] }
```
Response gagal:
```json
{ "ok": false, "requestId": "...", "error": "pesan aman untuk operator" }
```

## 4. Keamanan
- **Token rahasia**: disimpan di Script Properties (`SEKRE_API_TOKEN`), tidak di-hardcode di client repo publik. Request tanpa token valid ditolak.
- **`requestId` anti-dobel (wajib)**:
  - Client membuat UUID per percobaan simpan.
  - Server menyimpan `requestId` yang sudah sukses (Script Properties / sheet log khusus) dengan timestamp.
  - Jika `requestId` sama datang lagi, server mengembalikan hasil sukses sebelumnya (idempotent) dan **tidak menulis baris baru**.
- Validasi payload ketat: field wajib, tipe angka/tanggal/URL, panjang maksimum, sanitasi string.
- Jangan log token/isi sensitif penuh; log hanya `requestId`, aksi, status, waktu.

## 5. Konsistensi tulis
- Gunakan `LockService.getScriptLock()` sebelum baca state sheet + tulis + flush.
- Urutan: lock -> validasi -> baca state -> tulis KK/DIB -> tulis formula -> format/validasi -> flush -> simpan requestId -> release lock.
- Jika error setelah tulis parsial, lakukan rollback snapshot baris (pola `snapshotRows_`/`restoreRows_`).

## 6. Batasan payload
- `MAX_ITEMS 20` (ditolak jika lebih). Nilai ini lebih longgar dari script manual lama (4) tapi tetap membatasi beban.
- Tolak payload kosong, agenda/berkas non-bulat/<1, URL non-http(s), tanggal tidak valid.
- Batasi ukuran body (mis. 256 KB) dan jumlah karakter uraian/hal.

## 7. Rumus & format sheet
- Rumus KK/DIB dihasilkan server dengan engine separator yang sama seperti `Formulas.gs`.
- KK kolom J: formula klasifikasi dari Nomor Surat (E).
- DIB kolom C/D/M/N/O/P: formula MID/VLOOKUP ke `Master Klas JRA SKKAAD`.
- **Warna dropdown dari baris contoh**: salin validasi + format dari baris referensi (`KK.REF_ROW`, `DIB.REF_ROW`) menggunakan `copyTo`/`copyFormatFrom` pola batch; jangan set warna manual hardcode.
- Nomor agenda: dari payload (diambil dari PDF oleh desktop). Nomor berkas: dari payload/override yang sudah dihitung desktop.

## 8. Format JSON & mapping
- Field tanggal payload: ISO `YYYY-MM-DD`; server mengonversi ke serial tanggal sheet.
- KK tanggal tampil `dd/mm/yyyy`; DIB tanggal tampil `mm/dd/yyyy` (sesuai config).
- `digitalisasi` boolean; `link_url` jadi hyperlink.
- `kode_klasifikasi` dari desktop (hasil AI/master) tetapi server tetap boleh menghitung turunan KK dari nomor surat untuk validasi.

## 9. Penanganan gagal/offline
- Desktop menyimpan ke DB lokal dulu (sudah ada). Pengiriman API hanya setelah data lokal tersimpan.
- Jika offline/gagal kirim: status tetap "Tersimpan lokal / Belum terkirim", bisa retry.
- Retry aman karena `requestId` idempotent.
- Tampilkan pesan error ramah; simpan detail teknis di log lokal.
- Timeout HTTP jelas (mis. 15-30 detik), jangan retry otomatis tanpa batas.

## 10. Batas OCR/klasifikasi (tanggung jawab desktop)
- OCR/ekstraksi/klasifikasi dilakukan di desktop (text layer dulu, OCR untuk scan, AI hanya saat perlu).
- Apps Script API **tidak** menjalankan OCR/AI; hanya validasi dan tulis data terstruktur.
- Payload yang masuk ke API harus hasil review/validasi operator.

## 11. Risiko
- Salah menulis ke spreadsheet produksi (mitigasi: project terpisah + ID spreadsheet uji di Script Properties).
- Duplikasi baris akibat retry (mitigasi: `requestId` + log idempotent).
- Race condition multi-user (mitigasi: `LockService`).
- Format rumus berbeda locale (mitigasi: deteksi separator seperti Formulas.gs, cache).
- Perubahan struktur kolom sheet (mitigasi: cari header berdasarkan signature, bukan nomor baris tetap).
- Token bocor (mitigasi: Script Properties, rotasi token, jangan commit).

## 12. Cara uji di salinan spreadsheet
1. Duplikat spreadsheet KK dan DIB produksi ke spreadsheet uji.
2. Buat project Apps Script API terpisah, isi Script Properties: `KK_SPREADSHEET_ID`, `DIB_SPREADSHEET_ID`, `SEKRE_API_TOKEN`.
3. Deploy sebagai Web App (akses terbatas sesuai kebutuhan uji).
4. Uji `status` dengan token benar/salah.
5. Uji `save` dengan payload sampel 1898/1900/1901 (tanggal, agenda, nomor surat dengan spasi).
6. Uji idempotency: kirim `save` yang sama dengan `requestId` sama 2x -> hanya 1 baris KK / 1 set DIB.
7. Uji konflik: dua request berbeda bersamaan -> LockService mencegah tabrakan.
8. Uji validasi: token salah, tanggal invalid, URL invalid, >20 item, field wajib kosong.
9. Uji formula: cek kolom J KK dan C/D/M/N/O/P DIB terisi rumus benar.
10. Uji dropdown/warna: pastikan validasi dan warna mengikuti baris contoh.
11. Uji offline/retry dari desktop: simpan lokal sukses, kirim gagal, retry sukses tanpa dobel.
12. Baru setelah semua lulus, pertimbangkan switch ke spreadsheet produksi dengan persetujuan eksplisit.
