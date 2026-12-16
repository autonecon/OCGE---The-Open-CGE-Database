#!/usr/bin/env bash
# 2024 reference year: the same OECD Table 6 queries as fetch_oecd_na_table6.sh, 2017-2024, under new names.
set -euo pipefail; cd "$(dirname "$0")"
H='Accept: application/vnd.sdmx.data+csv; charset=utf-8'
curl -sSf --retry 3 --max-time 900 -H "$H" 'https://sdmx.oecd.org/public/rest/data/OECD.SDD.NAD,DSD_NAMAIN10@DF_TABLE6,/A..S1..D1+B1G+D29X39+B2A3G+B3G+B2G........?startPeriod=2017&endPeriod=2024' | gzip -n > oecd_table6_activity_2017_2024.csv.gz
curl -sSf --retry 3 --max-time 900 -H "$H" 'https://sdmx.oecd.org/public/rest/data/OECD.SDD.NAD,DSD_NAMAIN10@DF_TABLE6,/A..S1..P51C........?startPeriod=2017&endPeriod=2024' | gzip -n > oecd_table6_p51c_2017_2024.csv.gz
sha256sum oecd_table6_*_2017_2024.csv.gz | tee fetch_2024.log
