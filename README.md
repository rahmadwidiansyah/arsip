# OCR Arsip

Aplikasi lokal untuk mengunduh PDF arsip TVRI dari Google Drive, mengekstrak teks dengan OCR, memecah dokumen dengan AI, lalu menulis hasilnya ke `output/hasil_input_dib.xlsx`.

## Menjalankan dengan Docker Compose

```bash
cp .env.example .env
# Isi GEMINI_API_KEY atau kredensial OpenAI-compatible di .env
docker-compose up -d --build
```

Buka `http://127.0.0.1:3969` sesuai nilai `APP_PORT` di `.env` (default 8000 bila variabel tidak diisi).

Perintah lain:

```bash
docker-compose logs -f web      # melihat log
docker-compose exec web sh      # masuk container
docker-compose down             # menghentikan aplikasi
```

File yang di-mount ke container: `config/`, `skills/`, `output/`, `cache/`, `data/`, dan `.env`. Perubahan pada file tersebut langsung terlihat di dalam container.

## Menjalankan tanpa Docker

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Buka `http://127.0.0.1:8000` atau port yang ditentukan lewat `APP_PORT`.

## Multi API Gemini dan auto fallback

Halaman **Pengaturan**, tab **Akun & Model** dan **Routing AI**, mengelola beberapa akun API sekaligus:

- tambah akun Gemini (atau OpenAI-compatible), kunci dienkripsi Fernet dengan kunci di `data/secret.key` atau `AI_ENCRYPTION_KEY`;
- discover model otomatis dari endpoint `/v1beta/models` dengan cache 6 jam; model `flash`/`flash-lite` ditandai gratis, `pro`/`ultra` berbayar, model Interaction-only dilewati;
- daftar model per akun ditampilkan tertutup secara bawaan, dibuka per akun bila dibutuhkan;
- tes koneksi per akun dan refresh katalog model kapan saja;
- centang "Izinkan model berbayar sebagai cadangan" untuk kebutuhan dasar;
- buka "Pengaturan lanjutan" hanya bila perlu mengubah mode, kebijakan, batas kandidat, atau model manual;
- lihat kandidat aktif dan alasan model dilewati.

Saat ekstraksi berjalan, executor mencoba kandidat berurutan. Error 401/403 memindah akun, 429/kuota memindah akun atau model, timeout/network di-retry sekali lalu lanjut, dan request invalid menghentikan proses. Akun yang bermasalah masuk cooldown. Jejak fallback tersimpan di kolom `routing` job dan tampil di detail task.

Kandidat dibangun dengan kuota per akun: maksimal 4 model Gemini per akun, terdiri dari 3 model gratis dan 1 model berbayar bila paid fallback aktif, serta 1 model OpenAI-compatible per akun. Total kandidat dibatasi 12, jumlah attempt maksimal 12, dan budget routing 300 detik.

Jika tidak ada akun di pool, kunci dari `.env` tetap dipakai lewat jalur lama.

## Tugas ekstraksi

Antarmuka memakai sidebar kiri dengan Dashboard sebagai halaman utama, lalu Tugas, Baris Tersimpan, dan Pengaturan. Halaman Pengaturan dibagi menjadi tab **Akun & Model**, **Routing AI**, **Skill & Prompt**, **Default Arsip**, dan **Notifikasi**. Tiap tab bisa dibuka langsung lewat URL `#ai/accounts`, `#ai/routing`, `#ai/skill`, `#ai/archive`, atau `#ai/telegram`. Menu Review muncul hanya setelah tombol Buka Review atau Preview ditekan. Gaya visual mengikuti pola Material 3 kompak dari GaeClip, termasuk tema terang dan gelap yang bisa diganti dari sidebar.

Dashboard menampilkan angka nyata dari database dan lima tugas terakhir. Daftar Tugas hanya berisi shortcut. Klik satu tugas membuka halaman Detail Tugas tersendiri. Tugas selesai memakai tombol Preview yang menampilkan hasil secara read-only tanpa tombol Simpan.

Setiap tautan yang diproses menjadi satu job tersendiri. Setelah menekan tombol buat tugas, aplikasi langsung berpindah ke halaman **Tugas**. Di halaman ini Anda bisa:

- melihat daftar job berdasarkan nama file PDF, dilengkapi status, progres, dan pencarian;
- membuka detail job untuk melihat diagram workflow, log progres per halaman, dan error bila gagal;
- menekan Buka Review untuk pindah ke halaman Review, lalu meninjau dokumen satu per satu dengan tombol Sebelumnya dan Berikutnya;
- memakai tombol Simpan langsung pada baris berstatus review untuk menulis hasil agent ke database tanpa membuka Review, atau tombol Preview pada tugas selesai;
- melihat ringkasan "Skor Keyakinan: X% · N halaman · M halaman scan" pada setiap baris yang sudah punya hasil.
- menekan "Bersihkan tugas" untuk menghapus tugas selesai secara batch, opsional disertai tugas gagal atau dibatalkan, sekaligus membuang PDF cache yang sudah tidak dipakai;
- membatalkan job yang masih berjalan, mengulang job yang gagal, mengganti label, atau menghapus job;
- membuka form review saat job mencapai tahap `review`, lalu menyimpannya ke database dan Master Indeks 2.

