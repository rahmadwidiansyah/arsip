# Dokumentasi Alur Kerja dan Sistem OCR Arsip

Dokumen ini merangkum arsitektur dan alur kerja yang tampak pada kode saat ini. Aplikasi memproses PDF arsip dari Google Drive, mengekstrak informasi dokumen, meminta pemeriksaan pengguna, lalu menyimpan data arsip dan menyediakan ekspor XLSX.

## Ringkasan arsitektur

Antarmuka berjalan di browser dan disajikan oleh FastAPI. API dan worker adalah proses terpisah yang berbagi database serta direktori file. Worker mengambil job dari database, memproses PDF, lalu menyimpan hasil untuk ditinjau melalui antarmuka.

```mermaid
flowchart LR
    User["Pengguna"]
    Browser["Antarmuka web<br/>web/index.html<br/>web/app.js<br/>web/styles.css"]
    API["FastAPI<br/>src/app.py"]
    Worker["Worker job<br/>src/worker.py"]
    Pipeline["Pipeline<br/>src/pipeline.py"]
    Drive["Google Drive"]
    Cache["Cache PDF<br/>cache/"]
    PDF["PyMuPDF<br/>ekstraksi teks dan render halaman"]
    OCR["RapidOCR<br/>OCR halaman scan"]
    Agent["Agent ekstraksi<br/>src/archive_agent.py"]
    Skill["Skill dan referensi arsip<br/>skills/ dan config/"]
    LLM["Gemini atau endpoint<br/>OpenAI-compatible"]
    Validate["Validasi hasil<br/>src/validator.py"]
    DB[("Database<br/>SQLite bawaan<br/>atau PostgreSQL via DATABASE_URL")]
    Export["Ekspor XLSX/TSV<br/>openpyxl"]
    Files["Workbook master dan output<br/>config/ dan output/"]
    Telegram["Telegram<br/>opsional"]

    User --> Browser
    Browser -->|"REST /api/*"| API
    API -->|"Sajikan HTML, CSS, JS"| Browser
    API -->|"Job, hasil, pengaturan"| DB
    API -->|"SSE /api/stream"| Browser

    Worker <-->|"Polling dan status job"| DB
    Worker --> Pipeline
    Pipeline -->|"Unduh PDF"| Drive
    Pipeline --> Cache
    Cache --> PDF
    PDF -->|"Teks digital dan gambar scan"| OCR
    PDF --> Agent
    OCR --> Agent
    Skill --> Agent
    Agent -->|"Teks ekstraksi dan, bila aktif, gambar halaman pertama"| LLM
    LLM --> Agent
    Agent --> Validate
    Validate -->|"Hasil menunggu review"| DB

    Browser -->|"Simpan hasil review"| API
    API -->|"Baris arsip dan indeks"| DB
    DB --> Export
    Files --> Export
    Export -->|"XLSX / TSV"| Browser
    Worker -.->|"Notifikasi selesai atau gagal, bila diaktifkan"| Telegram
```

## Alur pemrosesan dokumen

```mermaid
sequenceDiagram
    actor Pengguna
    participant UI as Antarmuka web
    participant API as FastAPI
    participant DB as Database
    participant Worker as Worker
    participant Drive as Google Drive
    participant OCR as PyMuPDF dan RapidOCR
    participant AI as Agent dan layanan LLM
    participant XLSX as Ekspor workbook

    Pengguna->>UI: Masukkan tautan Drive dan buat tugas
    UI->>API: POST /api/jobs
    API->>DB: Buat job berstatus queued
    API-->>UI: Kembalikan job

    loop Selama ada tugas
        Worker->>DB: Cari dan klaim job queued
    end
    Worker->>Drive: Unduh PDF
    Drive-->>Worker: Berkas PDF
    Worker->>OCR: Baca halaman PDF
    OCR-->>Worker: Teks per halaman, metadata, dan OCR halaman scan
    Worker->>AI: Kirim teks, referensi arsip, dan opsi gambar halaman pertama
    AI-->>Worker: Hasil ekstraksi terstruktur
    Worker->>Worker: Normalisasi dan validasi hasil
    Worker->>DB: Simpan hasil, metadata, progres, dan event
    UI-->>Pengguna: Tampilkan progres dan hasil melalui SSE

    Pengguna->>UI: Tinjau atau koreksi hasil
    UI->>API: POST endpoint penyimpanan job
    API->>DB: Simpan baris arsip dan indeks
    Pengguna->>UI: Unduh XLSX
    UI->>API: GET /api/download-xlsx
    API->>XLSX: Bangun ulang workbook dari database dan template master
    XLSX-->>UI: File hasil_input_dib.xlsx
```

