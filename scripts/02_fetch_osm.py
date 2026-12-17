"""Step 02 - fetch OpenStreetMap data around the Mataur centroid.

Why the OSM API instead of only Overpass?
  During development the public Overpass instances were unreliable from this network
  (overpass-api.de timed out, kumi.systems returned an internal error, maps.mail.ru
  answered small queries but timed out on the full query). The official OSM API
  `/api/0.6/map?bbox=` endpoint returned the whole bbox cleanly in a few seconds, so it
  is used as the primary source. An Overpass query is kept as a documented fallback.

BBox: 77.66,29.08,77.78,29.20  (~13 km x 13 km around 29.137756 N, 77.716220 E)
The bbox is filtered down to a 6 km radius around the centroid during normalization.

Raw XML is written untouched under data/raw/osm/ with a _meta.json sidecar.

Run:  python scripts/02_fetch_osm.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, STUDY_AREA, http_request, save_raw, utc_now, write_json  # noqa: E402

OUT_DIR = RAW / "osm"
BBOX = "77.66,29.08,77.78,29.20"  # min_lon, min_lat, max_lon, max_lat
OSM_API_URL = "https://api.openstreetmap.org/api/0.6/map"

OVERPASS_ENDPOINTS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
OVERPASS_QUERY = f"""
[out:json][timeout:120];
(
  way["highway"](around:6000,{STUDY_AREA['centroid_lat']},{STUDY_AREA['centroid_lon']});
  way["railway"](around:6000,{STUDY_AREA['centroid_lat']},{STUDY_AREA['centroid_lon']});
  node["railway"](around:6000,{STUDY_AREA['centroid_lat']},{STUDY_AREA['centroid_lon']});
  way["waterway"](around:6000,{STUDY_AREA['centroid_lat']},{STUDY_AREA['centroid_lon']});
  way["power"](around:6000,{STUDY_AREA['centroid_lat']},{STUDY_AREA['centroid_lon']});
  nwr["place"](around:6000,{STUDY_AREA['centroid_lat']},{STUDY_AREA['centroid_lon']});
);
out tags geom;
"""


def fetch_osm_api() -> dict:
    url = f"{OSM_API_URL}?bbox={BBOX}"
    accessed = utc_now()
    status, body, _headers, err = http_request("GET", url, timeout=240)
    meta = {
        "source": "OpenStreetMap API v0.6 /map",
        "request_url": url,
        "bbox_wgs84": BBOX,
        "accessed_at_utc": accessed,
        "http_status": status,
        "error": err,
        "attribution": "© OpenStreetMap contributors, ODbL 1.0",
    }
    if status == 200 and body and b"<osm" in body[:500]:
        out_file = OUT_DIR / "osm_map_77.66_29.08_77.78_29.20.xml"
        meta["sha256"] = save_raw(out_file, body)
        meta["file"] = out_file.name
        meta["bytes"] = len(body)
        meta["n_nodes"] = body.count(b"<node ")
        meta["n_ways"] = body.count(b"<way ")
        meta["n_relations"] = body.count(b"<relation ")
        print(f"[osm] OSM API OK bytes={len(body)} nodes={meta['n_nodes']} ways={meta['n_ways']} relations={meta['n_relations']}")
        return {"ok": True, "meta": meta}
    print(f"[osm] OSM API failed status={status} error={err}")
    return {"ok": False, "meta": meta}


def fetch_overpass() -> dict:
    """Fallback only. Tries a few public Overpass instances."""
    attempts = []
    for endpoint in OVERPASS_ENDPOINTS:
        accessed = utc_now()
        status, body, _headers, err = http_request(
            "POST", endpoint, data={"data": OVERPASS_QUERY}, timeout=180
        )
        ok = False
        try:
            import json

            payload = json.loads(body)
            ok = isinstance(payload.get("elements"), list) and "remark" not in payload
        except Exception:  # noqa: BLE001
            ok = False
        attempts.append({"endpoint": endpoint, "http_status": status, "error": err, "ok": ok, "bytes": len(body)})
        if ok:
            out_file = OUT_DIR / "osm_overpass_fallback.json"
            meta = {
                "source": "Overpass API (fallback)",
                "request_url": endpoint,
                "overpass_query": OVERPASS_QUERY,
                "accessed_at_utc": accessed,
                "http_status": status,
                "file": out_file.name,
                "sha256": save_raw(out_file, body),
                "attempts": attempts,
            }
            print(f"[osm] Overpass fallback OK bytes={len(body)} endpoint={endpoint}")
            return {"ok": True, "meta": meta}
    print(f"[osm] Overpass fallback failed: {attempts}")
    return {"ok": False, "meta": {"attempts": attempts}}


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result = fetch_osm_api()
    if not result["ok"]:
        result = fetch_overpass()
    write_json(OUT_DIR / "osm_fetch.meta.json", result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
