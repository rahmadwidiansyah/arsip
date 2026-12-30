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


def build_kk_classification_formula(
    row: int | None = None,
    separator: str = ";",
) -> str:
    """KK kolom J: segmen kedua Nomor Surat (E), hanya bila berpola "XX.…".

    Jika ``row`` adalah ``None`` (default untuk TSV), gunakan referensi baris
    fleksibel bebas tanda kutip (``INDEX(E:E;ROW())``) agar aman di-paste ke
    baris mana saja di Google Sheets/Excel.
    """
    s = normalize_separator(separator)
    if row is None:
        e = f"INDEX(E:E{s}ROW())"
        # Bebas tanda kutip: CHAR(47)='/', CHAR(46)='.', MID(e;1;0)=''.
        p = f"FIND(CHAR(47){s}{e})"
        q = f"FIND(CHAR(47){s}{e}{s}{p}+1)"
        blank = f"MID({e}{s}1{s}0)"
        return (
            f"=IFERROR(IF(MID({e}{s}{p}+3{s}1)=CHAR(46){s}"
            f"MID({e}{s}{p}+1{s}{q}-{p}-1){s}{blank}){s}{blank})"
        )

    e = f"E{row}"
    x = _no_space(e, s)
    p = f'FIND("/{s}{x})'
    q = f'FIND("/{s}{x}{s}{p}+1)'
    return (
        f'=IF({e}=""{s}""{s}IFERROR(IF(MID({x}{s}{p}+3{s}1)="."{s}'
        f'MID({x}{s}{p}+1{s}{q}-{p}-1){s}""){s}""))'
    )


def build_dib_formulas(
    row: int | None = None,
    separator: str = ";",
) -> Dict[str, str]:
    """Master DIB kolom C, D, M, N, O, P.

    Jika ``row`` adalah ``None`` (default untuk TSV), gunakan referensi baris
    fleksibel bebas tanda kutip (``INDEX(B:B;ROW())`` / ``INDEX(C:C;ROW())``)
    seperti pola ekspor TSV Tata Usaha agar rumus tetap benar saat di-paste ke
    baris spreadsheet mana saja.
    """
    s = normalize_separator(separator)
    master = MASTER_RANGE

    if row is None:
        b_ref = f"INDEX(B:B{s}ROW())"
        c_ref = f"INDEX(C:C{s}ROW())"
        b_blank = f"MID({b_ref}{s}1{s}0)"
        c_blank = f"MID({c_ref}{s}1{s}0)"

        def flex_lookup(key: str, col_index: int, blank: str) -> str:
            return (
                f"=IFERROR(VLOOKUP({key}{s}{master}{s}{col_index}{s}0){s}{blank})"
            )

        return {
            "C": f"=MID({b_ref}{s}1{s}8)",
            "D": flex_lookup(c_ref, 2, c_blank),
            "M": flex_lookup(b_ref, 4, b_blank),
            "N": flex_lookup(b_ref, 5, b_blank),
            "O": flex_lookup(b_ref, 6, b_blank),
            "P": flex_lookup(b_ref, 7, b_blank),
        }

    b = f"B{row}"
    c = f"$C{row}"
    abs_b = f"$B{row}"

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
