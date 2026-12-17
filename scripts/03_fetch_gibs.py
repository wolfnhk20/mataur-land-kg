"""Step 03 - fetch NASA GIBS reference imagery tiles for the Mataur centroid.

GIBS (Global Imagery Browse Services) is NASA's public WMTS imagery service. AppEEARS
(the other EO source named in the brief) requires an Earthdata Login, so it is recorded
as not used; GIBS gives us reference rasters without authentication:

  * MODIS Terra Corrected Reflectance (True Color), 2026-10-15, zoom 8 tile
  * MODIS Terra NDVI 8-day composite, 2026-10-16, zoom 8 tile

The WMTS capabilities document is saved gzipped (raw, untouched) and the selected tile
PNGs/JPGs are saved as-is under data/raw/gibs/. A scenes manifest is written to
data/raw/gibs/scenes.json and later normalized into satellite_scenes.csv.

Run:  python scripts/03_fetch_gibs.py
"""
from __future__ import annotations

import gzip
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, STUDY_AREA, http_request, save_raw, sha256_bytes, utc_now, write_json  # noqa: E402

OUT_DIR = RAW / "gibs"
BASE = "https://gibs.earthdata.nasa.gov/wmts/epsg4326/best"
CAPS_URL = f"{BASE}/1.0.0/WMTSCapabilities.xml"
TMS = "250m"
ZOOM = 8

SCENES = [
    {
        "scene_key": "truecolor_2026-10-15",
        "layer": "MODIS_Terra_CorrectedReflectance_TrueColor",
        "time": "2026-10-15",
        "ext": "jpg",
        "product": "MODIS Terra Corrected Reflectance (True Color)",
        "notes": "Daily true-colour reference imagery (not a calibrated measurement).",
    },
    {
        "scene_key": "ndvi_8day_2026-10-16",
        "layer": "MODIS_Terra_NDVI_8Day",
        "time": "2026-10-16",
        "ext": "png",
        "product": "MODIS Terra NDVI 8-day composite",
        "notes": "Global NDVI 8-day composite rendered by GIBS; stored as image reference only (pixel values are colour-mapped, not the raw NDVI product).",
    },
]


def parse_namespaces(root: ET.Element) -> dict[str, str]:
    """Extract namespace URIs from the root tag and common prefixes."""
    ns = {}
    if root.tag.startswith("{"):
        uri = root.tag.split("}")[0][1:]
        ns["default"] = uri
    # discover ows namespace by scanning the first 20 elements
    for el in list(root)[:5]:
        for key, val in el.attrib.items():
            if key.startswith("{"):
                ns.setdefault("x", key.split("}")[0][1:])
    text = ET.tostring(root, encoding="unicode")[:5000] if False else ""
    return ns


def find_layers(root: ET.Element):
    """Yield every <Layer> element that has an ows:Identifier, with its own identifier."""
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag != "Layer":
            continue
        ident = None
        title = None
        for child in el:
            ctag = child.tag.split("}")[-1]
            if ctag == "Identifier":
                ident = (child.text or "").strip()
            elif ctag == "Title":
                title = (child.text or "").strip()
        if ident:
            yield ident, title, el


def get_tms_definition(root: ET.Element, tms_ident: str, zoom: int) -> dict:
    for el in root.iter():
        if el.tag.split("}")[-1] != "TileMatrixSet":
            continue
        ident = None
        for child in el:
            if child.tag.split("}")[-1] == "Identifier":
                ident = (child.text or "").strip()
        if ident != tms_ident:
            continue
        for tm in el:
            if tm.tag.split("}")[-1] != "TileMatrix":
                continue
            vals = {c.tag.split("}")[-1]: (c.text or "").strip() for c in tm}
            if vals.get("Identifier") == str(zoom):
                origin = [float(v) for v in re.split(r"[\s,]+", vals["TopLeftCorner"].strip())]
                return {
                    "tms": tms_ident,
                    "zoom": zoom,
                    "scale_denominator": float(vals["ScaleDenominator"]),
                    "tile_width": int(vals["TileWidth"]),
                    "tile_height": int(vals["TileHeight"]),
                    "matrix_width": int(vals["MatrixWidth"]),
                    "matrix_height": int(vals["MatrixHeight"]),
                    "origin_lon": origin[0],
                    "origin_lat": origin[1],
                }
    raise RuntimeError(f"TileMatrixSet {tms_ident} zoom {zoom} not found")


