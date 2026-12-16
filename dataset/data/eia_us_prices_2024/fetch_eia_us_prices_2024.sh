#!/usr/bin/env bash
# Fetch EIA US prices for S11 at base year 2024: Annual Coal Report 2024 (tables 28 and 31), Electric Power Annual 2024
# (tables 2.4 and 2.10), state electricity prices, natural gas prices. Same tables as ../eia_us_prices_2022/.
set -euo pipefail
cd "$(dirname "$0")"
UA='Mozilla/5.0 (Matra data build)'
get() { curl -sSfL --retry 3 --max-time 300 -A "$UA" -o "$2" "$1"; }
get https://www.eia.gov/coal/annual/pdf/acr.pdf ACR_2024_0584.pdf   # Annual Coal Report 2024 (Nov 2025)
pdftotext -layout ACR_2024_0584.pdf "${TMPDIR:-/tmp}/acr2024_layout.txt"
python3 -I extract_acr_tables.py "${TMPDIR:-/tmp}/acr2024_layout.txt" . 2024   # tables 28 and 31 to CSV
get https://www.eia.gov/electricity/annual/archive/2024/xls/epa_02_10.xlsx EPA2024_epa_02_10.xlsx
get https://www.eia.gov/electricity/annual/archive/2024/xls/epa_02_04.xlsx EPA2024_epa_02_04.xlsx
get https://www.eia.gov/electricity/data/state/avgprice_annual.xlsx avgprice_annual.xlsx
get https://www.eia.gov/dnav/ng/xls/NG_PRI_SUM_A_EPG0_PIN_DMCF_A.xls NG_PRI_SUM_A_EPG0_PIN_DMCF_A.xls
get https://www.eia.gov/dnav/ng/xls/NG_PRI_SUM_A_EPG0_PEU_DMCF_A.xls NG_PRI_SUM_A_EPG0_PEU_DMCF_A.xls
get https://www.eia.gov/dnav/ng/xls/NG_PRI_SUM_A_EPG0_PG1_DMCF_A.xls NG_PRI_SUM_A_EPG0_PG1_DMCF_A.xls
get https://www.eia.gov/dnav/ng/xls/NG_PRI_SUM_DCU_NUS_A.xls NG_PRI_SUM_DCU_NUS_A.xls
sha256sum *.pdf acr2024_*.csv *.xlsx *.xls | tee fetch.log
