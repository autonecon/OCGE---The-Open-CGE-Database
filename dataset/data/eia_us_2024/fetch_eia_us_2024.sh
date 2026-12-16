#!/usr/bin/env bash
# Fetch keyless EIA US energy tables for the S11 US scrutiny section at base year 2024 (report-only).
# Same tables as ../eia_us_2022/fetch_eia_us_2022.sh; the files are multi-year series, refetched so they hold 2024.
set -euo pipefail
cd "$(dirname "$0")"
UA='Mozilla/5.0 (Matra data build)'
get() { curl -sSfL --retry 3 --max-time 300 -A "$UA" -o "$2" "$1"; }
for t in T01.02 T01.04A T01.04B T03.01 T04.01 T06.01 T07.01 T07.02A; do
  get "https://www.eia.gov/totalenergy/data/browser/csv.php?tbl=$t" "MER_${t}.csv"
done
get https://www.eia.gov/dnav/pet/xls/PET_SUM_SND_D_NUS_MBBL_A_CUR.xls PET_SUM_SND_D_NUS_MBBL_A_CUR.xls
get https://www.eia.gov/dnav/pet/xls/PET_PNP_REFP2_DC_NUS_MBBL_A.xls PET_PNP_REFP2_DC_NUS_MBBL_A.xls
get https://www.eia.gov/dnav/pet/xls/PET_MOVE_IMPCUS_A2_NUS_EPC0_IM0_MBBL_A.xls PET_MOVE_IMPCUS_A2_NUS_EPC0_IM0_MBBL_A.xls
get "https://www.eia.gov/dnav/pet/xls/PET_MOVE_EXP_DC_NUS-Z00_MBBL_A.xls" "PET_MOVE_EXP_DC_NUS-Z00_MBBL_A.xls"
get https://www.eia.gov/dnav/ng/xls/NG_SUM_LSUM_DCU_NUS_A.xls NG_SUM_LSUM_DCU_NUS_A.xls
get https://www.eia.gov/dnav/ng/xls/NG_MOVE_IMPC_S1_A.xls NG_MOVE_IMPC_S1_A.xls
get https://www.eia.gov/dnav/ng/xls/NG_MOVE_EXPC_S1_A.xls NG_MOVE_EXPC_S1_A.xls
sha256sum MER_*.csv *.xls | tee fetch.log
