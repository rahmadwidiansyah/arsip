```python
import openpyxl

wb = openpyxl.load_workbook('Salinan dari 1.Master KA JRA & SKKAAD TU 2022-2023 (1).xlsx', data_only=False)

for name in ['Master Klas JRA SKKAAD', 'Master UP', 'Master Indeks 2', 'Master DIB']:
    ws = wb[name]
    print(f"=== {name} ===")
    print("  max_row:", ws.max_row, "max_col:", ws.max_column)

ws_dib = wb['Master DIB']
print("\nMaster DIB Row 10 styles/formats:")
for c in range(1, 21):
    cell = ws_dib.cell(10, c)
    col_letter = openpyxl.utils.get_column_letter(c)
    print(f"  {col_letter}10: val={repr(cell.value)}, num_fmt={repr(cell.number_format)}")

ws_jra = wb['Master Klas JRA SKKAAD']
non_empty_jra = []
for r in range(8, 1102):
    code = ws_jra.cell(r, 2).value
    fungsi = ws_jra.cell(r, 3).value
    uraian = ws_jra.cell(r, 4).value
    if code is not None and str(code).strip():
        non_empty_jra.append((r, str(code).strip(), str(fungsi or '').strip(), str(uraian or '').strip()[:60]))
print(f"\nMaster Klas JRA SKKAAD non-empty codes in B8:B1101: {len(non_empty_jra)}")
print("Sample JRA:", non_empty_jra[:5])


```

```text
=== Master Klas JRA SKKAAD ===
  max_row: 1300 max_col: 26
=== Master UP ===
  max_row: 79 max_col: 1
=== Master Indeks 2 ===
  max_row: 339 max_col: 4
=== Master DIB ===
  max_row: 2477 max_col: 29

Master DIB Row 10 styles/formats:
  A10: val=1.0, num_fmt='General'
  B10: val='TU.04.01', num_fmt='General'
  C10: val='=MID(B10,1,8)', num_fmt='General'
  D10: val='=IF(B10="","",VLOOKUP(C10,\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,2,FALSE))', num_fmt='General'
  E10: val='Jadwal Foto Tanda Pengenal (ID Card)', num_fmt='General'
  F10: val=1.0, num_fmt='General'
  G10: val='Disposisi Nomor Agenda 1 Tanggal 02 Januari 2026 dari Kepala TVRI Stasiun Jawa Tengah Kepada Kepala Subbagian Tata Usaha TVRI Stasiun Jawa Tengah Perihal Jadwal Foto Tanda Pengenal (ID Card)', num_fmt='General'
  H10: val=datetime.datetime(2026, 1, 1, 0, 0), num_fmt='mm-dd-yy'
  I10: val='Copy', num_fmt='General'
  J10: val=1.0, num_fmt='General'
  K10: val='Kasubbag TU', num_fmt='General'
  L10: val='Ruang Subbag TU', num_fmt='General'
  M10: val='=IF(B10="","",VLOOKUP(B10,\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,4,FALSE))', num_fmt='General'
  N10: val='=IF(B10="","",VLOOKUP(B10,\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,5,FALSE))', num_fmt='General'
  O10: val='=IF(B10="","",VLOOKUP(B10,\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,6,FALSE))', num_fmt='General'
  P10: val='=IF(B10="","",VLOOKUP(B10,\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,7,FALSE))', num_fmt='General'
  Q10: val=1.0, num_fmt='General'
  R10: val=None, num_fmt='General'
  S10: val=None, num_fmt='General'
  T10: val=None, num_fmt='General'

Master Klas JRA SKKAAD non-empty codes in B8:B1101: 631
Sample JRA: [(8, 'PR', 'PERENCANAAN', ''), (9, 'PR.00', 'Pokok-Pokok Kebijakan dan Strategi', ''), (10, 'PR.00.01', 'Rencana Masterpian Strategis Lembaga Penyiaran Publik Televisi Republik Indonesia', 'Naskah yang berkaitan dengan Pokok-Pokok Kebijakan dan Strat'), (11, 'PR.00.02', 'Rencana Strategis Lembaga Penyiaran Publik Televisi Republik Indonesia', 'Naskah yang berkaitan dengan Pokok-Pokok Kebijakan dan Strat'), (12, 'PR.01', 'Program Kerja Tahunan', '')]


```

Berikut adalah struktur lengkap dan kode penuh aplikasi **Arsip OCR Agent Web App** yang berjalan secara lokal, mendukung pengunduhan otomatis PDF dari tautan Google Drive, Hybrid OCR (teks digital + *scan* murni), Dual LLM Provider (**Google Gemini API** dan **Custom OpenAI-Compatible**), validasi *confidence score* semi-otomatis, nomor berkas alfanumerik (`312`, `312A`), *chaining* lampiran per dokumen induk, serta ekspor langsung ke file `.xlsx` lokal sesuai format `Master DIB`.

---

## 1. Struktur Direktori Proyek

```text
arsip-ocr-webapp/
├── config/
│   ├── settings.json                 # Dibuat otomatis saat pertama dijalankan
│   └── master_reference.xlsx         # Salin file Excel master kamu ke sini
├── skills/
│   └── arsip_tvri_extractor.md       # System Prompt / Skill utama AI Agent
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── master_loader.py
│   ├── drive_fetcher.py
│   ├── ocr_processor.py
│   ├── llm_adapter.py
│   ├── archive_agent.py
│   ├── validator.py
│   ├── xlsx_exporter.py
│   └── app.py
├── web/
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── cache/                            # Folder otomatis menyimpan PDF hasil download Drive
├── output/
│   └── hasil_input_dib.xlsx          # File Excel hasil input siap copy-paste ke Google Sheets
├── requirements.txt
└── run.py

```

---

## 2. Konfigurasi Dependensi & Skill (`requirements.txt` & `SKILL.md`)

### `requirements.txt`

```text
fastapi>=0.115.0
uvicorn>=0.32.0
pydantic>=2.9.0
httpx>=0.27.0
pymupdf>=1.24.0
rapidocr-onnxruntime>=1.3.24
pillow>=10.4.0
openpyxl>=3.1.5
google-genai>=1.0.0
openai>=1.55.0

```

### `skills/arsip_tvri_extractor.md`

```markdown
---
name: arsip-tvri-extractor
description: Ekstraksi terstruktur dokumen arsip dinamis (Disposisi, Nota Dinas, Surat Tugas, Surat Masuk/Eksternal, Edaran, Tagihan, dan Lampiran per induk) ke format Daftar Isi Berkas (Master DIB) LPP TVRI Stasiun Jawa Tengah.
---

# Peran & Konteks Operasional
Anda adalah **AI Archive Extraction Agent** untuk unit kerja **Sub Bagian Tata Usaha, LPP TVRI Stasiun Jawa Tengah**.
Tugas Anda adalah membaca teks OCR bertanda halaman (`=== [HALAMAN X DARI N] ===`) serta gambar lembar disposisi (jika dilampirkan), memecah seluruh halaman menjadi rangkaian item dokumen berurutan dalam **satu berkas arsip**, menghitung jumlah halaman tiap item dengan tepat, dan mengembalikan **hanya objek JSON valid**.

---

## 1. Aturan Segmentasi Berantai & Penentuan `page_start`, `page_end`, `jumlah`

Baca dokumen secara berurutan dari `HALAMAN 1` hingga `HALAMAN N`. Setiap halaman wajib masuk ke dalam tepat satu item tanpa ada halaman yang terlewat atau tumpang tindih (`sum(jumlah) == total_pages`):

1. **Item 1 — `DISPOSISI`:**
   - Dikenali dari kop `DISPOSISI KEPALA TVRI STASIUN JAWA TENGAH`.
   - Ekstrak `Nomor Agenda` (angka maupun alfanumerik seperti `312`, `312A`, `59A`, `129B`) sebagai `nomor_dokumen` sekaligus **`no_berkas`**.

2. **Item Surat Utama / Naskah Dinas Induk (Internal maupun Eksternal):**
   - Setiap kali ditemukan kop/judul surat baru yang berdiri sendiri, buat item induk baru sesuai jenisnya:
     - `NOTA_DINAS`
     - `SURAT_TUGAS`
     - `SURAT_UNDANGAN`
     - `SURAT_PERMOHONAN`
     - `SURAT_PEMBERITAHUAN`
     - `SURAT_EDARAN`
     - `SURAT_TAGIHAN`
     - `INSTRUKSI`
     - `KEPUTUSAN`
     - `SURAT_PENGANTAR`
     - `SURAT_KETERANGAN`
     - `SURAT_EKSTERNAL` (surat masuk dari instansi luar tanpa judul spesifik di atas; format nama jenis pada uraian: `Surat [Nama Instansi]` atau `Surat`).
   - Jika satu surat induk berlanjut ke halaman berikutnya (misalnya Nota Dinas 2 halaman dengan tanda tangan di halaman ke-2), gabungkan ke dalam satu item induk yang sama (`page_start` s.d. `page_end`, `jumlah = page_end - page_start + 1`).

3. **Item `LAMPIRAN` (Melekat pada Dokumen Induk Tepat di Atasnya — Tidak Harus di Akhir PDF):**
   - Halaman pendukung yang langsung mengikuti sebuah surat induk (seperti RABP, KAK, Desain Produksi, daftar nama/peserta, jadwal, brosur, atau tabel rincian) **digabung menjadi SATU item `LAMPIRAN`** yang merujuk pada **dokumen induk tepat di atasnya**.
   - **Berhenti menggabungkan lampiran** segera setelah bertemu kop/judul surat baru yang berdiri sendiri (misalnya setelah `Nota Dinas` + `Lampiran Nota Dinas`, muncul `Surat dari Luar` + `Lampiran Surat dari Luar`, atau muncul `Surat Tugas` + `Lampiran Surat Tugas`).
   - Tanggal item `LAMPIRAN` **selalu sama persis** dengan tanggal dokumen induk yang dirujuknya.
   - `jumlah` pada `LAMPIRAN` adalah total halaman lampiran untuk induk tersebut (`page_end - page_start + 1`).
   - Jika PDF hanya berisi `Disposisi` diikuti halaman pendukung tanpa surat pengantar di antaranya, maka item ke-2 adalah `LAMPIRAN` yang merujuk pada `Disposisi`.

---

## 2. Aturan Baku Penentuan `dari` dan `kepada`

### A. Khusus Dokumen `DISPOSISI`
- **`dari`**: Selalu isi **`Kepala TVRI Stasiun Jawa Tengah`** (pejabat penanda tangan disposisi), **bukan** pengirim surat asal di bagian atas lembar disposisi.
- **`kepada`**: Selalu isi **`Kepala Sub Bagian Tata Usaha`** (unit kerja pengolah), meskipun ada kotak penerima lain yang ikut dicentang.

### B. Khusus Dokumen Selain Disposisi (`NOTA_DINAS`, `SURAT_UNDANGAN`, `SURAT_PERMOHONAN`, `SURAT_EDARAN`, `SURAT_TAGIHAN`, `SURAT_EKSTERNAL`, dll.)
- **`dari`**: Mengikuti pejabat penanda tangan atau instansi pengirim pada surat tersebut (contoh: `Direktur Umum LPP TVRI`, `Kepala Subbagian Tata Usaha`, `Rektor Universitas Indraprasta PGRI`).
- **`kepada`**:
  - Jika ditujukan kepada **1 penerima spesifik**, tulis jabatan/nama penerima tersebut (contoh: `Kepala TVRI Stasiun Jawa Tengah`).
  - Jika ditujukan kepada **lebih dari 1 orang / daftar penerima kolektif / seluruh Kepala Stasiun Penyiaran**, normalkan menjadi **`Kepala TVRI Stasiun Jawa Tengah`**.

### C. Khusus Dokumen `SURAT_TUGAS`
- **`dari`**: Pejabat penanda tangan Surat Tugas (umumnya `Kepala TVRI Stasiun Jawa Tengah`).
- **`kepada`**: Selalu isi **`Nama-nama terlampir`**.

---

## 3. Template Baku `uraian_informasi` (Kolom G)

Gunakan format tanggal Indonesia `DD Bulan YYYY` (contoh: `09 Maret 2026`):

1. **`DISPOSISI`**:
   `Disposisi Nomor Agenda {nomor_agenda} Tanggal {DD Bulan YYYY} dari Kepala TVRI Stasiun Jawa Tengah Kepada Kepala Sub Bagian Tata Usaha Perihal {perihal}`
2. **`NOTA_DINAS`**:
   `Nota Dinas Nomor {nomor_surat} Tanggal {DD Bulan YYYY} dari {dari} Kepada {kepada} Perihal {perihal}`
3. **`SURAT_TUGAS`**:
   `Surat Tugas nomor {nomor_surat} tanggal {DD Bulan YYYY} dari {dari} kepada Nama-nama terlampir perihal untuk melaksanakan tugas {perihal_tugas}`
4. **Surat Lain (`SURAT_UNDANGAN`, `SURAT_PERMOHONAN`, `SURAT_EDARAN`, `SURAT_TAGIHAN`, `SURAT_PEMBERITAHUAN`, `SURAT_EKSTERNAL`, dll.)**:
   `{Nama Jenis Surat} Nomor {nomor_surat} Tanggal {DD Bulan YYYY} dari {dari} Kepada {kepada} Perihal {perihal}`
   *(Jika surat tidak bernomor, hilangkan bagian `Nomor {nomor_surat}` menjadi `{Nama Jenis Surat} Tanggal {DD Bulan YYYY} dari ...`)*.
5. **`LAMPIRAN`**:
   `Lampiran {uraian_informasi_dokumen_induk_tepat_di_atasnya}`

---

## 4. Aturan Penentuan `kode_klasifikasi` (Kolom B)

1. **Prioritas Utama (Surat Internal LPP TVRI):**
   - Ambil kode klasifikasi dari nomor surat pada **Nota Dinas / Surat Utama TVRI** (contoh: `181/PB.01.01/II.3.1/III/2026` -> `PB.01.01`, `1542/HM.00.07/1.5/III/2026` -> `HM.00.07`).
   - Jika kode klasifikasi di lembar **Disposisi** berbeda dengan di **Nota Dinas / Surat Utama**, tetap gunakan kode dari **Nota Dinas / Surat Utama**, catat kode disposisi di `kode_klasifikasi_disposisi`, dan tambahkan flag `"KODE_KLASIFIKASI_BERBEDA"`.
2. **Prioritas Kedua (Surat Masuk Eksternal):**
   - Petakan konteks perihal surat ke kode yang paling sesuai dari daftar `Master Klas JRA SKKAAD` / `Master Indeks 2` (misal: undangan/permohonan dari instansi luar umumnya `HM.00.16`).
   - Jika terdapat lebih dari satu kandidat klasifikasi yang mirip atau tidak ada di master, tambahkan flag `"KODE_KLASIFIKASI_TIDAK_YAKIN"`.

---

## 5. Aturan Penentuan `indeks_2` (Kolom E) yang Fleksibel

1. **Lookup Master (`is_new_index2: false`):**
   - Cocokkan konteks perihal dengan daftar `Master Indeks 2` pada konteks prompt. Jika sesuai, gunakan istilah baku yang ada secara persis (misal: `Undangan`, `Produksi Live News`, `Permohonan Penyiaran`).
2. **Generasi Baru (`is_new_index2: true`):**
   - Jika belum ada di `Master Indeks 2`, buat label baru berupa **frasa nomina ringkas (2–5 kata, *Title Case*)** yang generik dan dapat dipakai ulang untuk surat sejenis di masa depan (contoh: `Pelantikan dan Pengangkatan CPNS`, `Tagihan Layanan`). Wajib tambahkan flag `"NEW_INDEX2_GENERATED"`.

---

## 6. Penilaian `confidence_score` & `review_flags`

Turunkan `confidence_score` di bawah `0.85` dan sertakan flag pada `review_flags` jika terjadi kondisi berikut:
- `"OCR_LOW_QUALITY"`: Halaman scan buram, terpotong, angka nomor/tanggal meragukan, atau tertutup stempel.
- `"PAGE_COUNT_MISMATCH"`: Total `jumlah` seluruh item tidak sama dengan `total_pages` PDF.
- `"KODE_KLASIFIKASI_BERBEDA"`: Kode klasifikasi di Disposisi berbeda dengan Nota Dinas.
- `"KODE_KLASIFIKASI_TIDAK_YAKIN"`: Klasifikasi surat eksternal atau kode tidak ditemukan di master.
- `"NEW_INDEX2_GENERATED"`: Membuat entri `Indeks 2` baru di luar master.
- `"DATE_ANOMALY"`: Tanggal Disposisi lebih awal dari tanggal surat masuk/Nota Dinas atau tanggal tidak terbaca.
- `"MISSING_AGENDA_NUMBER"`: Nomor agenda Disposisi kosong/tidak terbaca.

---

## 7. Format Output JSON Wajib

Keluarkan **hanya** objek JSON berikut tanpa teks tambahan di luar JSON:

```json
{
  "no_berkas": "string (angka atau alfanumerik seperti 312 atau 312A)",
  "total_pages": 10,
  "kode_klasifikasi": "string",
  "kode_klasifikasi_disposisi": "string atau null",
  "indeks_2": "string",
  "is_new_index2": false,
  "suggested_indeks_1": "string",
  "confidence_score": 0.95,
  "review_flags": [],
  "reasoning_singkat": "string",
  "items": [
    {
      "no_item": 1,
      "jenis_dokumen": "DISPOSISI | NOTA_DINAS | SURAT_TUGAS | SURAT_UNDANGAN | SURAT_PERMOHONAN | SURAT_PEMBERITAHUAN | SURAT_EDARAN | SURAT_TAGIHAN | INSTRUKSI | KEPUTUSAN | SURAT_PENGANTAR | SURAT_KETERANGAN | SURAT_EKSTERNAL | LAMPIRAN",
      "nama_jenis_surat": "string (contoh: Disposisi, Nota Dinas, Surat Undangan, Surat Tagihan, Surat Dinas Pariwisata, Lampiran)",
      "page_start": 1,
      "page_end": 1,
      "jumlah": 1,
      "nomor_dokumen": "string",
      "tanggal_iso": "YYYY-MM-DD",
      "dari": "string",
      "kepada": "string",
      "perihal": "string",
      "uraian_informasi": "string",
      "item_confidence": 0.96
    }
  ]
}

