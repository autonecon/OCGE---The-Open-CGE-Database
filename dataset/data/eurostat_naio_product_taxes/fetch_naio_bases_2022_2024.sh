#!/usr/bin/env bash
# Deep QA bug 1 (8 Dec 2026): the bases for Eurostat product-tax rates (D21X31 / domestic use at basic prices)
set -euo pipefail
cd "$(dirname "$0")"
B=https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data
curl -sfS -m 300 -o naio_10_cp15_ts_bp_2022_2024.csv "$B/naio_10_cp15/A.MIO_EUR.TOTAL.TS_BP..?startPeriod=2022&endPeriod=2024&format=SDMX-CSV"
curl -sfS -m 300 -o naio_10_cp1610_p6_2022_2024.csv "$B/naio_10_cp1610/A.MIO_EUR.P6.TOTAL..?startPeriod=2022&endPeriod=2024&format=SDMX-CSV"
curl -sfS -m 300 -o naio_10_cp1610_p3_s14_2022_2024.csv "$B/naio_10_cp1610/A.MIO_EUR.P3_S14.TOTAL..?startPeriod=2022&endPeriod=2024&format=SDMX-CSV"
sha256sum naio_10_cp15_ts_bp_2022_2024.csv naio_10_cp1610_p6_2022_2024.csv naio_10_cp1610_p3_s14_2022_2024.csv
