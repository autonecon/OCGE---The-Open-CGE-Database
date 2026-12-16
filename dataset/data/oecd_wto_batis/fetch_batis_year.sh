#!/usr/bin/env bash
# Fetch BaTIS (OECD-WTO, DF_BATIS 1.0) balanced exports, USD, adjustment B, all reporters/partners/EBOPS items for one
# year, in the same SDMX-CSV layout as ebops2022.csv; tot<YEAR>.csv is its SERVICE=S subset (as tot2022.csv).
# Added 30 Nov 2026 for the 2024 build. Usage: bash fetch_batis_year.sh 2024
set -euo pipefail
Y="$1"; cd "$(dirname "$0")"
curl -sS --fail -m 900 -H 'Accept: application/vnd.sdmx.data+csv' -o "ebops$Y.csv" \
  "https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_BATIS@DF_BATIS,1.0/..X.S..A.USD_EXC.B?startPeriod=$Y&endPeriod=$Y"
python3 -c "
import csv,sys
r=csv.reader(open('ebops$Y.csv')); h=next(r); i=h.index('SERVICE')
w=csv.writer(open('tot$Y.csv','w',newline='')); w.writerow(h)
[w.writerow(x) for x in r if x[i]=='S']"
sha256sum "ebops$Y.csv" "tot$Y.csv"