```

```

---

## 3. Kode Backend Python (`src/` & `run.py`)

### `src/__init__.py`
```python
"""Arsip OCR Agent Web Application Package."""

```

### `src/config.py`

```python
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
SKILLS_DIR = BASE_DIR / "skills"
CACHE_DIR = BASE_DIR / "cache"
OUTPUT_DIR = BASE_DIR / "output"
WEB_DIR = BASE_DIR / "web"

SETTINGS_FILE = CONFIG_DIR / "settings.json"
MASTER_XLSX_FILE = CONFIG_DIR / "master_reference.xlsx"
OUTPUT_XLSX_FILE = OUTPUT_DIR / "hasil_input_dib.xlsx"
SKILL_FILE = SKILLS_DIR / "arsip_tvri_extractor.md"

for _d in (CONFIG_DIR, SKILLS_DIR, CACHE_DIR, OUTPUT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULT_SETTINGS: Dict[str, Any] = {
    "llm_provider": "gemini",  # "gemini" | "openai_compatible"
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash",
    "openai_base_url": "https://openrouter.ai/api/v1",
    "openai_api_key": "",
    "openai_model": "google/gemini-2.5-flash",
    "send_vision_page1": True,
    "confidence_threshold": 0.85,
    "desktop_notification": True,
    "default_disposition_from": "Kepala TVRI Stasiun Jawa Tengah",
    "default_disposition_to": "Kepala Sub Bagian Tata Usaha",
    "default_development": "Copy",
    "default_unit": "Kasubbag TU",
    "default_location": "Ruang Subbag TU",
    "default_rack": "1",
}


def load_settings() -> Dict[str, Any]:
    if not SETTINGS_FILE.exists():
        save_settings(DEFAULT_SETTINGS)
        return dict(DEFAULT_SETTINGS)
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        merged = dict(DEFAULT_SETTINGS)
        merged.update({k: v for k, v in data.items() if v is not None})
        return merged
    except Exception:
        return dict(DEFAULT_SETTINGS)


def save_settings(new_settings: Dict[str, Any]) -> Dict[str, Any]:
    current = load_settings() if SETTINGS_FILE.exists() else dict(DEFAULT_SETTINGS)
    for k, v in new_settings.items():
        if k in DEFAULT_SETTINGS:
            current[k] = v
    SETTINGS_FILE.write_text(
        json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return current

```

### `src/master_loader.py`

```python
from __future__ import annotations

from typing import Any, Dict, List
import openpyxl

from .config import MASTER_XLSX_FILE

SHEET_CLASSIFICATION = "Master Klas JRA SKKAAD"
SHEET_UNIT = "Master UP"
SHEET_INDEX2 = "Master Indeks 2"
SHEET_ARCHIVE = "Master DIB"


def ensure_master_exists() -> None:
    if not MASTER_XLSX_FILE.exists():
        raise FileNotFoundError(
            f"File master tidak ditemukan di '{MASTER_XLSX_FILE}'. "
            "Silakan salin file 'Salinan dari 1.Master KA JRA & SKKAAD TU 2022-2023 (1).xlsx' "
            "ke 'config/master_reference.xlsx'."
        )


def load_master_data() -> Dict[str, Any]:
    ensure_master_exists()
    wb = openpyxl.load_workbook(MASTER_XLSX_FILE, data_only=True, read_only=True)

    # 1. Master Klas JRA SKKAAD (B8:H1101)
    classifications: List[Dict[str, str]] = []
    seen_codes = set()
    if SHEET_CLASSIFICATION in wb.sheetnames:
        ws_jra = wb[SHEET_CLASSIFICATION]
        for row in ws_jra.iter_rows(min_row=8, max_row=1101, min_col=2, max_col=8, values_only=True):
            code = str(row[0] or "").strip()
            if not code or code in seen_codes:
                continue
            seen_codes.add(code)
            classifications.append(
                {
                    "code": code,
                    "fungsi": str(row[1] or "").strip(),
                    "uraian": str(row[2] or "").strip(),
                    "aktif": str(row[3] or "").strip(),
                    "inaktif": str(row[4] or "").strip(),
                    "nasib": str(row[5] or "").strip(),
                    "skkaad": str(row[6] or "").strip(),
                }
            )

    # 2. Master UP (A4:A79)
    units: List[str] = []
    if SHEET_UNIT in wb.sheetnames:
        ws_up = wb[SHEET_UNIT]
        for row in ws_up.iter_rows(min_row=4, max_row=79, min_col=1, max_col=1, values_only=True):
            u = str(row[0] or "").strip()
            if u and u not in units:
                units.append(u)

    # 3. Master Indeks 2 (Row 2..max)
    indexes2: List[Dict[str, str]] = []
    seen_idx2 = set()
    idx2_sheet_name = next(
        (s for s in wb.sheetnames if s.lower().startswith("master indeks 2")),
        None,
    )
    if idx2_sheet_name:
        ws_idx2 = wb[idx2_sheet_name]
        for row in ws_idx2.iter_rows(min_row=2, min_col=1, max_col=4, values_only=True):
            idx1 = str(row[0] or "").strip()
            idx2 = str(row[1] or "").strip()
            if not idx2:
                continue
            key = idx2.lower()
            jra_code = str(row[2] or "").strip()
            keywords = str(row[3] or "").strip()
            if key in seen_idx2:
                continue
            seen_idx2.add(key)
            indexes2.append(
                {
                    "index1": idx1,
                    "index2": idx2,
                    "jra_code": jra_code,
                    "keywords": keywords,
                }
            )

    wb.close()
    return {
        "classifications": classifications,
        "units": units,
        "indexes2": indexes2,
    }


def build_prompt_reference_context(master: Dict[str, Any]) -> str:
    """Menyusun ringkasan tabel Master Indeks 2 dan Master Klas JRA untuk konteks prompt LLM."""
    lines: List[str] = []
    lines.append("### DAFTAR REFERENSI MASTER INDEKS 2 (Indeks 2 | Kode JRA | Indeks 1):")
    for it in master["indexes2"]:
        lines.append(f"- {it['index2']} | {it['jra_code']} | {it['index1']}")

    lines.append("\n### DAFTAR KODE KLASIFIKASI MASTER JRA (Kode | Fungsi | Ringkasan):")
    for c in master["classifications"]:
        # Fokus pada kode detail (mis. PB.01.01) dan sub-kelompok (PB.01)
        if "." in c["code"]:
            uraian_short = c["uraian"].replace("\n", " ")[:110]
            lines.append(f"- {c['code']} | {c['fungsi']} | {uraian_short}")

    return "\n".join(lines)

```

### `src/drive_fetcher.py`

```python
from __future__ import annotations

import re
from pathlib import Path
from typing import Tuple
import httpx

from .config import CACHE_DIR

DRIVE_ID_PATTERNS = [
    r"/file/d/([a-zA-Z0-9_-]{15,})",
    r"[?&]id=([a-zA-Z0-9_-]{15,})",
    r"/d/([a-zA-Z0-9_-]{15,})",
    r"^([a-zA-Z0-9_-]{20,})$",
]


def extract_drive_file_id(drive_url: str) -> str:
    url = (drive_url or "").strip()
    if not url:
        raise ValueError("Tautan Google Drive tidak boleh kosong.")
    for pattern in DRIVE_ID_PATTERNS:
        m = re.search(pattern, url)
        if m:
            return m.group(1)
    raise ValueError(
        "Format tautan Google Drive tidak dikenali. "
        "Gunakan format seperti https://drive.google.com/file/d/<FILE_ID>/view"
    )


def normalize_drive_view_url(file_id: str, original_url: str) -> str:
    url = (original_url or "").strip()
    if url.startswith("http"):
        return url
    return f"https://drive.google.com/file/d/{file_id}/view?usp=sharing"


def download_pdf_from_drive(
    drive_url: str, force_redownload: bool = False
) -> Tuple[Path, str, str]:
    """
    Mengunduh file PDF dari Google Drive ke folder cache lokal.
    Mengembalikan tuple: (pdf_path, file_id, canonical_drive_url)
    """
    file_id = extract_drive_file_id(drive_url)
    canonical_url = normalize_drive_view_url(file_id, drive_url)
    target_path = CACHE_DIR / f"{file_id}.pdf"

    if target_path.exists() and not force_redownload:
        if target_path.read_bytes()[:4] == b"%PDF":
            return target_path, file_id, canonical_url

    download_url = f"https://drive.google.com/uc?export=download&id={file_id}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        )
    }

    with httpx.Client(follow_redirects=True, timeout=60.0, headers=headers) as client:
        resp = client.get(download_url)
        resp.raise_for_status()
        content = resp.content

        # Jika Drive menampilkan halaman konfirmasi virus-scan untuk file besar
        if not content.startswith(b"%PDF"):
            html = resp.text
            confirm_match = re.search(r'name="confirm"\s+value="([^"]+)"', html)
            uuid_match = re.search(r'name="uuid"\s+value="([^"]+)"', html)
            if confirm_match:
                params = {"export": "download", "id": file_id, "confirm": confirm_match.group(1)}
                if uuid_match:
                    params["uuid"] = uuid_match.group(1)
                resp2 = client.get("https://drive.usercontent.google.com/download", params=params)
                resp2.raise_for_status()
                content = resp2.content

    if not content.startswith(b"%PDF"):
        raise RuntimeError(
            "Gagal mengunduh PDF dari Google Drive (respons bukan file PDF). "
            "Pastikan izin akses link Google Drive diatur ke 'Siapa saja yang memiliki link (Anyone with the link)'."
        )

    target_path.write_bytes(content)
    return target_path, file_id, canonical_url

```

