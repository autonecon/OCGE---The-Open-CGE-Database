#!/usr/bin/env bash
# 2024 reference year: World Bank WDI API v2 (keyless JSON), the two S12 ch.14A regressors, 2011-2024.
set -euo pipefail; cd "$(dirname "$0")"
for s in AG.LND.ARBL.HA.PC NY.GDP.PCAP.CD; do
  curl -sSf --retry 3 --max-time 180 "https://api.worldbank.org/v2/country/all/indicator/$s?date=2011:2024&format=json&per_page=20000" -o "$s.json"
done
sha256sum *.json | tee fetch.log
