#!/usr/bin/env bash
# 2024 build: Eurostat naio_10_cp15 taxes less subsidies on products, to the latest year (data-2024 S10 port, 3 Dec 2026)
set -euo pipefail
cd "$(dirname "$0")"
curl -sfS -m 300 -o naio_10_cp15_d21x31_2015_2024.csv \
 "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/naio_10_cp15/A.MIO_EUR.TOTAL.D21X31..?startPeriod=2015&endPeriod=2024&format=SDMX-CSV"
sha256sum naio_10_cp15_d21x31_2015_2024.csv