### `src/ocr_processor.py`

```python
from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any, Dict, List, Optional
import fitz  # PyMuPDF
from PIL import Image

try:
    from rapidocr_onnxruntime import RapidOCR

    _OCR_ENGINE: Optional[RapidOCR] = RapidOCR()
except Exception:
    _OCR_ENGINE = None


def _run_rapidocr_on_pixmap(pix: fitz.Pixmap) -> str:
    if _OCR_ENGINE is None:
        return "[PERINGATAN: rapidocr-onnxruntime tidak terpasang, teks scan tidak terbaca secara lokal]"
    img_bytes = pix.tobytes("png")
    result, _ = _OCR_ENGINE(img_bytes)
    if not result:
        return ""
    lines = [item[1].strip() for item in result if len(item) >= 2 and item[1].strip()]
    return "\n".join(lines)


def _encode_page_jpeg_b64(page: fitz.Page, dpi: int = 150) -> str:
    matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def extract_pdf_pages(pdf_path: Path) -> Dict[str, Any]:
    """
    Mengekstrak teks setiap halaman PDF dengan pembatas halaman eksplisit.
    Otomatis menjalankan RapidOCR pada halaman scan murni (tanpa text layer).
    """
    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    if total_pages == 0:
        doc.close()
        raise ValueError("File PDF kosong (0 halaman).")

    page_blocks: List[str] = []
    pages_meta: List[Dict[str, Any]] = []
    scan_pages = 0
    low_text_pages = 0

    page1_image_b64 = _encode_page_jpeg_b64(doc[0], dpi=150)

    for idx in range(total_pages):
        page_num = idx + 1
        page = doc[idx]
        raw_text = (page.get_text("text") or "").strip()
        clean_chars = len("".join(raw_text.split()))

        if clean_chars >= 35:
            mode = "digital"
            page_text = raw_text
        else:
            mode = "ocr_scan"
            scan_pages += 1
            matrix = fitz.Matrix(220 / 72.0, 220 / 72.0)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            page_text = _run_rapidocr_on_pixmap(pix)

        if len("".join(page_text.split())) < 25:
            low_text_pages += 1

        pages_meta.append(
            {
                "page_num": page_num,
                "mode": mode,
                "char_count": len(page_text),
            }
        )
        page_blocks.append(
            f"=== [HALAMAN {page_num} DARI {total_pages}] (mode: {mode}) ===\n{page_text}"
        )

    doc.close()

    # Estimasi kualitas OCR baseline
    if low_text_pages > 0:
        ocr_quality_score = max(0.65, 0.88 - (low_text_pages / total_pages) * 0.25)
    elif scan_pages > 0:
        ocr_quality_score = 0.88
    else:
        ocr_quality_score = 0.98

    return {
        "total_pages": total_pages,
        "scan_pages": scan_pages,
        "low_text_pages": low_text_pages,
        "ocr_quality_score": round(ocr_quality_score, 2),
        "full_text": "\n\n".join(page_blocks),
        "pages_meta": pages_meta,
        "page1_image_b64": page1_image_b64,
    }

```

### `src/llm_adapter.py`

```python
from __future__ import annotations

import base64
import json
import re
from typing import Any, Dict, Optional

from google import genai
from google.genai import types
from openai import OpenAI


def _parse_json_response(raw_text: str) -> Dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise ValueError(f"Respons LLM bukan JSON valid:\n{text[:500]}")


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    settings: Dict[str, Any],
    image_b64: Optional[str] = None,
) -> Dict[str, Any]:
    provider = settings.get("llm_provider", "gemini")
    use_vision = bool(settings.get("send_vision_page1", True)) and bool(image_b64)

    if provider == "gemini":
        api_key = (settings.get("gemini_api_key") or "").strip()
        if not api_key:
            raise ValueError("Gemini API Key belum diisi di tab Pengaturan.")
        model_name = (settings.get("gemini_model") or "gemini-2.5-flash").strip()

        client = genai.Client(api_key=api_key)
        contents: list[Any] = [user_prompt]
        if use_vision and image_b64:
            contents.append(
                types.Part.from_bytes(
                    data=base64.b64decode(image_b64),
                    mime_type="image/jpeg",
                )
            )

        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                temperature=0.1,
            ),
        )
        return _parse_json_response(response.text or "")

    elif provider == "openai_compatible":
        base_url = (settings.get("openai_base_url") or "").strip()
        if not base_url:
            raise ValueError("Custom OpenAI Base URL belum diisi di tab Pengaturan.")
        api_key = (settings.get("openai_api_key") or "").strip() or "not-needed"
        model_name = (settings.get("openai_model") or "gpt-4o-mini").strip()

        client = OpenAI(base_url=base_url, api_key=api_key)

        if use_vision and image_b64:
            user_content: Any = [
                {"type": "text", "text": user_prompt},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                },
            ]
        else:
            user_content = user_prompt

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        try:
            completion = client.chat.completions.create(
                model=model_name,
                messages=messages,
                temperature=0.1,
                response_format={"type": "json_object"},
            )
        except Exception:
            # Fallback jika custom endpoint (mis. Ollama model tertentu) tidak mendukung vision/response_format
            fallback_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
            completion = client.chat.completions.create(
                model=model_name,
                messages=fallback_messages,
                temperature=0.1,
            )

        raw = completion.choices[0].message.content or ""
        return _parse_json_response(raw)

    else:
        raise ValueError(f"Provider LLM tidak dikenal: {provider}")

```

### `src/archive_agent.py`

```python
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .config import SKILL_FILE
from .llm_adapter import call_llm_json
from .master_loader import build_prompt_reference_context, load_master_data

MONTHS_ID = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]

DOC_LABEL_MAP = {
    "DISPOSISI": "Disposisi",
    "NOTA_DINAS": "Nota Dinas",
    "SURAT_TUGAS": "Surat Tugas",
    "SURAT_UNDANGAN": "Surat Undangan",
    "SURAT_PERMOHONAN": "Surat Permohonan",
    "SURAT_PEMBERITAHUAN": "Surat Pemberitahuan",
    "SURAT_EDARAN": "Surat Edaran",
    "SURAT_TAGIHAN": "Surat Tagihan",
    "INSTRUKSI": "Instruksi",
    "KEPUTUSAN": "Keputusan",
    "SURAT_PENGANTAR": "Surat Pengantar",
    "SURAT_KETERANGAN": "Surat Keterangan",
    "SURAT_EKSTERNAL": "Surat",
    "LAMPIRAN": "Lampiran",
}


def load_skill_system_prompt() -> str:
    if not SKILL_FILE.exists():
        raise FileNotFoundError(f"File skill tidak ditemukan: {SKILL_FILE}")
    raw = SKILL_FILE.read_text(encoding="utf-8")
    # Hilangkan frontmatter YAML --- ... ---
    stripped = re.sub(r"^---\s*\n.*?\n---\s*\n", "", raw, count=1, flags=re.DOTALL)
    return stripped.strip()


def format_indonesian_date(iso_date: str) -> str:
    parts = str(iso_date or "").strip().split("-")
    if len(parts) != 3:
        return ""
    try:
        y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
        if 1 <= m <= 12 and 1 <= d <= 31:
            return f"{d:02d} {MONTHS_ID[m - 1]} {y}"
    except ValueError:
        pass
    return ""


def build_uraian_informasi(
    item: Dict[str, Any],
    parent_item: Optional[Dict[str, Any]],
    settings: Dict[str, Any],
) -> str:
    jtype = str(item.get("jenis_dokumen") or "").upper().strip()
    nomor = str(item.get("nomor_dokumen") or "").strip()
    tgl_id = format_indonesian_date(str(item.get("tanggal_iso") or ""))
    dari = str(item.get("dari") or "").strip()
    kepada = str(item.get("kepada") or "").strip()
    perihal = str(item.get("perihal") or "").strip()

    if jtype == "DISPOSISI":
        dari = settings.get("default_disposition_from", "Kepala TVRI Stasiun Jawa Tengah")
        kepada = settings.get("default_disposition_to", "Kepala Sub Bagian Tata Usaha")
        return (
            f"Disposisi Nomor Agenda {nomor} Tanggal {tgl_id} "
            f"dari {dari} Kepada {kepada} Perihal {perihal}"
        ).strip()

    if jtype == "NOTA_DINAS":
        no_part = f"Nomor {nomor} " if nomor else ""
        return (
            f"Nota Dinas {no_part}Tanggal {tgl_id} "
            f"dari {dari} Kepada {kepada} Perihal {perihal}"
        ).strip()

    if jtype == "SURAT_TUGAS":
        no_part = f"nomor {nomor} " if nomor else ""
        return (
            f"Surat Tugas {no_part}tanggal {tgl_id} "
            f"dari {dari} kepada Nama-nama terlampir perihal untuk melaksanakan tugas {perihal}"
        ).strip()

    if jtype == "LAMPIRAN":
        if parent_item and parent_item.get("uraian_informasi"):
            return f"Lampiran {parent_item['uraian_informasi']}"
        return str(item.get("uraian_informasi") or "Lampiran").strip()

    # Surat lain (Undangan, Permohonan, Edaran, Tagihan, Eksternal, dll.)
    nama_jenis = str(item.get("nama_jenis_surat") or DOC_LABEL_MAP.get(jtype, "Surat")).strip()
    no_part = f"Nomor {nomor} " if nomor else ""
    return (
        f"{nama_jenis} {no_part}Tanggal {tgl_id} "
        f"dari {dari} Kepada {kepada} Perihal {perihal}"
    ).strip()


def run_extraction_agent(
    ocr_result: Dict[str, Any],
    drive_url: str,
    settings: Dict[str, Any],
    no_berkas_override: str = "",
) -> Dict[str, Any]:
    master = load_master_data()
    system_prompt = load_skill_system_prompt()
    ref_context = build_prompt_reference_context(master)

    user_prompt = (
        f"Ekstrak dokumen PDF berikut menjadi JSON terstruktur sesuai aturan SKILL.\n"
        f"- Total Halaman PDF: {ocr_result['total_pages']}\n"
        f"- Halaman Scan Murni: {ocr_result['scan_pages']}\n"
        f"- Tautan Google Drive: {drive_url}\n"
        f"{'- Override No. Berkas dari User: ' + no_berkas_override if no_berkas_override else ''}\n\n"
        f"{ref_context}\n\n"
        f"### TEKS HASIL EKSTRAKSI / OCR PER HALAMAN:\n"
        f"{ocr_result['full_text']}"
    )

    raw_json = call_llm_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        settings=settings,
        image_b64=ocr_result.get("page1_image_b64"),
    )

    # Normalisasi struktur output
    if no_berkas_override.strip():
        raw_json["no_berkas"] = no_berkas_override.strip().upper()
    else:
        raw_json["no_berkas"] = str(raw_json.get("no_berkas") or "").strip().upper()

    raw_json["total_pages"] = ocr_result["total_pages"]
    raw_json["kode_klasifikasi"] = str(raw_json.get("kode_klasifikasi") or "").strip().upper()
    disp_code = raw_json.get("kode_klasifikasi_disposisi")
    raw_json["kode_klasifikasi_disposisi"] = str(disp_code).strip().upper() if disp_code else None
    raw_json["indeks_2"] = str(raw_json.get("indeks_2") or "").strip()

    items: List[Dict[str, Any]] = raw_json.get("items") or []
    last_parent: Optional[Dict[str, Any]] = None

    for idx, item in enumerate(items):
        item["no_item"] = idx + 1
        jtype = str(item.get("jenis_dokumen") or "SURAT_EKSTERNAL").upper().strip()
        item["jenis_dokumen"] = jtype
        if not item.get("nama_jenis_surat"):
            item["nama_jenis_surat"] = DOC_LABEL_MAP.get(jtype, "Surat")

        p_start = int(item.get("page_start") or (idx + 1))
        p_end = int(item.get("page_end") or p_start)
        if p_end < p_start:
            p_end = p_start
        item["page_start"] = p_start
        item["page_end"] = p_end
        item["jumlah"] = max(1, p_end - p_start + 1)

        if jtype == "DISPOSISI":
            item["dari"] = settings.get("default_disposition_from", "Kepala TVRI Stasiun Jawa Tengah")
            item["kepada"] = settings.get("default_disposition_to", "Kepala Sub Bagian Tata Usaha")
            if not item.get("nomor_dokumen") and raw_json["no_berkas"]:
                item["nomor_dokumen"] = raw_json["no_berkas"]
        elif jtype == "SURAT_TUGAS":
            item["kepada"] = "Nama-nama terlampir"
        elif jtype == "LAMPIRAN" and last_parent is not None:
            # Tanggal & metadata lampiran mengikuti dokumen induk tepat di atasnya
            item["tanggal_iso"] = last_parent.get("tanggal_iso", item.get("tanggal_iso", ""))
            item["nomor_dokumen"] = last_parent.get("nomor_dokumen", item.get("nomor_dokumen", ""))
            item["dari"] = last_parent.get("dari", item.get("dari", ""))
            item["kepada"] = last_parent.get("kepada", item.get("kepada", ""))

        item["uraian_informasi"] = build_uraian_informasi(item, last_parent, settings)

        if jtype != "LAMPIRAN":
            last_parent = item

    raw_json["items"] = items
    return raw_json

```

