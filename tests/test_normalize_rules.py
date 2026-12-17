"""Unit tests for the pure normalization rules (stdlib unittest; no database needed).

Run:  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from normalize_rules import (  # noqa: E402
    clean_text,
    mj_to_kwh,
    normalize_area,
    normalize_khasra,
    normalize_route_ref,
    power_clean,
)


class TestCleanText(unittest.TestCase):
    def test_nbsp_and_whitespace_collapsed(self) -> None:
        self.assertEqual(clean_text("  Mataur\u00a0  village \t "), "Mataur village")

    def test_empty_becomes_none(self) -> None:
        self.assertIsNone(clean_text("   "))
        self.assertIsNone(clean_text(None))


class TestKhasra(unittest.TestCase):
    def test_whitespace_around_slash(self) -> None:
        self.assertEqual(normalize_khasra(" 798 / 1 "), "798/1")

    def test_devanagari_digits_transliterated(self) -> None:
        self.assertEqual(normalize_khasra("७९८/१"), "798/1")

    def test_leading_zeros_stripped_per_segment(self) -> None:
        self.assertEqual(normalize_khasra("00798/0002"), "798/2")


class TestArea(unittest.TestCase):
    def test_hectare_devanagari(self) -> None:
        num, unit, ha, _rule = normalize_area("0.4500 हेक्टेयर", "")
        self.assertAlmostEqual(num, 0.45)
        self.assertEqual(unit, "hectare")
        self.assertAlmostEqual(ha, 0.45)

    def test_square_metres_to_hectare(self) -> None:
        num, unit, ha, rule = normalize_area("4500 वर्ग मीटर", "")
        self.assertAlmostEqual(num, 4500)
        self.assertEqual(unit, "sq_m")
        self.assertAlmostEqual(ha, 0.45)
        self.assertIn("0.0001", rule)

    def test_bigha_to_hectare(self) -> None:
        num, unit, ha, _rule = normalize_area("2", "बीघा")
        self.assertAlmostEqual(num, 2)
        self.assertEqual(unit, "bigha")
        self.assertAlmostEqual(ha, 2 * 0.252928)

    def test_unknown_unit_returns_none_hectares(self) -> None:
        _num, unit, ha, rule = normalize_area("2", "acre")
        self.assertIsNone(unit)
        self.assertIsNone(ha)
        self.assertIn("unrecognized", rule)


class TestRoadRefs(unittest.TestCase):
    def test_nh58_alias_to_nh334(self) -> None:
        r = normalize_route_ref("NH 58")
        self.assertEqual(r["canonical_ref"], "NH-334")
        self.assertEqual(r["alias_ref"], "NH-58")

    def test_nh334_compact(self) -> None:
        r = normalize_route_ref("NH334")
        self.assertEqual(r["canonical_ref"], "NH-334")
        self.assertEqual(r["alias_ref"], "NH-58")

    def test_nh334_with_hyphen(self) -> None:
        self.assertEqual(normalize_route_ref("NH-334")["canonical_ref"], "NH-334")

    def test_other_national_highway(self) -> None:
        r = normalize_route_ref("nh 24")
        self.assertEqual(r["canonical_ref"], "NH-24")
        self.assertIsNone(r["alias_ref"])

    def test_state_highway(self) -> None:
        self.assertEqual(normalize_route_ref("SH 57")["canonical_ref"], "SH-57")

    def test_mdr(self) -> None:
        r = normalize_route_ref("MDR101W")
        self.assertEqual(r["canonical_ref"], "MDR-101W")

    def test_empty(self) -> None:
        self.assertIsNone(normalize_route_ref(None)["canonical_ref"])
        self.assertIsNone(normalize_route_ref("  ")["canonical_ref"])


class TestPower(unittest.TestCase):
    def test_fill_sentinel_to_none(self) -> None:
        self.assertIsNone(power_clean(-999.0))
        self.assertIsNone(power_clean(-999))
        self.assertIsNone(power_clean(None))

    def test_real_value_kept(self) -> None:
        self.assertEqual(power_clean(23.58), 23.58)
        self.assertEqual(power_clean(0.0), 0.0)

    def test_mj_to_kwh(self) -> None:
        self.assertAlmostEqual(mj_to_kwh(15.8), 4.3889, places=4)
        self.assertAlmostEqual(mj_to_kwh(3.6), 1.0)
        self.assertIsNone(mj_to_kwh(None))


MOJIBAKE_TOKENS = ("Ã", "Â", "à¤", "à¥")


class TestProcessedCsvEncoding(unittest.TestCase):
    def test_no_mojibake_in_processed_csvs(self) -> None:
        processed = ROOT / "data" / "processed"
        csv_files = sorted(processed.glob("*.csv"))
        self.assertTrue(csv_files, "no processed CSV files found")
        for path in csv_files:
            text = path.read_text(encoding="utf-8")
            for token in MOJIBAKE_TOKENS:
                self.assertNotIn(token, text, f"{path.name} contains mojibake token {token!r}")


if __name__ == "__main__":
    unittest.main()
