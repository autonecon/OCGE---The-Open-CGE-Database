#!/usr/bin/env bash
# 2024 reference year: same tables as fetch_eurostat_energy_prices.sh, 2017-S1 to 2024-S2, saved under new names
# (the 2022 files stay as they are). Eurostat dissemination API (SDMX 2.1, SDMX-CSV), keyless.
set -euo pipefail
cd "$(dirname "$0")"
UA='Mozilla/5.0 (Matra data build)'
get() { curl -sSfL --retry 3 --max-time 300 -A "$UA" -o "$2" "$1"; }
API=https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data
for d in nrg_pc_203 nrg_pc_205; do
  get "$API/$d/?format=SDMX-CSV&startPeriod=2017-S1&endPeriod=2024-S2&compressed=false" "${d}_2017S1_2024S2.csv"
done
sha256sum nrg_pc_*_2024S2.csv | tee fetch_2024.log