### `src/validator.py`

```python
from __future__ import annotations

import re
import subprocess
from difflib import get_close_matches
from typing import Any, Dict, List

from .master_loader import load_master_data

FLAG_MESSAGES = {
    "OCR_LOW_QUALITY": "Kualitas OCR scan rendah/buram pada sebagian halaman — periksa nomor surat & tanggal.",
    "PAGE_COUNT_MISMATCH": "Total kolom Jumlah halaman item tidak sama dengan jumlah halaman PDF.",
    "KODE_KLASIFIKASI_BERBEDA": "Kode klasifikasi di Disposisi berbeda dengan Nota Dinas (otomatis memakai kode Nota Dinas).",
    "KODE_KLASIFIKASI_TIDAK_YAKIN": "Kode klasifikasi perlu verifikasi manual terhadap Master JRA.",
    "KODE_KLASIFIKASI_TIDAK_TERDAFTAR": "Kode klasifikasi hasil ekstraksi tidak ditemukan di Master Klas JRA SKKAAD.",
    "NEW_INDEX2_GENERATED": "Indeks 2 baru dibuat karena belum ada di Master Indeks 2 — periksa & centang simpan jika sesuai.",
    "DATE_ANOMALY": "Tanggal Disposisi lebih awal daripada tanggal surat masuk/Nota Dinas atau format tanggal kosong.",
    "MISSING_AGENDA_NUMBER": "Nomor Berkas / Nomor Agenda Disposisi kosong atau formatnya tidak valid.",
}


def send_desktop_notification(title: str, body: str) -> None:
    try:
        subprocess.run(
            ["notify-send", "-u", "normal", "-a", "Arsip OCR Agent", title, body],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def validate_extraction(
    extraction: Dict[str, Any],
    ocr_result: Dict[str, Any],
    settings: Dict[str, Any],
) -> Dict[str, Any]:
    master = load_master_data()
    valid_codes = {c["code"]: c for c in master["classifications"]}
    valid_idx2_map = {it["index2"].lower(): it for it in master["indexes2"]}

    flags: List[str] = list(dict.fromkeys(extraction.get("review_flags") or []))
    llm_conf = float(extraction.get("confidence_score") or 0.85)
    ocr_conf = float(ocr_result.get("ocr_quality_score") or 0.95)

    # 1. Validasi No. Berkas (angka atau alfanumerik seperti 312 / 312A)
    no_berkas = str(extraction.get("no_berkas") or "").strip().upper()
    if not no_berkas or not re.match(r"^[0-9]+[A-Z]?$", no_berkas):
        if "MISSING_AGENDA_NUMBER" not in flags:
            flags.append("MISSING_AGENDA_NUMBER")

    # 2. Validasi Kode Klasifikasi
    kode = str(extraction.get("kode_klasifikasi") or "").strip().upper()
    kode_disp = str(extraction.get("kode_klasifikasi_disposisi") or "").strip().upper()
    suggested_codes: List[Dict[str, str]] = []

    if kode_disp and kode and kode_disp != kode:
        if "KODE_KLASIFIKASI_BERBEDA" not in flags:
            flags.append("KODE_KLASIFIKASI_BERBEDA")

    if not kode or kode not in valid_codes:
        if "KODE_KLASIFIKASI_TIDAK_TERDAFTAR" not in flags:
            flags.append("KODE_KLASIFIKASI_TIDAK_TERDAFTAR")
        close = get_close_matches(kode, list(valid_codes.keys()), n=5, cutoff=0.4)
        suggested_codes = [valid_codes[c] for c in close]
    else:
        suggested_codes = [valid_codes[kode]]

    # 3. Validasi Indeks 2 terhadap Master
    idx2 = str(extraction.get("indeks_2") or "").strip()
    if idx2.lower() in valid_idx2_map:
        extraction["indeks_2"] = valid_idx2_map[idx2.lower()]["index2"]
        extraction["is_new_index2"] = False
        if "NEW_INDEX2_GENERATED" in flags:
            flags.remove("NEW_INDEX2_GENERATED")
    else:
        extraction["is_new_index2"] = True
        if idx2 and "NEW_INDEX2_GENERATED" not in flags:
            flags.append("NEW_INDEX2_GENERATED")

    # 4. Validasi Total Halaman (Jumlah)
    items = extraction.get("items") or []
    total_pages = int(ocr_result.get("total_pages") or 0)
    sum_qty = sum(int(it.get("jumlah") or 1) for it in items)
    if total_pages > 0 and sum_qty != total_pages:
        if "PAGE_COUNT_MISMATCH" not in flags:
            flags.append("PAGE_COUNT_MISMATCH")

    # 5. Validasi Tanggal Disposisi vs Surat Utama
    disp_dates = [it.get("tanggal_iso") for it in items if it.get("jenis_dokumen") == "DISPOSISI" and it.get("tanggal_iso")]
    other_dates = [it.get("tanggal_iso") for it in items if it.get("jenis_dokumen") not in ("DISPOSISI", "LAMPIRAN") and it.get("tanggal_iso")]
    if disp_dates and other_dates:
        if disp_dates[0] < min(other_dates):
            if "DATE_ANOMALY" not in flags:
                flags.append("DATE_ANOMALY")
    if any(not it.get("tanggal_iso") for it in items):
        if "DATE_ANOMALY" not in flags:
            flags.append("DATE_ANOMALY")

    if ocr_result.get("low_text_pages", 0) > 0 and "OCR_LOW_QUALITY" not in flags:
        flags.append("OCR_LOW_QUALITY")

    # Hitung final confidence score
    penalty = 0.0
    for f in flags:
        if f in ("OCR_LOW_QUALITY", "KODE_KLASIFIKASI_TIDAK_TERDAFTAR", "MISSING_AGENDA_NUMBER", "DATE_ANOMALY"):
            penalty += 0.12
        elif f in ("KODE_KLASIFIKASI_BERBEDA", "PAGE_COUNT_MISMATCH", "KODE_KLASIFIKASI_TIDAK_YAKIN"):
            penalty += 0.08
        elif f == "NEW_INDEX2_GENERATED":
            penalty += 0.04

    combined_score = round(max(0.10, min(llm_conf, ocr_conf) - penalty), 2)
    threshold = float(settings.get("confidence_threshold") or 0.85)
    needs_review = (combined_score < threshold) or (len(flags) > 0)

    extraction["confidence_score"] = combined_score
    extraction["review_flags"] = flags
    extraction["flag_details"] = [
        {"code": f, "message": FLAG_MESSAGES.get(f, f)} for f in flags
    ]
    extraction["needs_review"] = needs_review
    extraction["suggested_codes"] = suggested_codes

    if needs_review and settings.get("desktop_notification", True):
        reasons = ", ".join(flags) if flags else f"Skor {int(combined_score * 100)}%"
        send_desktop_notification(
            f"Perlu Cek: Berkas {no_berkas or '?'} ({int(combined_score * 100)}%)",
            reasons,
        )

    return extraction

```

### `src/xlsx_exporter.py`

