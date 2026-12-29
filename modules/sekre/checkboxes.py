"""Deteksi checkbox vektor pada lembar disposisi digital (PyMuPDF, tanpa OCR).

Halaman disposisi digital TVRI berisi kotak persegi kecil (8-16pt) di samping
label Sifat (Biasa/Segera/Penting/Rahasia) dan baris Penerima (Kasubag TU,
PPK 1, PPK 2). Kotak tercentang ditandai stroke gelap di dalam kotak; kotak
kosong hanya punya bingkai. Deteksi: ambil kandidat persegi dari
`page.get_drawings()`, render crop interior (inset 1.5pt) dalam grayscale 4x,
hitung rasio piksel gelap — di atas ambang berarti centang.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import pymupdf

# Label yang dikenali pada lembar disposisi (standar TVRI).
SIFAT_LABELS = ("Biasa", "Segera", "Penting", "Rahasia")
PEMENERIMA_LABELS = ("Kasubag TU", "PPK 1", "PPK 2")

# Batas ukuran kotak persegi (pt) dan rasio piksel gelap minimum untuk "centang".
MIN_BOX = 8.0
MAX_BOX = 16.0
BOX_INSET = 1.5
RENDER_ZOOM = 4.0

_SIFAT_LOOKUP = {label.lower(): label for label in SIFAT_LABELS}
_PENERIMA_LOOKUP = {label.lower(): label for label in PEMENERIMA_LABELS}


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
          "penerima": List[str],        # label Penerima tercentang, urut dari atas ke bawah
          "penerima_ambiguous": bool,   # benar bila satu baris Penerima punya >1 kotak tercentang
          "is_scan": bool,              # benar bila tidak ada kotak vektor (halaman scan)
        }
    """
    doc = pymupdf.open(str(pdf_path))
    try:
        if page_index >= doc.page_count:
            page_index = 0
        page = doc[page_index]

        boxes = _candidate_boxes(page)
        lines = _line_labels(page)

        checked: List[Dict[str, Any]] = []
        for box in boxes:
            ratio = _fill_ratio(page, box, dark_threshold=dark_threshold)
            if ratio >= fill_ratio_threshold:
                checked.append({"box": box, "ratio": ratio})

        sifat_matches: List[str] = []
        penerima_hits: Dict[str, List[float]] = {}
        penerima_y: Dict[str, float] = {}
        boxes_per_label: Dict[str, int] = {}

        for hit in checked:
            label = _nearest_label(hit["box"], lines)
            if label is None:
                continue
            text_norm = " ".join(label["text"].lower().split())
            if text_norm in _SIFAT_LOOKUP:
                canonical = _SIFAT_LOOKUP[text_norm]
                if canonical not in sifat_matches:
                    sifat_matches.append(canonical)
            elif text_norm in _PENERIMA_LOOKUP:
                canonical = _PENERIMA_LOOKUP[text_norm]
                penerima_hits[canonical] = penerima_hits.get(canonical, [])
                penerima_hits[canonical].append(1)
                boxes_per_label[canonical] = boxes_per_label.get(canonical, 0) + 1
                penerima_y[canonical] = label["y0"]

        penerima = sorted(penerima_hits, key=lambda name: penerima_y.get(name, 0.0))
        penerima_ambiguous = any(count > 1 for count in boxes_per_label.values())

        return {
            "sifat": sifat_matches[0] if len(sifat_matches) == 1 else "",
            "sifat_matches": sifat_matches,
            "sifat_ambiguous": len(sifat_matches) != 1,
            "penerima": penerima,
            "penerima_ambiguous": penerima_ambiguous,
            "is_scan": len(boxes) == 0,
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


def _line_labels(page: pymupdf.Page) -> List[Dict[str, Any]]:
    """Baris teks dengan bbox (untuk pencocokan label terdekat)."""
    labels: List[Dict[str, Any]] = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = " ".join(span.get("text", "") for span in line.get("spans", [])).strip()
            if not text:
                continue
            x0, y0, x1, y1 = line["bbox"]
            labels.append({"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    return labels


def _nearest_label(
    box: pymupdf.Rect, lines: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """Label baris terdekat dengan kotak (horizontal bersebelahan + pusat vertikal)."""
    best: Optional[Dict[str, Any]] = None
    best_key: Optional[tuple] = None
    box_cy = (box.y0 + box.y1) / 2.0
    for line in lines:
        line_cy = (line["y0"] + line["y1"]) / 2.0
        if abs(line_cy - box_cy) > 20:
            continue
        if line["x0"] >= box.x1 - 2:
            hdist = line["x0"] - box.x1  # label di kanan kotak
        elif line["x1"] <= box.x0 + 2:
            hdist = box.x0 - line["x1"]  # label di kiri kotak
        else:
            continue  # bertumpuk dengan kotak — bukan label pasangan
        if hdist > 40:
            continue
        key = (abs(line_cy - box_cy), hdist)
        if best_key is None or key < best_key:
            best_key = key
            best = line
    return best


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