### Tahapan dan status job

Pipeline memproses tugas melalui tahap berikut:

1. `queued`: job baru menunggu worker.
2. `downloading`: PDF diambil dari Google Drive dan disimpan di cache.
3. `extracting`: teks digital dibaca per halaman; halaman tanpa text layer diproses dengan RapidOCR.
4. `analyzing`: agent menyusun prompt dengan skill dan data referensi, lalu meminta ekstraksi ke model AI yang dikonfigurasi.
5. `validating`: hasil diperiksa, termasuk flag review, confidence, dan jumlah halaman.
6. `review`: hasil siap ditinjau. Data arsip belum dianggap tersimpan sampai pengguna menyimpan hasilnya.
7. `completed`: hasil review sudah disimpan.

Jika proses mengalami kesalahan, job menjadi `failed`; pengguna dapat mencoba ulang. Job yang dibatalkan menjadi `cancelled`. Progres dan event job disimpan di database dan dikirim ke browser melalui Server-Sent Events pada `/api/stream`.

## Teknologi dan tanggung jawab

| Area | Teknologi atau modul | Peran |
| --- | --- | --- |
| Backend HTTP | Python, FastAPI, Uvicorn, Pydantic | API aplikasi, validasi payload, dan penyajian file web |
| Antarmuka | HTML, CSS, JavaScript | Dashboard, daftar tugas, review, pengaturan, dan ekspor |
| Pembaruan langsung | Server-Sent Events (SSE) | Mengirim perubahan status dan progres job ke browser |
| Antrian dan pemrosesan | `src/worker.py`, `src/pipeline.py` | Mengambil job dari database dan menjalankan pipeline |
| Unduh PDF | HTTPX, `src/drive_fetcher.py` | Mengambil PDF dan nama file dari Google Drive |
| PDF dan OCR | PyMuPDF, Pillow, RapidOCR | Membaca text layer, merender halaman, dan OCR halaman scan |
| Ekstraksi AI | Adapter Gemini dan OpenAI-compatible di `src/llm/` | Memanggil layanan model, memilih akun/model, dan menangani fallback |
| Penyimpanan | SQLAlchemy, SQLite | Menyimpan job, event, hasil review, baris arsip, akun AI, dan pengaturan terkait |
| Database alternatif | PostgreSQL melalui `DATABASE_URL` | Opsi backend database selain SQLite |
| Workbook | openpyxl | Membaca referensi dan menghasilkan XLSX dari baris database |
| Enkripsi kredensial | cryptography, Fernet | Mengenkripsi kunci API dan token yang disimpan aplikasi |
| Notifikasi | Telegram Bot API, HTTPX | Mengirim notifikasi job selesai atau gagal bila diaktifkan |
| Container | Docker dan Docker Compose | Menjalankan service `web` dan `worker` secara terpisah |

## Komponen kode