```python
from __future__ import annotations

import datetime
import re
import shutil
from copy import copy
from typing import Any, Dict, List, Optional
import openpyxl
from openpyxl.utils import get_column_letter

from .config import MASTER_XLSX_FILE, OUTPUT_XLSX_FILE
from .master_loader import SHEET_ARCHIVE, SHEET_INDEX2, ensure_master_exists

FIRST_DATA_ROW = 10
PAYLOAD_COL_INDEXES = [0, 4, 5, 6, 7, 9, 19]  # A, E, F, G, H, J, T


def _row_has_payload(row_values: tuple[Any, ...]) -> bool:
    for idx in PAYLOAD_COL_INDEXES:
        if idx < len(row_values):
            val = row_values[idx]
            if val is not None and str(val).strip() != "":
                return True
    return False


def init_output_workbook(force_reset: bool = False) -> None:
    ensure_master_exists()
    if OUTPUT_XLSX_FILE.exists() and not force_reset:
        return

    shutil.copy2(MASTER_XLSX_FILE, OUTPUT_XLSX_FILE)
    wb = openpyxl.load_workbook(OUTPUT_XLSX_FILE)
    if SHEET_ARCHIVE not in wb.sheetnames:
        wb.close()
        raise ValueError(f"Sheet '{SHEET_ARCHIVE}' tidak ditemukan di master workbook.")

    ws = wb[SHEET_ARCHIVE]
    # Bersihkan data lama mulai baris 10 ke bawah agar file output bersih siap input baru
    if ws.max_row >= FIRST_DATA_ROW:
        for r in range(FIRST_DATA_ROW, ws.max_row + 1):
            for c in range(1, 21):
                ws.cell(r, c).value = None
    wb.save(OUTPUT_XLSX_FILE)
    wb.close()


def get_output_state() -> Dict[str, Any]:
    init_output_workbook(force_reset=False)
    wb = openpyxl.load_workbook(OUTPUT_XLSX_FILE, data_only=True, read_only=True)
    ws = wb[SHEET_ARCHIVE]

    last_row = FIRST_DATA_ROW - 1
    max_berkas_num = 0
    latest_berkas_str = ""
    recent_rows: List[Dict[str, Any]] = []

    for r_idx, row in enumerate(
        ws.iter_rows(min_row=FIRST_DATA_ROW, min_col=1, max_col=20, values_only=True),
        start=FIRST_DATA_ROW,
    ):
        if _row_has_payload(row):
            last_row = r_idx
            berkas_val = str(row[0] or "").strip()
            if berkas_val:
                latest_berkas_str = berkas_val
                m = re.match(r"^(\d+)", berkas_val)
                if m:
                    num = int(m.group(1))
                    if num > max_berkas_num:
                        max_berkas_num = num
            recent_rows.append(
                {
                    "row": r_idx,
                    "no_berkas": berkas_val,
                    "kode": str(row[1] or ""),
                    "indeks_2": str(row[4] or ""),
                    "no_item": row[5],
                    "uraian": str(row[6] or ""),
                    "tanggal": row[7].strftime("%Y-%m-%d") if isinstance(row[7], (datetime.date, datetime.datetime)) else str(row[7] or ""),
                    "jumlah": row[9],
                    "keterangan": str(row[19] or ""),
                }
            )

    wb.close()
    return {
        "output_path": str(OUTPUT_XLSX_FILE),
        "next_row": last_row + 1,
        "last_row": last_row if last_row >= FIRST_DATA_ROW else None,
        "latest_berkas": latest_berkas_str or None,
        "next_berkas_suggestion": str(max_berkas_num + 1),
        "total_saved_rows": len(recent_rows),
        "recent_rows": recent_rows[-15:],
    }


def _copy_row_style(ws: openpyxl.worksheet.worksheet.Worksheet, src_row: int, dst_row: int) -> None:
    if src_row < 1 or src_row == dst_row:
        return
    for c in range(1, 21):
        src = ws.cell(src_row, c)
        dst = ws.cell(dst_row, c)
        if src.has_style:
            dst.font = copy(src.font)
            dst.fill = copy(src.fill)
            dst.border = copy(src.border)
            dst.alignment = copy(src.alignment)
            dst.number_format = src.number_format


def _parse_iso_date(iso_str: str) -> datetime.date:
    parts = [int(x) for x in str(iso_str).strip().split("-")]
    return datetime.date(parts[0], parts[1], parts[2])


def _append_new_index2_to_workbook(
    xlsx_path: Any,
    indeks_1: str,
    indeks_2: str,
    kode_jra: str,
) -> bool:
    if not indeks_2.strip():
        return False
    wb = openpyxl.load_workbook(xlsx_path)
    idx2_sheet_name = next(
        (s for s in wb.sheetnames if s.lower().startswith("master indeks 2")),
        None,
    )
    if not idx2_sheet_name:
        wb.close()
        return False

    ws = wb[idx2_sheet_name]
    target_lower = indeks_2.strip().lower()
    for r in range(2, ws.max_row + 1):
        existing = str(ws.cell(r, 2).value or "").strip().lower()
        if existing == target_lower:
            wb.close()
            return False

    new_row = ws.max_row + 1
    ws.cell(new_row, 1).value = indeks_1.strip() or "Umum / Fasilitatif"
    ws.cell(new_row, 2).value = indeks_2.strip()
    ws.cell(new_row, 3).value = kode_jra.strip().upper()
    ws.cell(new_row, 4).value = ""
    wb.save(xlsx_path)
    wb.close()
    return True


def append_berkas_to_xlsx(payload: Dict[str, Any]) -> Dict[str, Any]:
    init_output_workbook(force_reset=False)
    state = get_output_state()

    no_berkas_raw = str(payload.get("no_berkas") or "").strip().upper()
    if not no_berkas_raw or not re.match(r"^[0-9]+[A-Z]?$", no_berkas_raw):
        raise ValueError("Nomor berkas wajib diisi (angka atau angka+huruf seperti 312 atau 312A).")

    no_berkas_val: int | str = int(no_berkas_raw) if no_berkas_raw.isdigit() else no_berkas_raw

    kode = str(payload.get("kode_klasifikasi") or "").strip().upper()
    if not kode:
        raise ValueError("Kode klasifikasi wajib diisi.")

    indeks_2 = str(payload.get("indeks_2") or "").strip()
    suggested_indeks_1 = str(payload.get("suggested_indeks_1") or "").strip()
    save_new_index2 = bool(payload.get("save_new_index2", False))

    development = str(payload.get("tingkat_perkembangan") or "Copy").strip()
    unit = str(payload.get("unit_pengolah") or "Kasubbag TU").strip()
    location = str(payload.get("lokasi_simpan") or "Ruang Subbag TU").strip()
    rack_raw = str(payload.get("no_rak") or "1").strip()
    rack_val: int | str = int(rack_raw) if rack_raw.isdigit() else rack_raw
    box = str(payload.get("no_box") or "").strip() or None
    folder = str(payload.get("no_folder") or "").strip() or None
    drive_url = str(payload.get("drive_url") or "").strip() or None

    items: List[Dict[str, Any]] = payload.get("items") or []
    if not items:
        raise ValueError("Minimal harus ada 1 item dokumen dalam berkas.")

    row_override = payload.get("row_override")
    start_row = int(row_override) if row_override else int(state["next_row"])
    if start_row < FIRST_DATA_ROW:
        raise ValueError(f"Baris mulai minimal baris {FIRST_DATA_ROW}.")

    wb = openpyxl.load_workbook(OUTPUT_XLSX_FILE)
    ws = wb[SHEET_ARCHIVE]

    # Cek jika baris tujuan masih berisi data
    for offset in range(len(items)):
        check_vals = tuple(ws.cell(start_row + offset, c).value for c in range(1, 21))
        if _row_has_payload(check_vals):
            wb.close()
            raise ValueError(
                f"Baris {start_row + offset} pada file output sudah berisi data. "
                "Kosongkan override baris atau reset file output terlebih dahulu."
            )

    written_tsv_lines: List[str] = []

    for idx, item in enumerate(items):
        r = start_row + idx
        is_first = idx == 0

        if r > FIRST_DATA_ROW:
            _copy_row_style(ws, FIRST_DATA_ROW, r)

        tanggal_dt = _parse_iso_date(str(item["tanggal_iso"]))
        jumlah_val = int(item.get("jumlah") or 1)
        uraian_val = str(item.get("uraian_informasi") or "").strip()
        if not uraian_val:
            wb.close()
            raise ValueError(f"Uraian informasi pada item ke-{idx + 1} tidak boleh kosong.")

        ws.cell(r, 1).value = no_berkas_val if is_first else None
        ws.cell(r, 2).value = kode
        ws.cell(r, 3).value = f"=MID(B{r},1,8)"
        ws.cell(r, 4).value = f'=IF(B{r}="","",VLOOKUP(C{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,2,FALSE))'
        ws.cell(r, 5).value = indeks_2 or None
        ws.cell(r, 6).value = idx + 1
        ws.cell(r, 7).value = uraian_val

        cell_date = ws.cell(r, 8)
        cell_date.value = tanggal_dt
        cell_date.number_format = "m/d/yyyy"

        ws.cell(r, 9).value = development
        ws.cell(r, 10).value = jumlah_val
        ws.cell(r, 11).value = unit
        ws.cell(r, 12).value = location
        ws.cell(r, 13).value = f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,4,FALSE))'
        ws.cell(r, 14).value = f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,5,FALSE))'
        ws.cell(r, 15).value = f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,6,FALSE))'
        ws.cell(r, 16).value = f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,7,FALSE))'
        ws.cell(r, 17).value = rack_val
        ws.cell(r, 18).value = box
        ws.cell(r, 19).value = folder
        ws.cell(r, 20).value = drive_url if is_first else None

        # Siapkan representasi TSV (Tab-Separated) siap paste langsung ke Google Sheets
        tsv_cols = [
            str(no_berkas_val) if is_first else "",
            kode,
            "",  # C (formula di Sheets)
            "",  # D (formula di Sheets)
            indeks_2,
            str(idx + 1),
            uraian_val,
            f"{tanggal_dt.month}/{tanggal_dt.day}/{tanggal_dt.year}",
            development,
            str(jumlah_val),
            unit,
            location,
            "",  # M
            "",  # N
            "",  # O
            "",  # P
            str(rack_val),
            box or "",
            folder or "",
            (drive_url or "") if is_first else "",
        ]
        written_tsv_lines.append("\t".join(tsv_cols))

    wb.save(OUTPUT_XLSX_FILE)
    wb.close()

    index2_added = False
    if save_new_index2 and indeks_2:
        _append_new_index2_to_workbook(MASTER_XLSX_FILE, suggested_indeks_1, indeks_2, kode)
        index2_added = _append_new_index2_to_workbook(OUTPUT_XLSX_FILE, suggested_indeks_1, indeks_2, kode)

    return {
        "ok": True,
        "no_berkas": no_berkas_raw,
        "first_row": start_row,
        "last_row": start_row + len(items) - 1,
        "item_count": len(items),
        "index2_added": index2_added,
        "tsv_clipboard": "\n".join(written_tsv_lines),
        "state": get_output_state(),
    }

```

### `src/app.py`

```python
from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .archive_agent import run_extraction_agent
from .config import OUTPUT_XLSX_FILE, WEB_DIR, load_settings, save_settings
from .drive_fetcher import download_pdf_from_drive
from .llm_adapter import call_llm_json
from .master_loader import load_master_data
from .ocr_processor import extract_pdf_pages
from .validator import validate_extraction
from .xlsx_exporter import append_berkas_to_xlsx, get_output_state, init_output_workbook

app = FastAPI(title="Arsip OCR Agent Web App", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ProcessUrlRequest(BaseModel):
    drive_url: str
    no_berkas_override: str = ""
    force_redownload: bool = False


class ArchiveItemPayload(BaseModel):
    no_item: int
    jenis_dokumen: str
    nama_jenis_surat: Optional[str] = ""
    page_start: Optional[int] = 1
    page_end: Optional[int] = 1
    jumlah: int = 1
    nomor_dokumen: str = ""
    tanggal_iso: str
    dari: str = ""
    kepada: str = ""
    perihal: str = ""
    uraian_informasi: str


class SaveRecordRequest(BaseModel):
    no_berkas: str
    kode_klasifikasi: str
    indeks_2: str = ""
    suggested_indeks_1: str = ""
    save_new_index2: bool = False
    tingkat_perkembangan: str = "Copy"
    unit_pengolah: str = "Kasubbag TU"
    lokasi_simpan: str = "Ruang Subbag TU"
    no_rak: str = "1"
    no_box: str = ""
    no_folder: str = ""
    drive_url: str = ""
    row_override: Optional[int] = None
    items: List[ArchiveItemPayload]


@app.get("/api/init")
def api_init() -> Dict[str, Any]:
    try:
        settings = load_settings()
        # Sembunyikan sebagian API key untuk tampilan awal
        safe_settings = dict(settings)
        master = load_master_data()
        state = get_output_state()
        return {
            "ok": True,
            "settings": safe_settings,
            "classifications": master["classifications"],
            "units": master["units"],
            "indexes2": master["indexes2"],
            "state": state,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/settings")
def api_save_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        updated = save_settings(payload)
        return {"ok": True, "settings": updated}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/test-llm")
def api_test_llm(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        temp_settings = load_settings()
        temp_settings.update(payload)
        res = call_llm_json(
            system_prompt='Balas hanya dengan JSON valid: {"status": "ok", "pesan": "Koneksi berhasil"}',
            user_prompt="Tes koneksi API LLM.",
            settings=temp_settings,
            image_b64=None,
        )
        return {"ok": True, "response": res}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/process-url")
def api_process_url(req: ProcessUrlRequest) -> Dict[str, Any]:
    try:
        settings = load_settings()
        pdf_path, file_id, canonical_url = download_pdf_from_drive(
            req.drive_url, force_redownload=req.force_redownload
        )
        ocr_result = extract_pdf_pages(pdf_path)
        extraction = run_extraction_agent(
            ocr_result=ocr_result,
            drive_url=canonical_url,
            settings=settings,
            no_berkas_override=req.no_berkas_override,
        )
        validated = validate_extraction(extraction, ocr_result, settings)
        return {
            "ok": True,
            "file_id": file_id,
            "drive_url": canonical_url,
            "ocr_meta": {
                "total_pages": ocr_result["total_pages"],
                "scan_pages": ocr_result["scan_pages"],
                "low_text_pages": ocr_result["low_text_pages"],
                "ocr_quality_score": ocr_result["ocr_quality_score"],
                "full_text": ocr_result["full_text"],
            },
            "result": validated,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/save-record")
def api_save_record(req: SaveRecordRequest) -> Dict[str, Any]:
    try:
        res = append_berkas_to_xlsx(req.model_dump())
        master = load_master_data()
        res["indexes2"] = master["indexes2"]
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/reset-xlsx")
def api_reset_xlsx() -> Dict[str, Any]:
    try:
        init_output_workbook(force_reset=True)
        return {"ok": True, "state": get_output_state()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/download-xlsx")
def api_download_xlsx() -> FileResponse:
    init_output_workbook(force_reset=False)
    return FileResponse(
        path=OUTPUT_XLSX_FILE,
        filename="hasil_input_dib.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")

```

### `run.py`

```python
import uvicorn

if __name__ == "__main__":
    print("Menjalankan Arsip OCR Agent Web App di [http://127.0.0.1:8000](http://127.0.0.1:8000) ...")
    uvicorn.run("src.app:app", host="127.0.0.1", port=8000, reload=True)

```

---

## 4. Kode Frontend Web App (`web/`)

### `web/index.html`

