"""Deteksi centang Sifat/Penerima pada lembar disposisi TVRI (PyMuPDF, tanpa OCR).

Lembar disposisi digital memuat kotak persegi kecil (8-16pt) di baris Sifat
(Biasa/Segera/Penting/Rahasia) dan sel kolom centang pada tabel Penerima.
Centang dapat digambar sebagai (a) kotak terisi gelap (sketsa/PDF buatan)
atau (b) tanda centang "✓" berupa segmen garis miring di dalam sel (form
TVRI asli). Deteksi:

* kandidat kotak persegi diambil dari `page.get_drawings()` (item "re");
* segmen garis miring (item "l" diagonal) dianggap tanda centang;
* sel/kotak disebut tercentang bila ada segmen miring di dalamnya ATAU rasio
  piksel gelap interior melebihi ambang (untuk kotak terisi);
* label di kanan sel/kotak menentukan apakah itu Sifat atau Penerima;
* tabel Penerima dibatasi vertikal antara baris Sifat dan seksi
  "Disposisi/Catatan" agar centang di seksi lain tidak ikut terhitung.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pymupdf

# Label Sifat yang dikenali pada lembar disposisi (standar TVRI).
SIFAT_LABELS = ("Biasa", "Segera", "Penting", "Rahasia")

# Daftar template penerima lembar disposisi TVRI (dinormalisasi, urut sesuai form).
PENERIMA_OPTIONS: Tuple[str, ...] = (
    "Kasubag TU",
    "Katim PP KMB",
    "Katim PP Umum",
    "Katim PP Program",
    "Katim PP Keuangan",
    "Katim PP Berita",
    "Katim PP Teknik",
    "PPK 1",
    "Katim PP PU",
    "PPK 2",
    "Katim PP Promo",
)

# Batas ukuran kotak persegi (pt) dan rasio piksel gelap minimum untuk "centang".
MIN_BOX = 8.0
MAX_BOX = 16.0
BOX_INSET = 1.5
RENDER_ZOOM = 4.0

_SIFAT_LOOKUP = {label.lower(): label for label in SIFAT_LABELS}

# Kepala seksi penerima pada form: "Ketua Tim PP <bagian>" -> "Katim PP <bagian>".
_KETUA_TIM_PP = re.compile(r"^Ketua\s+Tim\s+PP\s+(.+)$", flags=re.IGNORECASE)
_PENERIMA_SPLIT = re.compile(r",\s*dan\s+|,\s*|\s+dan\s+", flags=re.IGNORECASE)


def _normalize_penerima(label: str) -> str:
    text = " ".join(str(label or "").split())
    m = _KETUA_TIM_PP.match(text)
    if m:
        return f"Katim PP {m.group(1).strip()}"
    return text


def format_penerima_list(names: List[str]) -> str:
    """Format seluruh nama penerima tercentang tanpa menyingkat."""
    cleaned: List[str] = []
    seen = set()
    for raw in names or []:
        norm = _normalize_penerima(raw)
        if not norm:
            continue
        key = norm.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(norm)
    if not cleaned:
        return ""
    if len(cleaned) == 1:
        return cleaned[0]
    if len(cleaned) == 2:
        return f"{cleaned[0]} dan {cleaned[1]}"
    return ", ".join(cleaned[:-1]) + f", dan {cleaned[-1]}"


def parse_penerima_list(text: Any) -> List[str]:
    """Pecah string penerima (format koma maupun 'dan') menjadi daftar nama."""
    if isinstance(text, (list, tuple)):
        parts = [str(x) for x in text]
    else:
        raw = str(text or "").strip()
        if not raw:
            return []
        parts = _PENERIMA_SPLIT.split(raw)
    out: List[str] = []
    seen = set()
    for part in parts:
        norm = _normalize_penerima(part)
        if not norm:
            continue
        key = norm.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(norm)
    return out


def detect_disposition_checkboxes(
    pdf_path: Path,
    page_index: int = 0,
    dark_threshold: int = 180,
    fill_ratio_threshold: float = 0.10,
) -> Dict[str, Any]:
    """Deteksi centang Sifat dan Penerima pada halaman disposisi.

    Return:
        {
          "sifat": str,                 # label Sifat bila tepat satu tercentang, "" bila ambigu/kosong
          "sifat_matches": List[str],   # semua label Sifat yang tercentang
          "sifat_ambiguous": bool,      # benar bila jumlah centang Sifat != 1
          "penerima": List[str],        # label Penerima tercentang (dinormalisasi), urut atas->bawah
          "penerima_ambiguous": bool,   # benar bila satu label Penerima tercentang >1 kali
          "is_scan": bool,             # benar bila tidak ada kotak vektor (halaman scan)
        }
    """
    doc = pymupdf.open(str(pdf_path))
    try:
        if page_index >= doc.page_count:
            page_index = 0
        page = doc[page_index]

        boxes = _candidate_boxes(page)
        check_segs = _diagonal_segments(page)
        words = page.get_text("words")

        if not boxes:
            # Tanpa kotak vektor Sifat/Penerima: halaman dianggap hasil scan.
            return {
                "sifat": "",
                "sifat_matches": [],
                "sifat_ambiguous": True,
                "penerima": [],
                "penerima_ambiguous": False,
                "is_scan": True,
            }

        # Rentang vertikal tabel Penerima: dari bawah baris Sifat sampai seksi
        # "Disposisi/Catatan" (atau bawah halaman bila tidak ditemukan).
        sifat_y1 = max(b.y1 for b in boxes)
        section_y0s = [
            w[1]
            for w in words
            if w[4].strip() in ("Disposisi", "Catatan") and w[1] > sifat_y1
        ]
        penerima_bottom = min(section_y0s) if section_y0s else page.rect.height

        checked_cells: List[Tuple[float, str]] = []  # (y_pusat, label_kiri_kanan)

        # (a) Kotak persegi tercentang (interior gelap atau berisi centang miring).
        for box in boxes:
            if not _is_box_checked(page, box, check_segs, dark_threshold, fill_ratio_threshold):
                continue
            label = _right_label(words, box.x1, (box.y0 + box.y1) / 2.0)
            if label:
                checked_cells.append(((box.y0 + box.y1) / 2.0, label))

        # (b) Centang miring di sel tabel Penerima (bukan di dalam kotak Sifat).
        for seg in check_segs:
            cx, cy = (seg[0] + seg[2]) / 2.0, (seg[1] + seg[3]) / 2.0
            if not (sifat_y1 - 2.0 <= cy <= penerima_bottom):
                continue
            if any(_segment_inside_box(seg, box) for box in boxes):
                continue
            label = _penerima_row_label(words, cx, cy)
            if label:
                checked_cells.append((cy, label))

        sifat_matches: List[str] = []
        penerima_hits: List[Tuple[float, str]] = []
        for y, raw_label in checked_cells:
            canon = _SIFAT_LOOKUP.get(" ".join(raw_label.lower().split()))
            if canon is not None:
                if canon not in sifat_matches:
                    sifat_matches.append(canon)
            else:
                penerima_hits.append((y, _normalize_penerima(raw_label)))

        # Urut penerima dari atas ke bawah, buang duplikat label.
        penerima: List[str] = []
        count: Dict[str, int] = {}
        for _y, label in sorted(penerima_hits, key=lambda t: t[0]):
            count[label] = count.get(label, 0) + 1
            if label not in penerima:
                penerima.append(label)
        penerima_ambiguous = any(n > 1 for n in count.values())

        return {
            "sifat": sifat_matches[0] if len(sifat_matches) == 1 else "",
            "sifat_matches": sifat_matches,
            "sifat_ambiguous": len(sifat_matches) != 1,
            "penerima": penerima,
            "penerima_ambiguous": penerima_ambiguous,
            "is_scan": False,
        }
    finally:
        doc.close()


# ----------------------------------------------------------------------
# Internal
# ----------------------------------------------------------------------
def _candidate_boxes(page: pymupdf.Page) -> List[pymupdf.Rect]:
    """Kotak persegi 8-16pt dari vektor halaman (bingkai maupun isi)."""
    boxes: List[pymupdf.Rect] = []
    for drawing in page.get_drawings():
        for item in drawing.get("items", []):
            if item[0] != "re":
                continue
            rect = pymupdf.Rect(item[1])
            width, height = rect.width, rect.height
            if width <= 0 or height <= 0:
                continue
            if MIN_BOX <= width <= MAX_BOX and MIN_BOX <= height <= MAX_BOX:
                if 0.6 <= width / height <= 1.6:
                    boxes.append(rect)
    return boxes


def _diagonal_segments(page: pymupdf.Page) -> List[Tuple[float, float, float, float]]:
    """Segmen garis miring (bukan grid sumbu) yang dapat menandai centang."""
    segs: List[Tuple[float, float, float, float]] = []
    for drawing in page.get_drawings():
        for item in drawing.get("items", []):
            if item[0] != "l":
                continue
            a, b = item[1], item[2]
            if abs(b.x - a.x) > 2.0 and abs(b.y - a.y) > 2.0:
                segs.append(
                    (min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y))
                )
    return segs


def _segment_inside_box(
    seg: Tuple[float, float, float, float], box: pymupdf.Rect
) -> bool:
    x0, y0, x1, y1 = seg
    margin = 0.5
    return (
        box.x0 + margin <= x0
        and x1 <= box.x1 - margin
        and box.y0 + margin <= y0
        and y1 <= box.y1 - margin
    )


def _is_box_checked(
    page: pymupdf.Page,
    box: pymupdf.Rect,
    check_segs: List[Tuple[float, float, float, float]],
    dark_threshold: int,
    fill_ratio_threshold: float,
) -> bool:
    """Sel/kotak tercentang bila ada centang miring di dalam atau interior gelap."""
    for seg in check_segs:
        if _segment_inside_box(seg, box):
            return True
    return _fill_ratio(page, box, dark_threshold) >= fill_ratio_threshold


def _right_label(
    words: List[List[Any]], x_ref: float, y_center: float
) -> str:
    """Teks di kanan kotak/sel pada baris yang sama (pencocokan pusat baris)."""
    cand = [
        w
        for w in words
        if abs(_word_center_y(w) - y_center) <= 7.0
        and x_ref - 2.0 <= w[0] <= x_ref + 80.0
    ]
    cand.sort(key=lambda w: w[0])
    return " ".join(str(w[4]).strip() for w in cand if str(w[4]).strip())


def _penerima_row_label(words: List[List[Any]], cx: float, cy: float) -> str:
    """Nama penerima pada baris centang (sel kolom kiri/kanan form)."""
    if cx < 200.0:
        x_lo, x_hi = 80.0, 305.0  # sel nama kiri
    else:
        x_lo, x_hi = 350.0, 470.0  # sel nama kanan
    cand = [
        w
        for w in words
        if abs(_word_center_y(w) - cy) <= 7.0 and x_lo <= w[0] <= x_hi
    ]
    cand.sort(key=lambda w: w[0])
    return " ".join(str(w[4]).strip() for w in cand if str(w[4]).strip())


def _word_center_y(word: List[Any]) -> float:
    return (word[1] + word[3]) / 2.0


def _fill_ratio(
    page: pymupdf.Page,
    box: pymupdf.Rect,
    dark_threshold: int = 180,
) -> float:
    """Rasio piksel gelap di interior kotak (crop inset 1.5pt, grayscale 4x)."""
    clip = pymupdf.Rect(
        box.x0 + BOX_INSET,
        box.y0 + BOX_INSET,
        box.x1 - BOX_INSET,
        box.y1 - BOX_INSET,
    )
    if clip.is_empty or clip.width <= 0 or clip.height <= 0:
        return 0.0
    pix = page.get_pixmap(
        matrix=pymupdf.Matrix(RENDER_ZOOM, RENDER_ZOOM),
        clip=clip,
        colorspace=pymupdf.csGRAY,
        alpha=False,
    )
    data = pix.samples
    stride = pix.stride
    channels = pix.n
    dark = 0
    total = 0
    for y in range(pix.height):
        row = data[y * stride : (y + 1) * stride]
        for x in range(pix.width):
            total += 1
            if row[x * channels] < dark_threshold:
                dark += 1
    return (dark / total) if total else 0.0
