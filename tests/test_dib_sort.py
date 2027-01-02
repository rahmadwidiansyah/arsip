from __future__ import annotations

import unittest

from core.engine.dib_sort import ROLE_BERKAS, ROLE_ITEM, parse_no_berkas, sort_dib_rows


def _row(row_id: int, no_berkas: str, row_index: int = 0) -> dict:
    return {
        "id": row_id,
        "no_berkas": no_berkas,
        "row_index": row_index,
        "no_item": row_index + 1,
    }


def _berkas_sequence(rows: list[dict]) -> list[str]:
    return [row["no_berkas"] for row in rows if row["no_berkas"]]


class ParseNoBerkasTests(unittest.TestCase):
    def test_numeric_and_suffix_key(self) -> None:
        self.assertLess(parse_no_berkas("316"), parse_no_berkas("316A"))
        self.assertLess(parse_no_berkas("316A"), parse_no_berkas("316B"))
        self.assertLess(parse_no_berkas("316B"), parse_no_berkas("317"))

    def test_numeric_order_not_lexical(self) -> None:
        self.assertLess(parse_no_berkas("99"), parse_no_berkas("100"))

    def test_empty_is_last(self) -> None:
        self.assertGreater(parse_no_berkas(""), parse_no_berkas("999Z"))

    def test_leading_zero_matches_number(self) -> None:
        self.assertEqual(parse_no_berkas("0316")[:3], parse_no_berkas("316")[:3])


class SortDibRowsTests(unittest.TestCase):
    def test_sorts_by_berkas_with_letters(self) -> None:
        rows = [
            _row(1, "317"),
            _row(2, "316"),
            _row(3, "316B"),
            _row(4, "316A"),
        ]
        ordered = sort_dib_rows(rows)
        self.assertEqual(_berkas_sequence(ordered), ["316", "316A", "316B", "317"])

    def test_children_stay_with_parent_regardless_of_count(self) -> None:
        rows = [
            _row(1, "316"),
            _row(2, "", 1),
            _row(3, "", 2),
            _row(4, "317"),
            _row(5, "318"),
            _row(6, "", 1),
            _row(7, "", 2),
            _row(8, "", 3),
            _row(9, "", 4),
            _row(10, "", 5),
        ]
        ordered = sort_dib_rows(rows)
        self.assertEqual(
            [row["id"] for row in ordered], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        )

    def test_parent_always_before_children(self) -> None:
        rows = [
            _row(1, "320"),
            _row(2, "", 1),
            _row(3, "319"),
            _row(4, "", 1),
        ]
        ordered = sort_dib_rows(rows)
        self.assertEqual([row["id"] for row in ordered], [3, 4, 1, 2])
        self.assertEqual(ordered[0]["role"], ROLE_BERKAS)
        self.assertEqual(ordered[1]["role"], ROLE_ITEM)

    def test_parent_first_even_if_row_index_unusual(self) -> None:
        rows = [_row(1, "316", 5), _row(2, "", 0)]
        ordered = sort_dib_rows(rows)
        self.assertEqual([row["id"] for row in ordered], [1, 2])

    def test_parent_no_berkas_is_filled_down(self) -> None:
        rows = [_row(1, "316"), _row(2, "", 1), _row(3, "", 2)]
        ordered = sort_dib_rows(rows)
        self.assertEqual(
            [row["parent_no_berkas"] for row in ordered], ["316", "316", "316"]
        )

    def test_group_start_flags(self) -> None:
        rows = [_row(1, "316"), _row(2, "", 1), _row(3, "317")]
        ordered = sort_dib_rows(rows)
        self.assertEqual(
            [row["is_group_start"] for row in ordered], [True, False, True]
        )

    def test_orphan_rows_go_last(self) -> None:
        rows = [_row(1, ""), _row(2, "316")]
        ordered = sort_dib_rows(rows)
        self.assertEqual([row["id"] for row in ordered], [2, 1])

    def test_same_berkas_saved_twice_stays_adjacent(self) -> None:
        rows = [
            _row(1, "316"),
            _row(2, "", 1),
            _row(3, "316"),
            _row(4, "", 1),
        ]
        ordered = sort_dib_rows(rows)
        self.assertEqual([row["id"] for row in ordered], [1, 2, 3, 4])

    def test_does_not_mutate_input_rows(self) -> None:
        rows = [_row(1, "316"), _row(2, "", 1)]
        sort_dib_rows(rows)
        self.assertNotIn("role", rows[0])
        self.assertNotIn("parent_no_berkas", rows[0])


if __name__ == "__main__":
    unittest.main()