| Lokasi | Fungsi |
| --- | --- |
| `src/app.py` | Membuat FastAPI, menyediakan endpoint API, dan menyajikan folder `web/` |
| `src/worker.py` | Polling database, memproses job, dan memperbarui status serta event |
| `src/pipeline.py` | Mengatur urutan unduh, ekstraksi/OCR, analisis AI, dan validasi |
| `src/drive_fetcher.py` | Mengunduh PDF dari Google Drive dan mengelola nama file cache |
| `src/ocr_processor.py` | Mengekstrak teks PDF dan menjalankan OCR pada halaman scan |
| `src/archive_agent.py` | Memuat skill dan referensi, memanggil LLM, serta menormalisasi hasil ekstraksi |
| `src/llm/` dan `src/llm_adapter.py` | Adapter provider, pool akun/model, routing, dan fallback |
| `src/validator.py` | Memeriksa konsistensi hasil ekstraksi dan kebutuhan review |
| `src/jobs.py` dan `src/db.py` | Model serta operasi database untuk job, event, dan baris arsip |
| `src/dib_export.py`, `src/xlsx_exporter.py` | Menyimpan payload arsip dan membangun workbook/TSV |
| `src/master_loader.py` | Memuat referensi klasifikasi dan indeks dari workbook master |
| `src/skills_store.py` | Membaca dan mengelola prompt/skill ekstraksi |
| `src/notifications.py` | Pengaturan dan pengiriman notifikasi Telegram |
| `web/` | Antarmuka browser |
| `config/` dan `skills/` | Pengaturan aplikasi, workbook master, dan instruksi ekstraksi |
| `cache/`, `data/`, `output/` | Cache PDF, database/kunci lokal, dan workbook keluaran |
| `docker-compose.yml` | Definisi service web dan worker |

## API utama

- `/api/jobs` dan `/api/jobs/{job_id}`: membuat, melihat, mengubah, membatalkan, mengulang, dan menyimpan job.
- `/api/stream`: stream event job ke browser.
- `/api/settings`, `/api/ai/*`, `/api/skill`: pengaturan aplikasi, akun/model AI, routing, dan skill ekstraksi.
- `/api/saved-rows`: melihat baris arsip yang telah disimpan.
- `/api/download-xlsx`: membangun dan mengunduh workbook XLSX.
- `/api/build-tsv`: membuat data TSV untuk disalin ke aplikasi spreadsheet.

## Penyimpanan data

- Job dan event progres disimpan di SQLite `data/ocr_arsip.db` secara default.
- Database dapat diarahkan ke PostgreSQL dengan `DATABASE_URL`.
- PDF yang sudah diunduh disimpan di `cache/` agar dapat digunakan kembali.
- Baris arsip di database menjadi sumber utama. XLSX keluaran dibangun ulang dari database dengan workbook master.
- Pengaturan dasar berada di `config/settings.json`; environment variables dan `.env` dapat menimpa nilainya.
- Kunci AI pool disimpan terenkripsi, dengan kunci enkripsi lokal di `data/secret.key` kecuali `AI_ENCRYPTION_KEY` disediakan.

## Menjalankan aplikasi

Dengan Docker Compose, service `web` menjalankan FastAPI dan service `worker` mengambil job dari database yang sama. Port web diatur oleh `APP_PORT`.

Mode lokal yang dijelaskan README menjalankan `python run.py`, yang hanya menjalankan web server. Worker tidak dijalankan oleh `run.py`; untuk pemrosesan job lokal worker perlu dijalankan sebagai proses terpisah dengan `python -m src.worker`.

## Integrasi jaringan dan catatan data

- PDF diunduh dari Google Drive menggunakan tautan yang diberikan pengguna.
- Teks hasil OCR dikirim ke provider LLM yang dikonfigurasi. Gambar halaman pertama juga dapat dikirim jika pengaturan vision aktif.
- Telegram hanya dihubungi bila notifikasi diaktifkan.
- Karena itu, mode OCR lokal tidak berarti seluruh proses sepenuhnya offline. Perhatikan kebijakan data arsip sebelum mengirim dokumen ke provider eksternal.

## Catatan jika akan dijadikan aplikasi Windows

Logika backend dan UI web dapat digunakan kembali, tetapi jalur distribusi desktop belum tampak disiapkan di konfigurasi saat ini. Worker perlu dikelola sebagai proses lokal bersama aplikasi, dan database, cache, konfigurasi, kunci, serta hasil sebaiknya diarahkan ke direktori pengguna Windows yang dapat ditulis, bukan folder instalasi. Dependensi OCR/PDF dan proses instalasinya juga perlu diuji pada Windows.
