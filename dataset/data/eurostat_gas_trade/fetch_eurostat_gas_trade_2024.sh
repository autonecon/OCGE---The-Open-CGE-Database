#!/usr/bin/env bash
# 2024 reference year: same query as fetch_eurostat_gas_trade.sh for TIME_PERIOD 2024, saved under new names.
set -euo pipefail
cd "$(dirname "$0")"
API='https://ec.europa.eu/eurostat/api/dissemination/sdmx/3.0/data/dataflow/ESTAT'
for d in nrg_ti_gas nrg_te_gas; do
  curl -g -sSfL --retry 3 --max-time 300 -o "${d}_2024.csv" \
    "${API}/${d}/1.0/A.G3000.*.MIO_M3.*?c[TIME_PERIOD]=2024&format=csvdata&formatVersion=2.0&compress=false"
done
sha256sum nrg_t?_gas_2024.csv | tee fetch_2024.log
