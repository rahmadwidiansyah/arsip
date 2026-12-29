"""Generator rumus KK/DIB Sekre (setara Formulas.gs) untuk ekspor TSV/XLSX."""

from __future__ import annotations

from typing import Dict

# Range master sama dengan Formulas.gs / template Apps Script.
MASTER_RANGE = "'Master Klas JRA SKKAAD'!$B$8:$H$1400"


def normalize_separator(value: str | None) -> str:
    text = str(value or "").strip().lower()
    return "," if text in {",", "comma"} else ";"


def _no_space(ref: str, s: str) -> str:
    return f'SUBSTITUTE(SUBSTITUTE({ref}{s}CHAR(160){s}""){s}" "{s}"")'


def build_kk_classification_formula(row: int, separator: str = ";") -> str:
    """KK kolom J: segmen kedua Nomor Surat (E), hanya bila berpola "XX.…"."""
    s = normalize_separator(separator)
    e = f"E{row}"
    x = _no_space(e, s)
    p = f'FIND("/{s}{x})'
    q = f'FIND("/{s}{x}{s}{p}+1)'
    return (
        f'=IF({e}=""{s}""{s}IFERROR(IF(MID({x}{s}{p}+3{s}1)="."{s}'
        f'MID({x}{s}{p}+1{s}{q}-{p}-1){s}""){s}""))'
    )


def build_dib_formulas(row: int, separator: str = ";") -> Dict[str, str]:
    """Master DIB kolom C, D, M, N, O, P."""
    s = normalize_separator(separator)
    b = f"B{row}"
    c = f"$C{row}"
    abs_b = f"$B{row}"
    master = MASTER_RANGE

    def lookup(key: str, col_index: int) -> str:
        return (
            f'=IF({key}=""{s}""{s}IFERROR(VLOOKUP({key}{s}{master}{s}'
            f"{col_index}{s}FALSE){s}\"\"))"
        )

    return {
        "C": f'=IF({b}=""{s}""{s}LEFT({_no_space(b, s)}{s}8))',
        "D": lookup(c, 2),
        "M": lookup(abs_b, 4),
        "N": lookup(abs_b, 5),
        "O": lookup(abs_b, 6),
        "P": lookup(abs_b, 7),
    }
