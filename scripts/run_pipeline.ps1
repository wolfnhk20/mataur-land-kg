#requires -Version 5.1
<#
.SYNOPSIS
    Run the full Heuro pipeline end-to-end (fetch -> normalize -> load -> export -> answers).
.DESCRIPTION
    Steps 01-04 fetch remote data (network required; raw responses are saved under data/raw).
    Step 06 needs the PostgreSQL/PostGIS database named by PGDATABASE (default: heuro) to exist.
    Set the connection through environment variables or a .env file (see .env.example).
#>
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = "python"
}

$steps = @(
    "01_fetch_nasa_power.py",
    "02_fetch_osm.py",
    "03_fetch_gibs.py",
    "04_probe_portals.py",
    "05_normalize.py",
    "06_load_db.py",
    "07_export_graph.py",
    "08_answer_questions.py"
)

Push-Location $root
try {
    foreach ($step in $steps) {
        Write-Host "=== $step ==="
        & $py (Join-Path $PSScriptRoot $step)
        if ($LASTEXITCODE -ne 0) {
            throw "Step $step failed with exit code $LASTEXITCODE"
        }
    }
    Write-Host "=== unit tests ==="
    & $py -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) {
        throw "Unit tests failed with exit code $LASTEXITCODE"
    }
    Write-Host "Pipeline finished. See outputs/answers.md and outputs/kg_parcel_798.png."
}
finally {
    Pop-Location
}
