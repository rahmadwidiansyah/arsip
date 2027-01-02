"""Urutan baris DIB berdasarkan nomor berkas, bukan waktu simpan."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

ROLE_BERKAS = "berkas"
ROLE_ITEM = "item"

_BERKAS_PATTERN = re.compile(r"^(\d+)([A-Z]*)$")


def parse_no_berkas(value: Any) -> Tuple[int, int, str, str]:
    """Kunci sortir berkas: (grup, angka, suffix, teks asli).

    Grup 0 untuk berkas valid, grup 1 untuk kosong/tidak valid supaya
    baris tanpa induk selalu berada di paling akhir.
    """
    text = str(value or "").strip().upper()
    match = _BERKAS_PATTERN.match(text)
    if not match:
        return (1, 0, "", text)
    return (0, int(match.group(1)), match.group(2), text)


def _group_rows(rows: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Kelompokkan baris: baris ber-no_berkas membuka grup, anak mengikutinya."""
    groups: List[List[Dict[str, Any]]] = []
    current: List[Dict[str, Any]] | None = None
    for row in rows:
        if str(row.get("no_berkas") or "").strip():
            current = [row]
            groups.append(current)
        elif current is not None:
            current.append(row)
        else:
            current = [row]
            groups.append(current)
    return groups


def _row_order(row: Dict[str, Any]) -> Tuple[int, int]:
    try:
        row_index = int(row.get("row_index") or 0)
    except (TypeError, ValueError):
        row_index = 0
    try:
        row_id = int(row.get("id") or 0)
    except (TypeError, ValueError):
        row_id = 0
    return (row_index, row_id)


def sort_dib_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Urutkan baris per berkas tanpa memecah grup induk/anak.

    Input harus dalam urutan simpan asli agar fill-down nomor berkas benar.
    Jumlah anak tidak pernah dipakai sebagai kunci sortir.
    """
    decorated: List[
        Tuple[Tuple[int, int, str, str, int], str, List[Dict[str, Any]]]
    ] = []
    for sequence, group in enumerate(_group_rows(rows)):
        berkas = str(group[0].get("no_berkas") or "").strip().upper()
        key = parse_no_berkas(berkas) + (sequence,)
        decorated.append((key, berkas, group))
    decorated.sort(key=lambda item: item[0])

    ordered: List[Dict[str, Any]] = []
    for _, berkas, group in decorated:
        parent = group[0]
        children = sorted(group[1:], key=_row_order)
        members = [parent] + children
        for index, row in enumerate(members):
            item = dict(row)
            item["role"] = ROLE_BERKAS if index == 0 else ROLE_ITEM
            item["parent_no_berkas"] = berkas
            item["is_group_start"] = index == 0
            ordered.append(item)
    return ordered
