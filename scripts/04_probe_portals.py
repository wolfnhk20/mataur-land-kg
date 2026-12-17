"""Step 04 - attempt the interactive government portals and record evidence.

The brief names UP Bhulekh (Khatauni: khasra, khata, owners, area), UP BhuNaksha
(cadastral geometry) and the UP GeoDashboard. These portals are interactive and may be
unavailable / require a captcha-authenticated session. This script does NOT try to
bypass any login or captcha: it makes plain public requests, saves the HTTP evidence,
and the gaps are carried into data/processed/data_gaps.csv instead of fabricating values.

Run:  python scripts/04_probe_portals.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, STUDY_AREA, http_request, utc_now, write_json  # noqa: E402

OUT_DIR = RAW / "portal_access"
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}

BHUNAKSHA_BASE = "https://upbhunaksha.gov.in/bhunakshaserver"

TARGETS = [
    {
        "key": "up_bhulekh_home",
        "dataset": "UP Bhulekh Khatauni",
        "url": "https://upbhulekh.gov.in/",
        "method": "GET",
        "purpose": "Khatauni land record portal (owner, khata, khasra, recorded area)",
    },
    {
        "key": "up_bhulekh_geodashboard_report",
        "dataset": "UP GeoDashboard",
        "url": "https://upbhulekh.gov.in/GeoDashboard/public_report?distCode=138&tehsilCode=00732",
        "method": "GET",
        "purpose": "Official village-code verification and Khatauni digitization status",
    },
    {
        "key": "up_bhulekh_geodashboard_home",
        "dataset": "UP GeoDashboard",
        "url": "https://upbhulekh.gov.in/GeoDashboard/",
        "method": "GET",
        "purpose": "GeoDashboard landing page",
    },
    {
        "key": "up_bhunaksha_home",
        "dataset": "UP BhuNaksha",
        "url": "https://upbhunaksha.gov.in/",
        "method": "GET",
        "purpose": "Cadastral map portal (parcel polygon geometry, adjoining khasra)",
    },
    {
        "key": "up_bhunaksha_plot_798",
        "dataset": "UP BhuNaksha",
        "url": f"{BHUNAKSHA_BASE}/v1/khasramap/plot?bhucode={STUDY_AREA['village_code']}&id=798",
        "method": "POST",
        "purpose": "Public plot/geometry API for khasra 798 (as called by the portal's Angular app)",
    },
    {
        "key": "up_bhunaksha_plot_800",
        "dataset": "UP BhuNaksha",
        "url": f"{BHUNAKSHA_BASE}/v1/khasramap/plot?bhucode={STUDY_AREA['village_code']}&id=800",
        "method": "POST",
        "purpose": "Public plot/geometry API for khasra 800",
    },
    {
        "key": "up_bhunaksha_plot_1361",
        "dataset": "UP BhuNaksha",
        "url": f"{BHUNAKSHA_BASE}/v1/khasramap/plot?bhucode={STUDY_AREA['village_code']}&id=1361",
        "method": "POST",
        "purpose": "Public plot/geometry API for khasra 1361",
    },
    {
        "key": "nasa_appeears_api",
        "dataset": "NASA AppEEARS",
        "url": "https://appeears.earthdatacloud.nasa.gov/api/",
        "method": "GET",
        "purpose": "MODIS/Landsat land-cover and NDVI extraction (requires Earthdata Login token)",
    },
]


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for t in TARGETS:
        accessed = utc_now()
        headers = dict(BROWSER_HEADERS)
        if "bhunaksha" in t["url"]:
            headers.update({"Referer": "https://upbhunaksha.gov.in/", "Origin": "https://upbhunaksha.gov.in"})
        status, body, resp_headers, err = http_request(
            t["method"], t["url"], timeout=30, headers=headers
        )
        ct = resp_headers.get("Content-Type", "") if resp_headers else ""
        if "bhunaksha" in t["url"] and t["method"] == "POST":
            ct = ct or "application/json"
        preview = body[:1500].decode("utf-8", "replace") if body else ""
        record = {
            **t,
            "accessed_at_utc": accessed,
            "http_status": status,
            "content_type": ct,
            "bytes": len(body),
            "error": err,
            "body_preview": preview,
            "outcome": "ok" if status == 200 else (f"http_{status}" if status else "network_error"),
        }
        write_json(OUT_DIR / f"{t['key']}.json", record)
        results.append({k: v for k, v in record.items() if k != "body_preview"} | {"body_preview_len": len(preview)})
        print(f"[probe] {t['key']}: status={status} bytes={len(body)} outcome={record['outcome']} error={err}")

    write_json(OUT_DIR / "probe_results.json", {"accessed_at_utc": utc_now(), "results": results})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
