"""Shared helpers for the Heuro data-normalization pipeline.

Stdlib + requests/psycopg only. Every script imports ROOT/RAW/PROCESSED from here so
paths are stable no matter where the pipeline is launched from.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

# --------------------------------------------------------------------------------------
# UTF-8 console on Windows
# --------------------------------------------------------------------------------------
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
OUTPUTS = ROOT / "outputs"
ONTOLOGY = ROOT / "ontology"
SQL_DIR = ROOT / "sql"

# Verified study-area constants from the brief (Heuro, v2)
STUDY_AREA = {
    "state_code": "09",
    "state_name": "Uttar Pradesh",
    "district_code": "138",
    "district_name": "Meerut",
    "tehsil_code": "00732",
    "tehsil_name": "Sardhana",
    "village_code": "118661",
    "village_name": "Mataur",
    "village_name_hi": "मटौर",
    "block_name": "Daurala",
    "khasra_candidates": ["798", "800", "1361"],
    "primary_khasra": "798",
    "centroid_lat": 29.137756,
    "centroid_lon": 77.716220,
    "census_area_ha": 489.94,
    "census_area_km2": 4.90,
}

USER_AGENT = "heuro-data-challenge/0.1 (data engineering assessment; contact: see README)"


# --------------------------------------------------------------------------------------
# Time / hashing / JSON
# --------------------------------------------------------------------------------------
def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------------------
def http_request(
    method: str,
    url: str,
    *,
    params: dict | None = None,
    data: dict | None = None,
    json_body: Any = None,
    timeout: int = 60,
    headers: dict | None = None,
    session: requests.Session | None = None,
) -> tuple[int | None, bytes, dict, str | None]:
    """Perform an HTTP request.

    Returns (status_code | None, body_bytes, response_headers, error_message | None).
    Never raises for HTTP/network failures - callers record the failure as evidence.
    """
    h = {"User-Agent": USER_AGENT}
    if headers:
        h.update(headers)
    try:
        resp = (session or requests).request(
            method,
            url,
            params=params,
            data=data,
            json=json_body,
            timeout=timeout,
            headers=h,
        )
        return resp.status_code, resp.content, dict(resp.headers), None
    except Exception as exc:  # noqa: BLE001 - network failures are data we record
        return None, b"", {}, f"{type(exc).__name__}: {exc}"


def save_raw(path: Path, body: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return sha256_bytes(body)


# --------------------------------------------------------------------------------------
# .env loader + database settings
# --------------------------------------------------------------------------------------
def load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def db_settings() -> dict[str, Any]:
    load_dotenv()
    return {
        "host": os.environ.get("PGHOST", "localhost"),
        "port": int(os.environ.get("PGPORT", "5433")),
        "dbname": os.environ.get("PGDATABASE", "heuro"),
        "user": os.environ.get("PGUSER", "postgres"),
        "password": os.environ.get("PGPASSWORD", ""),
    }


def db_connect():
    import psycopg

    return psycopg.connect(**db_settings())