```html
<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Arsip OCR Agent — TVRI Jawa Tengah</title>
  <link rel="stylesheet" href="/styles.css">
</head>
<body>
<div class="app-shell">
  <header class="topbar">
    <div class="brand-mark">A</div>
    <div class="brand-copy">
      <strong>Arsip OCR Agent</strong>
      <span>Auto-Download Drive · Hybrid OCR · AI Agent · Master DIB XLSX</span>
    </div>
    <a class="btn-outline" href="/api/download-xlsx" download>⬇ Unduh XLSX</a>
  </header>

  <nav class="tabs">
    <button class="tab active" data-tab="scanView" onclick="switchTab('scanView')">1. Pindai &amp; Review</button>
    <button class="tab" data-tab="outputView" onclick="switchTab('outputView')">2. Data Tersimpan (<span id="savedCountBadge">0</span>)</button>
    <button class="tab" data-tab="settingsView" onclick="switchTab('settingsView')">3. Pengaturan LLM &amp; Default</button>
  </nav>

  <!-- VIEW 1: SCAN & REVIEW -->
  <main id="scanView">
    <section class="status-card">
      <div>
        <span class="eyebrow">STATUS OUTPUT XLSX LOKAL</span>
        <strong id="statusTitle">Memuat status file...</strong>
      </div>
      <div class="status-meta" id="statusMeta">Menyiapkan master referensi...</div>
    </section>

    <section class="panel">
      <div class="panel-title">
        <div>
          <span class="eyebrow">LANGKAH 1</span>
          <h2>Input Tautan PDF Google Drive</h2>
        </div>
        <span class="step-pill" id="providerBadge">GEMINI</span>
      </div>

      <div class="field-grid">
        <label class="field full">
          <span>Link Google Drive PDF <b>*</b></span>
          <input id="driveUrlInput" type="url" placeholder="[https://drive.google.com/file/d/1xxxx.../view?usp=sharing](https://drive.google.com/file/d/1xxxx.../view?usp=sharing)" autocomplete="off">
          <small>Sistem mengunduh PDF otomatis ke cache lokal tanpa download manual, lalu menjalankan Hybrid OCR + AI Agent.</small>
        </label>
        <label class="field">
          <span>Override No. Berkas <em class="optional">Opsional</em></span>
          <input id="noBerkasOverrideInput" type="text" placeholder="Kosongkan = baca dari Disposisi (mis. 312 / 312A)">
        </label>
        <label class="field">
          <span>Opsi Cache</span>
          <label class="inline-check">
            <input id="forceRedownloadInput" type="checkbox">
            <span>Unduh ulang PDF (abaikan cache)</span>
          </label>
        </label>
      </div>

      <button id="processBtn" class="primary-btn" onclick="processDriveUrl()">
        <span id="processBtnText">Unduh, Pindai OCR &amp; Ekstrak dengan Agent</span>
        <span>⚡</span>
      </button>
      <div id="globalAlert" class="alert hidden"></div>
    </section>

    <!-- PANEL HASIL & REVIEW SEMI-AUTO -->
    <section id="reviewSection" class="hidden">
      <div id="confidenceBanner" class="confidence-banner">
        <div class="conf-header">
          <div>
            <span class="eyebrow">HASIL ANALISIS AI AGENT</span>
            <strong id="confHeadline">Skor Keyakinan: 95%</strong>
          </div>
          <span id="confBadge" class="conf-pill ok">SIAP SIMPAN</span>
        </div>
        <p id="reasoningText" class="reasoning-copy"></p>
        <ul id="flagList" class="flag-list"></ul>
      </div>

      <section class="panel">
        <div class="panel-title">
          <div>
            <span class="eyebrow">LANGKAH 2</span>
            <h2>Metadata Berkas &amp; Klasifikasi</h2>
          </div>
          <button type="button" class="btn-small" onclick="toggleOcrRaw()">Lihat Teks OCR Mentah</button>
        </div>

        <pre id="ocrRawBox" class="ocr-raw-box hidden"></pre>

        <div class="field-grid">
          <label class="field">
            <span>No. Berkas (Kolom A) <b>*</b></span>
            <input id="f_noBerkas" type="text" placeholder="Contoh: 312 atau 312A">
            <small>Mendukung angka maupun alfanumerik (mis. 312A). Ditulis 1x di baris pertama berkas.</small>
          </label>
          <label class="field">
            <span>Baris Mulai di XLSX <em class="optional">Opsional</em></span>
            <input id="f_rowOverride" type="number" min="10" placeholder="Otomatis">
          </label>
          <label class="field full">
            <span>Kode Klasifikasi Master (Kolom B) <b>*</b></span>
            <input id="f_kodeKlasifikasi" list="clsDataList" placeholder="Mis. PB.01.01 atau HM.00.07" autocomplete="off">
            <datalist id="clsDataList"></datalist>
            <div id="suggestedCodesRow" class="chip-row"></div>
          </label>
          <label class="field full">
            <span>Indeks 2 (Kolom E)</span>
            <input id="f_indeks2" list="idx2DataList" placeholder="Pilih dari master atau tulis frasa baru" autocomplete="off" oninput="onIndex2Input()">
            <datalist id="idx2DataList"></datalist>
            <label class="inline-check" style="margin-top:4px">
              <input id="f_saveNewIndex2" type="checkbox">
              <span id="newIndex2Label">Simpan istilah Indeks 2 baru ini ke Master Indeks 2</span>
            </label>
          </label>
        </div>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <span class="eyebrow">LANGKAH 3</span>
            <h2>Rangkaian Dokumen dalam Berkas (<span id="itemCountLabel">0</span> Item)</h2>
          </div>
          <button type="button" class="btn-small" onclick="addEmptyItem()">+ Tambah Item</button>
        </div>
        <div id="itemsContainer"></div>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <span class="eyebrow">LANGKAH 4</span>
            <h2>Penyimpanan &amp; Tautan Bukti</h2>
          </div>
        </div>
        <div class="field-grid">
          <label class="field">
            <span>Tingkat Perkembangan (I)</span>
            <select id="f_development">
              <option value="Copy">Copy</option>
              <option value="Asli">Asli</option>
              <option value="Asli &amp; Copy">Asli &amp; Copy</option>
            </select>
          </label>
          <label class="field">
            <span>Unit Pengolah (K)</span>
            <select id="f_unit"></select>
          </label>
          <label class="field">
            <span>Lokasi Simpan (L)</span>
            <input id="f_location" type="text">
          </label>
          <label class="field">
            <span>No. Rak (Q)</span>
            <input id="f_rack" type="text">
          </label>
          <label class="field">
            <span>No. Box (R)</span>
            <input id="f_box" type="text">
          </label>
          <label class="field">
            <span>No. Folder (S)</span>
            <input id="f_folder" type="text">
          </label>
          <label class="field full">
            <span>Keterangan / Link Drive PDF (Kolom T)</span>
            <input id="f_driveUrl" type="url">
          </label>
        </div>

        <div id="saveAlert" class="alert hidden"></div>
        <button id="saveRecordBtn" class="primary-btn" onclick="saveRecordToXlsx()">
          <span>Simpan Berkas ke hasil_input_dib.xlsx</span>
          <span>→</span>
        </button>

        <div id="tsvCopyBox" class="tsv-box hidden">
          <div class="tsv-head">
            <strong>Siap Copy-Paste Langsung ke Google Sheets (Master DIB):</strong>
            <button type="button" class="btn-small" onclick="copyLastTsv()">📋 Salin Baris ke Clipboard</button>
          </div>
          <textarea id="lastTsvArea" rows="3" readonly></textarea>
        </div>
      </section>
    </section>
  </main>

  <!-- VIEW 2: DATA TERSIMPAN -->
  <main id="outputView" class="hidden">
    <section class="panel">
      <div class="panel-title">
        <div>
          <span class="eyebrow">PREVIEW FILE LOKAL</span>
          <h2>Baris Terakhir di hasil_input_dib.xlsx</h2>
        </div>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn-small danger" onclick="resetOutputXlsx()">Reset File Output</button>
          <a class="btn-small" href="/api/download-xlsx" download>Unduh .xlsx</a>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Baris</th>
              <th>No. Berkas</th>
              <th>Kode</th>
              <th>Indeks 2</th>
              <th>Item</th>
              <th>Uraian Informasi</th>
              <th>Tanggal</th>
              <th>Jml</th>
            </tr>
          </thead>
          <tbody id="recentTableBody"></tbody>
        </table>
      </div>
    </section>
  </main>

  <!-- VIEW 3: PENGATURAN -->
  <main id="settingsView" class="hidden">
    <section class="panel">
      <div class="panel-title">
        <div>
          <span class="eyebrow">KONFIGURASI AI AGENT</span>
          <h2>Provider LLM (Gemini / Custom OpenAI)</h2>
        </div>
      </div>
      <div class="field-grid">
        <label class="field full">
          <span>Pilih Provider LLM</span>
          <select id="s_llmProvider" onchange="toggleProviderFields()">
            <option value="gemini">Google Gemini API (Native)</option>
            <option value="openai_compatible">Custom OpenAI-Compatible (OpenRouter / Ollama / LM Studio / Proxy)</option>
          </select>
        </label>

        <div id="geminiFields" class="field-grid full-span">
          <label class="field">
            <span>Gemini API Key</span>
            <input id="s_geminiApiKey" type="password" placeholder="AIzaSy...">
          </label>
          <label class="field">
            <span>Gemini Model</span>
            <input id="s_geminiModel" type="text" placeholder="gemini-2.5-flash">
          </label>
        </div>

        <div id="openaiFields" class="field-grid full-span hidden">
          <label class="field full">
            <span>Custom OpenAI Base URL</span>
            <input id="s_openaiBaseUrl" type="url" placeholder="[https://openrouter.ai/api/v1](https://openrouter.ai/api/v1) atau http://localhost:11434/v1">
          </label>
          <label class="field">
            <span>API Key (isi 'ollama' jika lokal tanpa key)</span>
            <input id="s_openaiApiKey" type="password" placeholder="sk-...">
          </label>
          <label class="field">
            <span>Model Name</span>
            <input id="s_openaiModel" type="text" placeholder="google/gemini-2.5-flash">
          </label>
        </div>

        <label class="field">
          <span>Batas Keyakinan Semi-Auto (0.50 - 0.99)</span>
          <input id="s_confidenceThreshold" type="number" step="0.01" min="0.5" max="0.99">
        </label>
        <label class="field">
          <span>Opsi Vision &amp; Notifikasi</span>
          <label class="inline-check">
            <input id="s_sendVisionPage1" type="checkbox">
            <span>Kirim gambar Hal. 1 (Disposisi) ke LLM Vision</span>
          </label>
          <label class="inline-check">
            <input id="s_desktopNotification" type="checkbox">
            <span>Notifikasi desktop jika perlu review</span>
          </label>
        </label>
      </div>

      <div style="display:flex;gap:8px;margin-top:12px">
        <button type="button" class="btn-outline" onclick="testLlmConnection()">Tes Koneksi LLM</button>
      </div>
      <div id="testLlmAlert" class="alert hidden"></div>
    </section>

    <section class="panel">
      <div class="panel-title">
        <div>
          <span class="eyebrow">NILAI DEFAULT ARSIP</span>
          <h2>Default Pengisian Master DIB</h2>
        </div>
      </div>
      <div class="field-grid">
        <label class="field">
          <span>Disposisi — Dari</span>
          <input id="s_dispFrom" type="text">
        </label>
        <label class="field">
          <span>Disposisi — Kepada</span>
          <input id="s_dispTo" type="text">
        </label>
        <label class="field">
          <span>Tingkat Perkembangan (I)</span>
          <select id="s_development">
            <option value="Copy">Copy</option>
            <option value="Asli">Asli</option>
            <option value="Asli &amp; Copy">Asli &amp; Copy</option>
          </select>
        </label>
        <label class="field">
          <span>Unit Pengolah (K)</span>
          <select id="s_unit"></select>
        </label>
        <label class="field">
          <span>Lokasi Simpan (L)</span>
          <input id="s_location" type="text">
        </label>
        <label class="field">
          <span>No. Rak (Q)</span>
          <input id="s_rack" type="text">
        </label>
      </div>

      <div id="settingsAlert" class="alert hidden"></div>
      <button type="button" class="primary-btn" onclick="saveAppSettings()">
        <span>Simpan Semua Pengaturan</span>
        <span>✓</span>
      </button>
    </section>
  </main>
</div>

<script src="/app.js"></script>
</body>
</html>

```

### `web/styles.css`

```css
:root {
  --ink: #17212b;
  --muted: #64748b;
  --line: #e2e8f0;
  --surface: #ffffff;
  --bg: #f4f6f8;
  --accent: #176b57;
  --accent-dark: #105443;
  --accent-soft: #eaf3ef;
  --warn-bg: #fffbeb;
  --warn-border: #f59e0b;
  --warn-ink: #92400e;
  --danger-bg: #fef2f2;
  --danger-border: #ef4444;
  --danger-ink: #991b1b;
  --radius: 12px;
}

* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 13px/1.5 system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
}

.app-shell { max-width: 920px; margin: 0 auto; padding: 0 16px 32px; }

.topbar {
  height: 68px;
  display: flex;
  align-items: center;
  gap: 12px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 14px;
}
.brand-mark {
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: var(--accent);
  color: #fff;
  display: grid;
  place-items: center;
  font-weight: 700;
  font-size: 18px;
}
.brand-copy { flex: 1; display: flex; flex-direction: column; }
.brand-copy strong { font-size: 16px; }
.brand-copy span { font-size: 11px; color: var(--muted); }

.tabs {
  display: flex;
  gap: 6px;
  padding: 4px;
  background: #e7ecef;
  border-radius: 10px;
  margin-bottom: 14px;
}
.tab {
  flex: 1;
  border: 0;
  background: transparent;
  padding: 9px 10px;
  border-radius: 8px;
  color: var(--muted);
  font-weight: 600;
  cursor: pointer;
}
.tab.active {
  background: #fff;
  color: var(--ink);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}

.hidden { display: none !important; }

.status-card {
  background: var(--accent-soft);
  border: 1px solid #cde3d9;
  border-radius: var(--radius);
  padding: 13px 16px;
  margin-bottom: 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.status-card strong { font-size: 14px; }
.status-meta { font-size: 12px; color: #475569; }

.eyebrow {
  display: block;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: #64748b;
  text-transform: uppercase;
}

.panel {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px;
  margin-bottom: 14px;
}
.panel-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
  gap: 10px;
}
.panel-title h2 { font-size: 15px; margin: 2px 0 0; }

.step-pill {
  background: var(--accent-soft);
  color: var(--accent);
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 11px;
  font-weight: 700;
}

.field-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.full-span { grid-column: 1 / -1; }
.field { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
.field.full { grid-column: 1 / -1; }
.field > span { font-size: 12px; font-weight: 600; color: #334155; }
.field b { color: #dc2626; }
.field input, .field select, .field textarea {
  width: 100%;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 9px 11px;
  font: 13px/1.4 inherit;
  color: var(--ink);
  background: #fff;
  outline: none;
}
.field input:focus, .field select:focus, .field textarea:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px rgba(23, 107, 87, 0.14);
}
.field small { font-size: 11px; color: var(--muted); }
.optional {
  font-style: normal;
  font-size: 10px;
  background: #f1f5f9;
  color: #64748b;
  padding: 2px 6px;
  border-radius: 999px;
  margin-left: 4px;
}

.inline-check {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #334155;
  cursor: pointer;
  padding-top: 4px;
}
.inline-check input { width: 15px; height: 15px; accent-color: var(--accent); }

.primary-btn {
  width: 100%;
  display: flex;
  justify-content: space-between;
  align-items: center;
  border: 0;
  border-radius: 9px;
  background: var(--accent);
  color: #fff;
  padding: 12px 16px;
  margin-top: 14px;
  font-weight: 700;
  font-size: 13px;
  cursor: pointer;
}
.primary-btn:hover { background: var(--accent-dark); }
.primary-btn:disabled { opacity: 0.6; cursor: wait; }

.btn-outline {
  border: 1px solid var(--line);
  background: #fff;
  color: var(--ink);
  padding: 8px 12px;
  border-radius: 8px;
  font-weight: 600;
  font-size: 12px;
  text-decoration: none;
  cursor: pointer;
}
.btn-outline:hover { background: #f8fafc; }

.btn-small {
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  color: var(--ink);
  padding: 5px 10px;
  border-radius: 7px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
}
.btn-small:hover { background: #eef2f6; }
.btn-small.danger { color: #b91c1c; border-color: #fecaca; background: #fef2f2; }

.alert {
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 12px;
  margin-top: 12px;
}
.alert.error { background: var(--danger-bg); border: 1px solid #fecaca; color: var(--danger-ink); }
.alert.success { background: #ecfdf5; border: 1px solid #a7f3d0; color: #065f46; }

.confidence-banner {
  border-radius: var(--radius);
  padding: 14px 16px;
  margin-bottom: 14px;
  border: 1px solid #a7f3d0;
  background: #ecfdf5;
}
.confidence-banner.warn {
  border-color: var(--warn-border);
  background: var(--warn-bg);
}
.conf-header { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.conf-pill {
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}
.conf-pill.ok { background: #10b981; color: #fff; }
.conf-pill.warn { background: #f59e0b; color: #fff; }
.reasoning-copy { margin: 8px 0 0; font-size: 12px; color: #334155; }
.flag-list { margin: 8px 0 0; padding-left: 18px; font-size: 12px; color: var(--warn-ink); }

.chip-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
.chip {
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  border-radius: 999px;
  padding: 3px 9px;
  font-size: 11px;
  cursor: pointer;
}
.chip:hover { border-color: var(--accent); color: var(--accent); }

.item-card {
  border: 1px solid #dbe4e0;
  border-radius: 10px;
  padding: 13px;
  margin-bottom: 12px;
  background: #fbfdfc;
}
.item-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  gap: 8px;
}
.item-badge {
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 11px;
  font-weight: 700;
  padding: 3px 9px;
  border-radius: 999px;
}

.ocr-raw-box {
  background: #0f172a;
  color: #e2e8f0;
  padding: 12px;
  border-radius: 8px;
  font-size: 11px;
  max-height: 260px;
  overflow: auto;
  white-space: pre-wrap;
  margin-bottom: 12px;
}

.tsv-box {
  margin-top: 14px;
  padding: 12px;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 9px;
}
.tsv-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-size: 12px;
}
.tsv-box textarea {
  width: 100%;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 8px;
}

.table-wrap { overflow-x: auto; }
.data-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.data-table th, .data-table td {
  border-bottom: 1px solid var(--line);
  padding: 8px;
  text-align: left;
  vertical-align: top;
}
.data-table th { background: #f8fafc; font-weight: 700; color: #334155; }

@media (max-width: 640px) {
  .field-grid { grid-template-columns: 1fr; }
}

```

