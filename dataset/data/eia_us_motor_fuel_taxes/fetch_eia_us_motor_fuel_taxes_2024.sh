#!/usr/bin/env bash
# 2024 build: same EIA files, refetched under dated names so the 2022 build's copies stay as they are (3 Dec 2026)
set -euo pipefail
cd "$(dirname "$0")"
curl -sfS -m 120 -o pmm_fueltaxes_20261203.xlsx "https://www.eia.gov/petroleum/marketing/monthly/xls/fueltaxes.xlsx"
curl -sfS -m 120 -o MER_T03.07C_20261203.csv "https://www.eia.gov/totalenergy/data/browser/csv.php?tbl=T03.07C"
sha256sum pmm_fueltaxes_20261203.xlsx MER_T03.07C_20261203.csv