Job disimpan di SQLite `data/ocr_arsip.db` secara default. Worker berjalan sebagai container terpisah `ocr-arsip_worker` dan memperbarui progres tiap langkah. Review tetap menjadi gerbang manual sebelum data ditulis ke XLSX.

Perubahan job dikirim ke browser lewat Server-Sent Events di `/api/stream`. Daftar tugas, Dashboard, dan halaman Detail memperbarui status, progres, dan pesan error tanpa refresh manual. Bila koneksi SSE terputus, browser mencoba ulang dengan `Last-Event-ID`; setelah beberapa kegagalan, aplikasi memakai polling lima detik sebagai cadangan. Saat tab browser tersembunyi, pembaruan ditunda dan dijalankan sekali saat tab aktif kembali.

Tombol Salin Baris menghasilkan TSV 20 kolom. Nilai Indeks 1, Retensi Aktif, Retensi Inaktif, Status Akhir Arsip, dan SKKAAD diambil dari Master Klas JRA SKKAAD berdasarkan kode klasifikasi, sehingga hasil paste ke Excel sudah lengkap. Rumus VLOOKUP di file XLSX tidak berubah.

Database sekarang menjadi sumber utama baris DIB. Tombol Simpan hanya menulis payload 20 kolom dan entri Indeks 2 baru ke database. Entri Indeks 2 baru juga langsung ditambahkan ke sheet `Master Indeks 2` pada `config/master_reference.xlsx`. File `output/hasil_input_dib.xlsx` dibangun ulang dari database memakai template master setiap kali tombol Unduh XLSX ditekan, mulai baris 10. Tombol Reset output hanya mengosongkan file output; baris database dan Master Indeks 2 tetap utuh.

## Konfigurasi LLM

Aplikasi memakai pola adapter seperti Bendaharaku:

- `src/llm/adapters/gemini.py` memanggil REST Gemini `generateContent`.
- `src/llm/adapters/openai_compatible.py` memanggil endpoint OpenAI-compatible.
- `src/llm/factory.py` memilih adapter berdasarkan `llm_provider`.
- `src/llm_adapter.py` adalah satu titik masuk yang dipakai agent dan endpoint test.

Nilai konfigurasi dibaca dari `config/settings.json`, lalu ditimpa oleh variabel di `.env` atau environment container. Variabel penting:

| Variable | Fungsi |
| --- | --- |
| `LLM_PROVIDER` | `gemini` atau `openai_compatible` |
| `GEMINI_API_KEY` | Kunci API Gemini |
| `GEMINI_MODEL` | Nama model Gemini |
| `OPENAI_BASE_URL` | Base URL OpenAI-compatible |
| `OPENAI_API_KEY` | Kunci API OpenRouter atau proxy |
| `OPENAI_MODEL` | Nama model |
| `SEND_VISION_PAGE1` | Kirim gambar halaman pertama ke LLM |
| `CONFIDENCE_THRESHOLD` | Ambang review manual |
| `LLM_TIMEOUT` | Timeout permintaan LLM dalam detik |

Pengaturan yang diubah lewat halaman Pengaturan ditulis ke `config/settings.json` dan disinkronkan ke `.env` bila file tersebut ada.

## Skill & System Prompt Ekstraksi

Buka **Pengaturan → Skill & Prompt** untuk menyunting isi `skills/arsip_tvri_extractor.md` langsung dari browser. Textarea menampilkan file markdown lengkap (termasuk frontmatter `---` bila ada). Tombol **Simpan Skill** menulis file secara atomik, **Muat ulang dari file** membuang perubahan di editor, dan **Kembalikan ke Bawaan** menyalin dari `skills/defaults/arsip_tvri_extractor.md`.

Agent membaca file skill setiap kali tugas dijalankan, jadi perubahan berlaku untuk tugas baru tanpa restart. Saat memakai Docker Compose, folder `skills` sudah di-mount ke container `web` dan `worker`; jalankan ulang `docker-compose up -d` setelah mengubah `docker-compose.yml` agar mount aktif.

## Notifikasi Telegram

Buka halaman **Pengaturan**, tab **Notifikasi**, lalu card **Notifikasi Telegram**. Isi Bot Token dan Chat ID, aktifkan notifikasi, dan klik **Tes kirim** untuk memastikan koneksi. Token disimpan terenkripsi di tabel `telegram_settings` pada database; token asli tidak pernah dikirim kembali ke browser.

Notifikasi yang dikirim:

- **Selesai diproses** — setelah AI menyelesaikan ekstraksi. Pesan memuat nama file PDF, nomor berkas, kode klasifikasi, Indeks 2, jumlah halaman, jumlah item, skor keyakinan, rincian surat, dan status apakah perlu review manual.
- **Job gagal** — saat worker berhenti karena error. Pesan memuat tahap terakhir dan potongan error.

Notifikasi dikirim di background sehingga kegagalan Telegram tidak menggagalkan job. Klik Simpan pada hasil review tidak mengirim notifikasi tambahan.

## Master referensi

Letakkan workbook master asli di `config/master_reference.xlsx`. Aplikasi akan menampilkan peringatan bila file masih berupa template awal. Untuk mengosongkan `output/hasil_input_dib.xlsx`, klik tombol Reset output di halaman Baris Tersimpan.
