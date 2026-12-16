#!/usr/bin/env bash
# IMF Government Finance Statistics, Statement of Operations (keyless SDMX 2.1, api.imf.org): G1151 customs and other
# import duties, every reporting country, general government (S13) and budgetary central government (S1311B), percent of
# GDP (POGDP_PT), 2022-2024. Integrity suite check 3b (14 Dec 2026): tariff revenue booked in the DB against IMF GFS.
set -euo pipefail
cd "$(dirname "$0")"
curl -sfS -m 600 -H "Accept: application/vnd.sdmx.data+csv;version=1.0.0" -o gfs_soo_customs_all_2022_2024.csv \
 "https://api.imf.org/external/sdmx/2.1/data/IMF.STA,GFS_SOO/.S13+S1311B.G1.G1151_T.POGDP_PT.A?startPeriod=2022&endPeriod=2024"
sha256sum gfs_soo_customs_all_2022_2024.csv