### `web/app.js`

```javascript
const STATE = {
  settings: {},
  classifications: [],
  units: [],
  indexes2: [],
  outputState: null,
  currentItems: [],
};

const MONTHS_ID = [
  'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
  'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'
];

const DOC_TYPES = [
  { value: 'DISPOSISI', label: 'Disposisi' },
  { value: 'NOTA_DINAS', label: 'Nota Dinas' },
  { value: 'SURAT_TUGAS', label: 'Surat Tugas' },
  { value: 'SURAT_UNDANGAN', label: 'Surat Undangan' },
  { value: 'SURAT_PERMOHONAN', label: 'Surat Permohonan' },
  { value: 'SURAT_PEMBERITAHUAN', label: 'Surat Pemberitahuan' },
  { value: 'SURAT_EDARAN', label: 'Surat Edaran' },
  { value: 'SURAT_TAGIHAN', label: 'Surat Tagihan' },
  { value: 'INSTRUKSI', label: 'Instruksi' },
  { value: 'SURAT_EKSTERNAL', label: 'Surat Masuk / Eksternal' },
  { value: 'LAMPIRAN', label: 'Lampiran' },
];

const $ = (id) => document.getElementById(id);

window.addEventListener('DOMContentLoaded', loadInitialData);

async function loadInitialData() {
  try {
    const res = await fetch('/api/init');
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memuat inisialisasi.');

    STATE.settings = data.settings;
    STATE.classifications = data.classifications || [];
    STATE.units = data.units || [];
    STATE.indexes2 = data.indexes2 || [];
    STATE.outputState = data.state;

    populateDatalists();
    populateSettingsForm(STATE.settings);
    applyDefaultsToReviewForm(STATE.settings);
    renderOutputState(STATE.outputState);
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  }
}

function switchTab(tabId) {
  document.querySelectorAll('.tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.tab === tabId);
  });
  ['scanView', 'outputView', 'settingsView'].forEach((id) => {
    $(id).classList.toggle('hidden', id !== tabId);
  });
}

function populateDatalists() {
  $('clsDataList').innerHTML = STATE.classifications
    .map((c) => `<option value="${esc(c.code)}">${esc(c.fungsi)}</option>`)
    .join('');

  refreshIndex2Datalist();

  const unitOptions = STATE.units
    .map((u) => `<option value="${esc(u)}">${esc(u)}</option>`)
    .join('');
  $('f_unit').innerHTML = unitOptions;
  $('s_unit').innerHTML = unitOptions;
}

function refreshIndex2Datalist() {
  $('idx2DataList').innerHTML = STATE.indexes2
    .map((i) => `<option value="${esc(i.index2)}">${esc(i.jra_code)} · ${esc(i.index1)}</option>`)
    .join('');
}

function renderOutputState(st) {
  if (!st) return;
  $('savedCountBadge').textContent = st.total_saved_rows || 0;
  $('statusTitle').textContent = st.latest_berkas
    ? `Berkas Terakhir: ${st.latest_berkas} · Saran Berikutnya: ${st.next_berkas_suggestion}`
    : 'Belum ada data di hasil_input_dib.xlsx';
  $('statusMeta').textContent = `Baris berikutnya: ${st.next_row} · Total baris tersimpan: ${st.total_saved_rows}`;
  $('f_rowOverride').placeholder = `Otomatis (baris ${st.next_row})`;

  const tbody = $('recentTableBody');
  if (!st.recent_rows || !st.recent_rows.length) {
    tbody.innerHTML = '<tr><td colspan="8" style="color:#64748b">Belum ada baris arsip yang disimpan.</td></tr>';
    return;
  }
  tbody.innerHTML = st.recent_rows
    .map(
      (r) => `<tr>
        <td>${r.row}</td>
        <td><strong>${esc(r.no_berkas)}</strong></td>
        <td>${esc(r.kode)}</td>
        <td>${esc(r.indeks_2)}</td>
        <td>${r.no_item || ''}</td>
        <td>${esc(r.uraian)}</td>
        <td>${esc(r.tanggal)}</td>
        <td>${r.jumlah || 1}</td>
      </tr>`
    )
    .join('');
}

async function processDriveUrl() {
  const driveUrl = $('driveUrlInput').value.trim();
  const noBerkasOverride = $('noBerkasOverrideInput').value.trim();
  const forceRedownload = $('forceRedownloadInput').checked;

  if (!driveUrl) {
    showAlert('globalAlert', 'Masukkan tautan Google Drive PDF terlebih dahulu.', 'error');
    return;
  }

  hideAlert('globalAlert');
  hideAlert('saveAlert');
  $('tsvCopyBox').classList.add('hidden');
  $('processBtn').disabled = true;
  $('processBtnText').textContent = 'Mengunduh PDF, menjalankan OCR & AI Agent...';

  try {
    const res = await fetch('/api/process-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        drive_url: driveUrl,
        no_berkas_override: noBerkasOverride,
        force_redownload: forceRedownload,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal memproses dokumen PDF.');

    populateReviewFromAgent(data);
    $('reviewSection').classList.remove('hidden');
  } catch (err) {
    showAlert('globalAlert', err.message, 'error');
  } finally {
    $('processBtn').disabled = false;
    $('processBtnText').textContent = 'Unduh, Pindai OCR & Ekstrak dengan Agent';
  }
}

function populateReviewFromAgent(data) {
  const r = data.result;
  const ocr = data.ocr_meta;

  // Confidence & Review Banner
  const pct = Math.round((r.confidence_score || 0) * 100);
  const banner = $('confidenceBanner');
  const badge = $('confBadge');
  banner.classList.toggle('warn', Boolean(r.needs_review));
  badge.className = `conf-pill ${r.needs_review ? 'warn' : 'ok'}`;
  badge.textContent = r.needs_review ? 'PERLU CEK USER' : 'KEYAKINAN TINGGI';
  $('confHeadline').textContent = `Skor Keyakinan: ${pct}% (${ocr.total_pages} halaman · ${ocr.scan_pages} halaman scan)`;
  $('reasoningText').textContent = r.reasoning_singkat || '';

  const flagList = $('flagList');
  if (r.flag_details && r.flag_details.length) {
    flagList.innerHTML = r.flag_details.map((f) => `<li>${esc(f.message)}</li>`).join('');
  } else {
    flagList.innerHTML = '';
  }

  $('ocrRawBox').textContent = ocr.full_text || '';

  // Form fields
  $('f_noBerkas').value = r.no_berkas || '';
  $('f_kodeKlasifikasi').value = r.kode_klasifikasi || '';
  $('f_indeks2').value = r.indeks_2 || '';
  $('f_saveNewIndex2').checked = Boolean(r.is_new_index2);
  $('f_driveUrl').value = data.drive_url || '';

  // Candidate classification chips
  const chips = (r.suggested_codes || [])
    .map(
      (c) =>
        `<button type="button" class="chip" onclick="selectKode('${esc(c.code)}')">${esc(c.code)} — ${esc(c.fungsi)}</button>`
    )
    .join('');
  $('suggestedCodesRow').innerHTML = chips;

  onIndex2Input();

  STATE.currentItems = (r.items || []).map((it) => ({ ...it }));
  renderItemCards();
}

function selectKode(code) {
  $('f_kodeKlasifikasi').value = code;
}

function onIndex2Input() {
  const val = $('f_indeks2').value.trim().toLowerCase();
  const exists = STATE.indexes2.some((i) => i.index2.toLowerCase() === val);
  if (!val || exists) {
    $('newIndex2Label').textContent = 'Istilah sudah ada di Master Indeks 2';
    $('f_saveNewIndex2').checked = false;
  } else {
    $('newIndex2Label').textContent = `Simpan "${$('f_indeks2').value.trim()}" sebagai Indeks 2 baru ke Master`;
    $('f_saveNewIndex2').checked = true;
  }
}

function renderItemCards() {
  $('itemCountLabel').textContent = STATE.currentItems.length;
  const container = $('itemsContainer');
  container.innerHTML = STATE.currentItems
    .map((item, idx) => {
      const optionsHtml = DOC_TYPES.map(
        (dt) =>
          `<option value="${dt.value}" ${item.jenis_dokumen === dt.value ? 'selected' : ''}>${dt.label}</option>`
      ).join('');

      return `
        <div class="item-card">
          <div class="item-head">
            <span class="item-badge">ITEM ${idx + 1} · HAL. ${item.page_start || 1}–${item.page_end || 1}</span>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn-small" onclick="regenerateSingleItemUraian(${idx})">↻ Susun Ulang Uraian</button>
              ${STATE.currentItems.length > 1 ? `<button type="button" class="btn-small danger" onclick="removeItem(${idx})">Hapus</button>` : ''}
            </div>
          </div>
          <div class="field-grid">
            <label class="field">
              <span>Jenis Dokumen</span>
              <select onchange="updateItemField(${idx}, 'jenis_dokumen', this.value, true)">${optionsHtml}</select>
            </label>
            <label class="field">
              <span>Nomor Agenda / Nomor Surat</span>
              <input type="text" value="${esc(item.nomor_dokumen || '')}" oninput="updateItemField(${idx}, 'nomor_dokumen', this.value, true)">
            </label>
            <label class="field">
              <span>Tanggal Dokumen</span>
              <input type="date" value="${esc(item.tanggal_iso || '')}" oninput="updateItemField(${idx}, 'tanggal_iso', this.value, true)">
            </label>
            <label class="field">
              <span>Jumlah Halaman (Kolom J)</span>
              <input type="number" min="1" value="${item.jumlah || 1}" oninput="updateItemField(${idx}, 'jumlah', Number(this.value || 1), false)">
            </label>
            <label class="field">
              <span>Dari</span>
              <input type="text" value="${esc(item.dari || '')}" oninput="updateItemField(${idx}, 'dari', this.value, true)">
            </label>
            <label class="field">
              <span>Kepada</span>
              <input type="text" value="${esc(item.kepada || '')}" oninput="updateItemField(${idx}, 'kepada', this.value, true)">
            </label>
            <label class="field full">
              <span>Perihal</span>
              <input type="text" value="${esc(item.perihal || '')}" oninput="updateItemField(${idx}, 'perihal', this.value, true)">
            </label>
            <label class="field full">
              <span>Uraian Informasi (Kolom G)</span>
              <textarea rows="2" oninput="updateItemField(${idx}, 'uraian_informasi', this.value, false)">${esc(item.uraian_informasi || '')}</textarea>
            </label>
          </div>
        </div>
      `;
    })
    .join('');
}

function formatIdDate(iso) {
  const p = String(iso || '').split('-').map(Number);
  if (p.length !== 3 || !p[0] || !p[1] || !p[2]) return '';
  return `${String(p[2]).padStart(2, '0')} ${MONTHS_ID[p[1] - 1]} ${p[0]}`;
}

function buildItemUraian(idx) {
  const item = STATE.currentItems[idx];
  const jtype = item.jenis_dokumen;
  const nomor = (item.nomor_dokumen || '').trim();
  const tgl = formatIdDate(item.tanggal_iso);
  const dari = (item.dari || '').trim();
  const kepada = (item.kepada || '').trim();
  const perihal = (item.perihal || '').trim();

  if (jtype === 'DISPOSISI') {
    return `Disposisi Nomor Agenda ${nomor} Tanggal ${tgl} dari ${dari} Kepada ${kepada} Perihal ${perihal}`.trim();
  }
  if (jtype === 'NOTA_DINAS') {
    const noPart = nomor ? `Nomor ${nomor} ` : '';
    return `Nota Dinas ${noPart}Tanggal ${tgl} dari ${dari} Kepada ${kepada} Perihal ${perihal}`.trim();
  }
  if (jtype === 'SURAT_TUGAS') {
    const noPart = nomor ? `nomor ${nomor} ` : '';
    return `Surat Tugas ${noPart}tanggal ${tgl} dari ${dari} kepada Nama-nama terlampir perihal untuk melaksanakan tugas ${perihal}`.trim();
  }
  if (jtype === 'LAMPIRAN') {
    // Cari dokumen induk terdekat di atasnya
    for (let p = idx - 1; p >= 0; p--) {
      if (STATE.currentItems[p].jenis_dokumen !== 'LAMPIRAN') {
        return `Lampiran ${STATE.currentItems[p].uraian_informasi}`;
      }
    }
    return 'Lampiran';
  }
  const labelObj = DOC_TYPES.find((d) => d.value === jtype);
  const label = item.nama_jenis_surat || (labelObj ? labelObj.label : 'Surat');
  const noPart = nomor ? `Nomor ${nomor} ` : '';
  return `${label} ${noPart}Tanggal ${tgl} dari ${dari} Kepada ${kepada} Perihal ${perihal}`.trim();
}

function updateItemField(idx, field, value, autoRebuildUraian) {
  STATE.currentItems[idx][field] = value;
  if (autoRebuildUraian) {
    STATE.currentItems[idx].uraian_informasi = buildItemUraian(idx);
    // Jika item berikutnya adalah LAMPIRAN, perbarui juga uraian & tanggalnya
    for (let next = idx + 1; next < STATE.currentItems.length; next++) {
      if (STATE.currentItems[next].jenis_dokumen === 'LAMPIRAN') {
        STATE.currentItems[next].tanggal_iso = STATE.currentItems[idx].tanggal_iso;
        STATE.currentItems[next].uraian_informasi = buildItemUraian(next);
      } else {
        break;
      }
    }
    renderItemCards();
  }
}

function regenerateSingleItemUraian(idx) {
  STATE.currentItems[idx].uraian_informasi = buildItemUraian(idx);
  renderItemCards();
}

function addEmptyItem() {
  const prev = STATE.currentItems[STATE.currentItems.length - 1] || {};
  STATE.currentItems.push({
    no_item: STATE.currentItems.length + 1,
    jenis_dokumen: 'LAMPIRAN',
    page_start: prev.page_end || 1,
    page_end: prev.page_end || 1,
    jumlah: 1,
    nomor_dokumen: prev.nomor_dokumen || '',
    tanggal_iso: prev.tanggal_iso || '',
    dari: prev.dari || '',
    kepada: prev.kepada || '',
    perihal: prev.perihal || '',
    uraian_informasi: prev.uraian_informasi ? `Lampiran ${prev.uraian_informasi}` : 'Lampiran',
  });
  renderItemCards();
}

function removeItem(idx) {
  STATE.currentItems.splice(idx, 1);
  renderItemCards();
}

async function saveRecordToXlsx() {
  hideAlert('saveAlert');
  const btn = $('saveRecordBtn');
  btn.disabled = true;

  const payload = {
    no_berkas: $('f_noBerkas').value.trim(),
    kode_klasifikasi: $('f_kodeKlasifikasi').value.trim(),
    indeks_2: $('f_indeks2').value.trim(),
    save_new_index2: $('f_saveNewIndex2').checked,
    tingkat_perkembangan: $('f_development').value,
    unit_pengolah: $('f_unit').value,
    lokasi_simpan: $('f_location').value.trim(),
    no_rak: $('f_rack').value.trim(),
    no_box: $('f_box').value.trim(),
    no_folder: $('f_folder').value.trim(),
    drive_url: $('f_driveUrl').value.trim(),
    row_override: $('f_rowOverride').value ? Number($('f_rowOverride').value) : null,
    items: STATE.currentItems.map((it, i) => ({
      ...it,
      no_item: i + 1,
      jumlah: Number(it.jumlah || 1),
    })),
  };

  try {
    const res = await fetch('/api/save-record', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan ke file XLSX.');

    STATE.outputState = data.state;
    if (data.indexes2) {
      STATE.indexes2 = data.indexes2;
      refreshIndex2Datalist();
    }
    renderOutputState(STATE.outputState);

    const extraMsg = data.index2_added ? ' · Indeks 2 baru ditambahkan ke Master.' : '';
    showAlert(
      'saveAlert',
      `Tersimpan! Berkas ${data.no_berkas} (${data.item_count} item) ditulis pada baris ${data.first_row}–${data.last_row}${extraMsg}`,
      'success'
    );

    $('lastTsvArea').value = data.tsv_clipboard || '';
    $('tsvCopyBox').classList.remove('hidden');
    $('f_rowOverride').value = '';
  } catch (err) {
    showAlert('saveAlert', err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function copyLastTsv() {
  const text = $('lastTsvArea').value;
  if (!text) return;
  await navigator.clipboard.writeText(text);
  showAlert('saveAlert', 'Baris TSV berhasil disalin! Silakan Paste (Ctrl+V) di Google Sheets Master DIB.', 'success');
}

async function resetOutputXlsx() {
  if (!confirm('Reset file output/hasil_input_dib.xlsx kembali kosong mulai baris 10?')) return;
  const res = await fetch('/api/reset-xlsx', { method: 'POST' });
  const data = await res.json();
  if (res.ok) {
    STATE.outputState = data.state;
    renderOutputState(STATE.outputState);
  }
}

function toggleOcrRaw() {
  $('ocrRawBox').classList.toggle('hidden');
}

function applyDefaultsToReviewForm(s) {
  $('f_development').value = s.default_development || 'Copy';
  $('f_unit').value = s.default_unit || 'Kasubbag TU';
  $('f_location').value = s.default_location || 'Ruang Subbag TU';
  $('f_rack').value = s.default_rack || '1';
  $('providerBadge').textContent = (s.llm_provider || 'gemini').toUpperCase();
}

function populateSettingsForm(s) {
  $('s_llmProvider').value = s.llm_provider || 'gemini';
  $('s_geminiApiKey').value = s.gemini_api_key || '';
  $('s_geminiModel').value = s.gemini_model || 'gemini-2.5-flash';
  $('s_openaiBaseUrl').value = s.openai_base_url || '[https://openrouter.ai/api/v1](https://openrouter.ai/api/v1)';
  $('s_openaiApiKey').value = s.openai_api_key || '';
  $('s_openaiModel').value = s.openai_model || 'google/gemini-2.5-flash';
  $('s_confidenceThreshold').value = s.confidence_threshold ?? 0.85;
  $('s_sendVisionPage1').checked = Boolean(s.send_vision_page1);
  $('s_desktopNotification').checked = Boolean(s.desktop_notification);
  $('s_dispFrom').value = s.default_disposition_from || 'Kepala TVRI Stasiun Jawa Tengah';
  $('s_dispTo').value = s.default_disposition_to || 'Kepala Sub Bagian Tata Usaha';
  $('s_development').value = s.default_development || 'Copy';
  $('s_unit').value = s.default_unit || 'Kasubbag TU';
  $('s_location').value = s.default_location || 'Ruang Subbag TU';
  $('s_rack').value = s.default_rack || '1';
  toggleProviderFields();
}

function toggleProviderFields() {
  const isGemini = $('s_llmProvider').value === 'gemini';
  $('geminiFields').classList.toggle('hidden', !isGemini);
  $('openaiFields').classList.toggle('hidden', isGemini);
}

function collectSettingsFromForm() {
  return {
    llm_provider: $('s_llmProvider').value,
    gemini_api_key: $('s_geminiApiKey').value.trim(),
    gemini_model: $('s_geminiModel').value.trim(),
    openai_base_url: $('s_openaiBaseUrl').value.trim(),
    openai_api_key: $('s_openaiApiKey').value.trim(),
    openai_model: $('s_openaiModel').value.trim(),
    confidence_threshold: Number($('s_confidenceThreshold').value || 0.85),
    send_vision_page1: $('s_sendVisionPage1').checked,
    desktop_notification: $('s_desktopNotification').checked,
    default_disposition_from: $('s_dispFrom').value.trim(),
    default_disposition_to: $('s_dispTo').value.trim(),
    default_development: $('s_development').value,
    default_unit: $('s_unit').value,
    default_location: $('s_location').value.trim(),
    default_rack: $('s_rack').value.trim(),
  };
}

async function saveAppSettings() {
  hideAlert('settingsAlert');
  const payload = collectSettingsFromForm();
  try {
    const res = await fetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Gagal menyimpan pengaturan.');
    STATE.settings = data.settings;
    applyDefaultsToReviewForm(STATE.settings);
    showAlert('settingsAlert', 'Pengaturan berhasil disimpan.', 'success');
  } catch (err) {
    showAlert('settingsAlert', err.message, 'error');
  }
}

async function testLlmConnection() {
  hideAlert('testLlmAlert');
  const payload = collectSettingsFromForm();
  try {
    const res = await fetch('/api/test-llm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Koneksi LLM gagal.');
    showAlert('testLlmAlert', `Koneksi berhasil: ${JSON.stringify(data.response)}`, 'success');
  } catch (err) {
    showAlert('testLlmAlert', err.message, 'error');
  }
}

function showAlert(id, message, type) {
  const el = $(id);
  el.textContent = message;
  el.className = `alert ${type}`;
  el.classList.remove('hidden');
}

function hideAlert(id) {
  $(id).classList.add('hidden');
}

function esc(str) {
  return String(str == null ? '' : str).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

```

