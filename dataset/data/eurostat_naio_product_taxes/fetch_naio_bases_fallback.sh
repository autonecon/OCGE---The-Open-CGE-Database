#!/usr/bin/env bash
# Deep QA bug 1 (8 Dec 2026): fallbacks for the domestic-use base of the Eurostat product-tax rates (S13 non_energy_rates).
# naio_10_cp1610 (use table at BASIC prices) P6 is missing at the base year for the countries that send it every 5 years:
# their export share of supply comes from their latest earlier cp1610 year (with that year's cp15 TS_BP). Germany's
# cp1610 P6 is confidential in every year: its P6 at basic prices is its naio_10_cp16 (use table at PURCHASERS' prices) P6
# times the ratio of P6 at basic to P6 at purchasers' prices for the product, pooled over the countries that publish both in that year.
set -euo pipefail
cd "$(dirname "$0")"
B=https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data
curl -sfS -m 300 -o naio_10_cp1610_p6_2015_2021.csv "$B/naio_10_cp1610/A.MIO_EUR.P6.TOTAL..?startPeriod=2015&endPeriod=2021&format=SDMX-CSV"
curl -sfS -m 300 -o naio_10_cp15_ts_bp_2015_2021.csv "$B/naio_10_cp15/A.MIO_EUR.TOTAL.TS_BP..?startPeriod=2015&endPeriod=2021&format=SDMX-CSV"
curl -sfS -m 300 -o naio_10_cp16_p6_2015_2024.csv "$B/naio_10_cp16/A.MIO_EUR.TOTAL.P6..?startPeriod=2015&endPeriod=2024&format=SDMX-CSV"
sha256sum naio_10_cp1610_p6_2015_2021.csv naio_10_cp15_ts_bp_2015_2021.csv naio_10_cp16_p6_2015_2024.csv
