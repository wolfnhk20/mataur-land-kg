"""Step 01 - fetch NASA POWER daily climate data for the Mataur centroid.

Raw responses are written untouched under data/raw/nasa_power/ with a _meta.json
sidecar recording the exact request URL, access time and SHA-256.

Windows fetched:
  1. Primary window from the brief: 2026-10-01 .. 2026-10-31
  2. Context window: 2025-10-01 .. 2026-10-31 (13 calendar months / 396 days, used for a seasonal context summary)

Run:  python scripts/01_fetch_nasa_power.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, STUDY_AREA, http_request, save_raw, sha256_bytes, utc_now, write_json  # noqa: E402

BASE_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMETERS = "T2M,PRECTOTCORR,ALLSKY_SFC_SW_DWN"
OUT_DIR = RAW / "nasa_power"

WINDOWS = [
    {"name": "primary_2026-10", "start": "20261001", "end": "20261031"},
    {"name": "context_2025-10_2026-10", "start": "20251001", "end": "20261031"},
]


def build_params(start: str, end: str) -> dict[str, str]:
    return {
        "parameters": PARAMETERS,
        "community": "AG",
        "longitude": str(STUDY_AREA["centroid_lon"]),
        "latitude": str(STUDY_AREA["centroid_lat"]),
        "start": start,
        "end": end,
        "format": "JSON",
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_ok = True
    for win in WINDOWS:
        params = build_params(win["start"], win["end"])
        accessed = utc_now()
        status, body, headers, err = http_request("GET", BASE_URL, params=params, timeout=90)
        out_file = OUT_DIR / f"nasa_power_mataur_{win['name']}.json"
        meta = {
            "dataset": "NASA POWER daily point (community AG)",
            "window": win,
            "request_url": BASE_URL,
            "request_params": params,
            "accessed_at_utc": accessed,
            "http_status": status,
            "error": err,
            "file": out_file.name,
        }
        if status == 200 and body:
            digest = save_raw(out_file, body)
            meta["sha256"] = digest
            try:
                import json

                payload = json.loads(body)
                param_data = payload["properties"]["parameter"]
                dates = sorted(next(iter(param_data.values())).keys())
                meta["n_days"] = len(dates)
                meta["first_date"] = dates[0] if dates else None
                meta["last_date"] = dates[-1] if dates else None
                meta["parameters_returned"] = sorted(param_data.keys())
                meta["header"] = payload.get("header")
                # count sentinel values as reported by the API
                sentinels = {}
                for pname, series in param_data.items():
                    sentinels[pname] = sum(1 for v in series.values() if v is not None and float(v) <= -900)
                meta["sentinel_counts_raw"] = sentinels
            except Exception as exc:  # noqa: BLE001
                meta["parse_error"] = repr(exc)
                all_ok = False
            print(f"[nasa_power] {win['name']}: OK status=200 bytes={len(body)} sha256={digest[:12]}...")
        else:
            all_ok = False
            meta["file"] = None
            # persist error evidence so the failure is auditable
            evidence = {"error": err, "http_status": status, "body_preview": body[:500].decode("utf-8", "replace")}
            write_json(OUT_DIR / f"nasa_power_mataur_{win['name']}.error.json", evidence)
            print(f"[nasa_power] {win['name']}: FAILED status={status} error={err}")
        write_json(OUT_DIR / f"nasa_power_mataur_{win['name']}.meta.json", meta)

    print(f"[nasa_power] parameters={PARAMETERS} lat={STUDY_AREA['centroid_lat']} lon={STUDY_AREA['centroid_lon']}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