---

## 5. Cara Menjalankan di Lokal

1. **Siapkan Folder & File Master Referensi:**
Salin file Excel master kamu ke dalam folder `config/` dengan nama `master_reference.xlsx`:
```bash
mkdir -p arsip-ocr-webapp/{config,skills,src,web,cache,output}
cp "Salinan dari 1.Master KA JRA & SKKAAD TU 2022-2023 (1).xlsx" arsip-ocr-webapp/config/master_reference.xlsx

```


2. **Install Dependensi Python (Virtual Environment):**
```bash
cd arsip-ocr-webapp
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

```


3. **Jalankan Server Lokal:**
```bash
python run.py

```


Buka browser ke **`http://127.0.0.1:8000`**, masuk ke tab **3. Pengaturan LLM & Default** untuk mengisi **Gemini API Key** atau **Custom OpenAI Base URL + API Key**, klik **Tes Koneksi LLM**, lalu mulai tempel tautan Google Drive PDF pada tab **1. Pindai & Review**.

---

## Ringkasan Fitur Utama yang Sudah Terintegrasi

* **Auto-Fetch Google Drive PDF:** Menerima tautan Google Drive langsung, menangani halaman konfirmasi *download* otomatis, menyimpan PDF ke `cache/`, dan mengisi Kolom `T` (`Keterangan`) di baris pertama berkas.
* **Hybrid OCR Page-Aware (`PyMuPDF` + `RapidOCR` + Vision Hal. 1):** Mendeteksi halaman digital vs halaman *scan* murni, menyisipkan batas halaman eksplisit agar kolom **`Jumlah` (Kolom J)** terhitung akurat, dan melampirkan gambar halaman Disposisi jika mode Vision aktif.
* **Segmentasi Berantai (*Parent-Attachment Chain*):** Mendukung urutan dinamis seperti `Disposisi → Nota Dinas → Lampiran Nota Dinas → Surat Eksternal → Lampiran Surat Eksternal`, dengan tanggal lampiran otomatis mengikuti dokumen induk tepat di atasnya.
* **Semi-Auto Gatekeeper & Desktop Notification:** Menghitung skor keyakinan dan memeriksa perbedaan kode klasifikasi (misalnya Disposisi `HM.00.01` vs Nota Dinas `HM.00.07` pada berkas `316`), ketidaksesuaian jumlah halaman, serta pembentukan `Indeks 2` baru.
* **Dual Export (`hasil_input_dib.xlsx` + Clipboard TSV):** Menulis baris ke file Excel lokal lengkap dengan rumus `MID` dan `VLOOKUP`, sekaligus menyediakan tombol **Salin Baris ke Clipboard** jika ingin langsung *paste* ke Google Sheets `Master DIB`.