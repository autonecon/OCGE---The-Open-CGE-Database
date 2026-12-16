#!/usr/bin/env bash
# 2024 build: Eurostat household gas and electricity prices, 2024-S1 and 2024-S2 (data-2024 S10/S11 port, 3 Dec 2026)
set -euo pipefail
cd "$(dirname "$0")"
for t in nrg_pc_202 nrg_pc_204; do
  curl -sfS -m 300 -o ${t}_2024S1_2024S2.csv \
   "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/${t}/?format=SDMX-CSV&startPeriod=2024-S1&endPeriod=2024-S2&compressed=false"
done
sha256sum nrg_pc_202_2024S1_2024S2.csv nrg_pc_204_2024S1_2024S2.csv