def tile_for(lon: float, lat: float, tms_def: dict) -> tuple[int, int]:
    lon_span = 360.0 / tms_def["matrix_width"]
    lat_span = 180.0 / tms_def["matrix_height"]
    col = int(math.floor((lon - tms_def["origin_lon"]) / lon_span))
    row = int(math.floor((tms_def["origin_lat"] - lat) / lat_span))
    return col, row


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    accessed = utc_now()

    # 1. Capabilities (raw, gzipped to keep the repo light)
    status, body, _h, err = http_request("GET", CAPS_URL, timeout=120)
    caps_file = OUT_DIR / "WMTSCapabilities.xml.gz"
    if status == 200 and body:
        caps_file.write_bytes(gzip.compress(body))
        write_json(
            OUT_DIR / "WMTSCapabilities.meta.json",
            {
                "source": "NASA GIBS WMTS capabilities",
                "request_url": CAPS_URL,
                "accessed_at_utc": accessed,
                "http_status": status,
                "file": caps_file.name,
                "encoding": "gzip",
                "sha256_uncompressed": sha256_bytes(body),
                "bytes_uncompressed": len(body),
            },
        )
        print(f"[gibs] capabilities OK bytes={len(body)}")
    else:
        print(f"[gibs] capabilities FAILED status={status} error={err}")
        return 1

    root = ET.fromstring(body)

    # 2. Layer metadata lookup
    layers = {ident: (title, el) for ident, title, el in find_layers(root)}
    tms_def = get_tms_definition(root, TMS, ZOOM)
    print(f"[gibs] TMS {TMS} z{ZOOM}: grid={tms_def['matrix_width']}x{tms_def['matrix_height']} tile={tms_def['tile_width']}px")

    scenes_out = []
    ok_all = True
    for sc in SCENES:
        if sc["layer"] not in layers:
            print(f"[gibs] layer not found: {sc['layer']}")
            ok_all = False
            continue
        title, el = layers[sc["layer"]]
        # capture the default/platform time range advertised by the layer
        adver = []
        for child in el:
            if child.tag.split("}")[-1] == "Dimension":
                for sub in child:
                    if sub.tag.split("}")[-1] == "Value" and sub.text:
                        adver.append(sub.text.strip())
        col, row = tile_for(STUDY_AREA["centroid_lon"], STUDY_AREA["centroid_lat"], tms_def)
        url = f"{BASE}/{sc['layer']}/default/{sc['time']}/{TMS}/{ZOOM}/{row}/{col}.{sc['ext']}"
        acc = utc_now()
        status, body, headers, err = http_request("GET", url, timeout=90)
        if status != 200 or not body:
            print(f"[gibs] scene {sc['scene_key']} FAILED status={status} error={err}")
            ok_all = False
            continue
        img_name = f"{sc['scene_key']}_{sc['layer']}_z{ZOOM}_r{row}_c{col}.{sc['ext']}"
        img_path = OUT_DIR / img_name
        digest = save_raw(img_path, body)

        lon_span = 360.0 / tms_def["matrix_width"]
        lat_span = 180.0 / tms_def["matrix_height"]
        min_lon = tms_def["origin_lon"] + col * lon_span
        max_lon = min_lon + lon_span
        max_lat = tms_def["origin_lat"] - row * lat_span
        min_lat = max_lat - lat_span

        scene = {
            "scene_key": sc["scene_key"],
            "source": "NASA GIBS",
            "layer": sc["layer"],
            "title": title,
            "product": sc["product"],
            "observation_date": sc["time"],
            "tile_matrix_set": TMS,
            "zoom": ZOOM,
            "tile_row": row,
            "tile_col": col,
            "image_path": f"data/raw/gibs/{img_name}",
            "file": img_name,
            "bytes": len(body),
            "sha256": digest,
            "content_type": headers.get("Content-Type", ""),
            "source_url": url,
            "accessed_at_utc": acc,
            "bbox_min_lon": round(min_lon, 6),
            "bbox_min_lat": round(min_lat, 6),
            "bbox_max_lon": round(max_lon, 6),
            "bbox_max_lat": round(max_lat, 6),
            "notes": sc["notes"],
            "layer_time_values_advertised": (adver[0] if adver else None),
        }
        scenes_out.append(scene)
        print(f"[gibs] {sc['scene_key']}: OK bytes={len(body)} tile r{row} c{col} -> {img_name}")

    write_json(OUT_DIR / "scenes.json", {"accessed_at_utc": accessed, "tms": tms_def, "scenes": scenes_out})
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
