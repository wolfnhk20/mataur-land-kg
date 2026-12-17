"""Pure normalization rules (no I/O) - imported by 05_normalize.py and unit tests."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# canonical area unit -> (unit name, factor to hectares)
AREA_UNITS_TO_HA = {
    "hectare": ("hectare", 1.0),
    "hectares": ("hectare", 1.0),
    "ha": ("hectare", 1.0),
    "हेक्टेयर": ("hectare", 1.0),
    "sq_m": ("sq_m", 0.0001),
    "sqm": ("sq_m", 0.0001),
    "m2": ("sq_m", 0.0001),
    "square_metre": ("sq_m", 0.0001),
    "वर्ग मीटर": ("sq_m", 0.0001),
    "bigha": ("bigha", 0.252928),  # UP bigha = 2529.28 m^2 (varies locally; documented assumption)
    "बीघा": ("bigha", 0.252928),
    "biswa": ("biswa", 0.0126464),  # 1/20 UP bigha
}

# Highway alias rules. Brief: NH-58 / NH 334 -> canonical NH-334 (alt: NH-58).
NH_ALIASES = {
    "58": {"canonical": "NH-334", "alias": "NH-58", "rule": "Resolved old/new highway designation per brief: NH-58 (old) = NH-334 (new); canonical NH-334, alias NH-58"},
    "334": {"canonical": "NH-334", "alias": "NH-58", "rule": "Resolved old/new highway designation per brief: NH-58 (old) = NH-334 (new); canonical NH-334, alias NH-58"},
}

POWER_FILL_VALUE = -999.0
MJ_PER_KWH = 3.6


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def clean_text(s: Any) -> str | None:
    """Trim, NFC-normalize and collapse internal whitespace. Empty -> None."""
    if s is None:
        return None
    s = nfc(str(s)).replace("\u00a0", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s or None


def to_ascii_digits(s: str) -> str:
    return nfc(s).translate(DEVANAGARI_DIGITS)


def normalize_khasra(raw: str) -> str:
    """'798 / 1' -> '798/1'; strips spaces around '/', leading zeros per segment."""
    s = to_ascii_digits(str(raw)).strip()
    parts = [p.strip() for p in s.split("/")]
    out = []
    for p in parts:
        p = re.sub(r"\s+", "", p)
        p = re.sub(r"^0+(?=\d)", "", p)
        out.append(p)
    return "/".join(out)


def normalize_area(value: Any, unit: str) -> tuple[float | None, str | None, float | None, str]:
    """Parse '0.4500 हेक्टेयर' style input. Returns (numeric, canonical_unit, hectares, rule)."""
    num = None
    raw_unit = unit
    if isinstance(value, str):
        m = re.search(r"-?\d+(?:\.\d+)?", to_ascii_digits(value))
        if m:
            num = float(m.group(0))
        for token in AREA_UNITS_TO_HA:
            if token.lower() in value.lower():
                raw_unit = token
                break
    elif value is not None:
        num = float(value)
    key = str(raw_unit or "").strip().lower()
    if key not in AREA_UNITS_TO_HA:
        return num, None, None, f"unrecognized area unit '{unit}'"
    cu, factor = AREA_UNITS_TO_HA[key]
    ha = round(num * factor, 6) if num is not None else None
    rule = f"parsed numeric value; unit '{unit}' -> canonical '{cu}'" + (
        "" if factor == 1.0 else f"; converted to hectares (x {factor})"
    )
    return num, cu, ha, rule


def normalize_route_ref(raw: str | None) -> dict:
    """Normalize road refs: 'NH334' -> NH-334, 'NH 58' -> NH-334 (alias NH-58), 'MDR101W' -> MDR-101W."""
    out = {"raw": clean_text(raw), "canonical_ref": None, "alias_ref": None, "rule": None}
    if not raw:
        return out
    s = to_ascii_digits(str(raw)).strip().upper().replace(".", "")
    s = re.sub(r"\s+", " ", s)
    if not s:
        return out
    first = re.split(r"[;,]", s)[0].strip()
    compact = re.sub(r"[\s\-_]", "", first)
    m = re.match(r"^(?:NH|NATIONALHIGHWAY)[\-_ ]?(\d+)$", first.replace(" ", ""))
    if not m:
        m = re.match(r"^NH(\d+)$", compact)
    if m:
        num = m.group(1).lstrip("0") or "0"
        if num in NH_ALIASES:
            out.update(canonical_ref=NH_ALIASES[num]["canonical"], alias_ref=NH_ALIASES[num]["alias"], rule=NH_ALIASES[num]["rule"])
        else:
            out.update(canonical_ref=f"NH-{num}", rule=f"Normalized national highway ref '{raw}' to 'NH-{num}' (added hyphen, upper-case)")
        return out
    m = re.match(r"^(?:SH|STATEHIGHWAY)[\-_ ]?(\d+[A-Z]?)$", first.replace(" ", "")) or re.match(r"^SH(\d+[A-Z]?)$", compact)
    if m:
        out.update(canonical_ref=f"SH-{m.group(1)}", rule=f"Normalized state highway ref '{raw}' to 'SH-{m.group(1)}'")
        return out
    m = re.match(r"^(?:MDR|MAJORDISTRICROAD)[\-_ ]?(\d+[A-Z]?)$", first.replace(" ", "")) or re.match(r"^MDR(\d+[A-Z]?)$", compact)
    if m:
        out.update(canonical_ref=f"MDR-{m.group(1)}", rule=f"Normalized major district road ref '{raw}' to 'MDR-{m.group(1)}'")
        return out
    out.update(canonical_ref=first, rule="Unrecognized ref scheme; only whitespace/case normalized")
    return out


def power_clean(value: Any, fill_value: float = POWER_FILL_VALUE) -> float | None:
    """NASA POWER numeric cleaner: sentinel fill values (<= -900 or == fill_value) -> None."""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if abs(v - float(fill_value)) < 1e-6 or v <= -900:
        return None
    return v


def mj_to_kwh(value: float | None) -> float | None:
    """ALLSKY_SFC_SW_DWN is returned in MJ/m^2/day; convert to kWh/m^2/day (1 kWh = 3.6 MJ)."""
    if value is None:
        return None
    return round(value / MJ_PER_KWH, 4)
