"""Pemetaan tahap pipeline ke label Bahasa Indonesia dan urutan langkah.

Modul ini sumber tunggal untuk semua layar yang menampilkan progres job
(Tugas TU, Tugas Sekre, Beranda). Nilai tahap di database tetap identik
dengan konstanta ``STAGE_*`` di :mod:`core.engine.jobs`; yang dipetakan hanya
label UI dan indeks langkah pada strip pipeline.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from .jobs import (
    STAGE_ANALYZING,
    STAGE_COMPLETED,
    STAGE_DOWNLOADING,
    STAGE_EXTRACTING,
    STAGE_QUEUED,
    STAGE_REVIEW,
    STAGE_SAVING,
    STAGE_VALIDATING,
)

# Langkah pipeline yang tampil pada strip detail tugas (Unduh → OCR → AI →
# Validasi). Urutan tuple menentukan indeks yang dikembalikan stage_index().
STAGE_STEPS: Tuple[Tuple[str, str], ...] = (
    (STAGE_DOWNLOADING, "Unduh"),
    (STAGE_EXTRACTING, "OCR"),
    (STAGE_ANALYZING, "AI"),
    (STAGE_VALIDATING, "Validasi"),
)

# Indeks "semua langkah selesai" (dipakai status review/completed).
STAGE_ALL_DONE = len(STAGE_STEPS)

# Tahap tak dikenal / belum mulai.
STAGE_NONE = -1

# Label UI untuk setiap identifier tahap. Kunci baris pertama adalah
# konstanta resmi; sisanya alias data lama yang masih tersimpan di DB.
STAGE_LABELS: Dict[str, str] = {
    STAGE_QUEUED: "Antre",
    STAGE_DOWNLOADING: "Unduh",
    STAGE_EXTRACTING: "OCR",
    STAGE_ANALYZING: "AI",
    STAGE_VALIDATING: "Validasi",
    STAGE_SAVING: "Validasi",
    STAGE_REVIEW: "Perlu review",
    STAGE_COMPLETED: "Selesai",
    # Alias lama (data v0.1/v0.2 dan event historis).
    "download": "Unduh",
    "fetch": "Unduh",
    "local": "Unduh",
    "ocr": "OCR",
    "rapidocr": "OCR",
    "scan": "OCR",
    "extraction": "AI",
    "extract": "AI",
    "ai": "AI",
    "llm": "AI",
    "classify": "AI",
    "validation": "Validasi",
    "validate": "Validasi",
    "saved": "Selesai",
    "done": "Selesai",
}

# Indeks langkah per identifier tahap. Nilai >= STAGE_ALL_DONE berarti semua
# langkah selesai; STAGE_NONE berarti tahap belum dikenal/belum mulai.
_STAGE_INDEX: Dict[str, int] = {
    STAGE_DOWNLOADING: 0,
    "download": 0,
    "fetch": 0,
    "local": 0,
    STAGE_EXTRACTING: 1,
    "ocr": 1,
    "rapidocr": 1,
    "scan": 1,
    STAGE_ANALYZING: 2,
    "extraction": 2,
    "extract": 2,
    "ai": 2,
    "llm": 2,
    "classify": 2,
    STAGE_VALIDATING: 3,
    "validation": 3,
    "validate": 3,
    STAGE_SAVING: 3,
    STAGE_REVIEW: STAGE_ALL_DONE,
    STAGE_COMPLETED: STAGE_ALL_DONE,
    "saved": STAGE_ALL_DONE,
    "done": STAGE_ALL_DONE,
    STAGE_QUEUED: STAGE_NONE,
}

# Label status job (satu sumber untuk TU, Sekre, dan Beranda).
STATUS_LABELS: Dict[str, str] = {
    "queued": "Antre",
    "running": "Diproses",
    "review": "Perlu review",
    "completed": "Selesai",
    "failed": "Gagal",
    "cancelled": "Dibatalkan",
}

# Label untuk tahap di luar pemetaan (mis. data versi lama/tak dikenal).
LABEL_UNKNOWN_STAGE = "Tahap tidak dikenal"

# Tone semantik untuk warna badge/teks: selesai = sukses, berjalan = proses,
# gagal = gagal. Nilai ini memetakan ke token warna di ui/theme.py.
STAGE_STATE_TONES: Dict[str, str] = {
    "done": "success",
    "active": "accent",
    "failed": "danger",
    "pending": "neutral",
}

STAGE_STATE_LABEL: Dict[str, str] = {
    "done": "Selesai",
    "active": "Sedang berjalan",
    "failed": "Gagal",
    "pending": "Belum mulai",
}


def _normalize(stage: Any) -> str:
    return str(stage or "").strip().lower()


def stage_label(stage: Any) -> str:
    """Label tahap untuk UI; identifier internal tidak pernah ditampilkan."""
    key = _normalize(stage)
    if not key:
        return "-"
    return STAGE_LABELS.get(key, LABEL_UNKNOWN_STAGE)


def stage_index(stage: Any) -> int:
    """Indeks langkah 0..3 pada strip pipeline; ``STAGE_ALL_DONE`` bila tuntas.

    Tahap tak dikenal mengembalikan ``STAGE_NONE`` — bukan 0 — agar tidak
    tampil seolah-olah masih di langkah "Unduh".
    """
    return _STAGE_INDEX.get(_normalize(stage), STAGE_NONE)


def stage_state(index: int, status: Any) -> str:
    """Status visual satu langkah: done/active/failed/pending."""
    key = _normalize(status)
    if key == "completed" or index >= STAGE_ALL_DONE:
        return "done"
    if key == "failed":
        if index < 0:
            return "pending"
        return "failed"
    if index < 0:
        return "pending"
    return "active"


def stage_tone(state: str) -> str:
    """Tone token warna untuk satu state langkah."""
    return STAGE_STATE_TONES.get(state, "neutral")


def stage_states(status: Any, stage: Any) -> Tuple[str, ...]:
    """State setiap langkah pipeline untuk satu job."""
    index = stage_index(stage)
    states = []
    for step in range(len(STAGE_STEPS)):
        if _normalize(status) == "completed" or index >= STAGE_ALL_DONE:
            states.append("done")
            continue
        if index < 0:
            states.append("pending")
            continue
        if step < index:
            states.append("done")
        elif step == index:
            states.append("failed" if _normalize(status) == "failed" else "active")
        else:
            states.append("pending")
    return tuple(states)


def progress_text(job: Dict[str, Any]) -> str:
    """Ringkasan "Tahap: <label> (<progress>%)" yang dipakai semua layar."""
    stage = stage_label(job.get("stage"))
    try:
        percent = int(job.get("progress") or 0)
    except (TypeError, ValueError):
        percent = 0
    return f"Tahap: {stage} ({percent}%)"


def log_level(status: Any, has_error: bool = False) -> str:
    """Tingkat baris log: "info", "peringatan", atau "gagal".

    ``has_error`` hanya untuk event yang memang membawa pesan kesalahan —
    teks detail biasa tidak boleh dianggap kegagalan.
    """
    key = _normalize(status)
    if key == "failed" or has_error:
        return "gagal"
    if key in {"cancelled", "review"}:
        return "peringatan"
    return "info"


LOG_LEVEL_LABELS: Dict[str, str] = {
    "info": "Info",
    "peringatan": "Peringatan",
    "gagal": "Gagal",
}

# Tone token warna per tingkat log.
LOG_LEVEL_TONES: Dict[str, str] = {
    "info": "muted",
    "peringatan": "warn",
    "gagal": "danger",
}


def log_level_label(level: str) -> str:
    return LOG_LEVEL_LABELS.get(level, LOG_LEVEL_LABELS["info"])


def log_level_tone(level: str) -> str:
    return LOG_LEVEL_TONES.get(level, LOG_LEVEL_TONES["info"])
