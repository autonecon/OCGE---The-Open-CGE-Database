#!/usr/bin/env bash
# 2024 reference year: the same OECD Table 14 query as fetch_oecd_table14.sh, 2017-2024, under a new name.
set -euo pipefail; cd "$(dirname "$0")"
curl -sSf --retry 3 --max-time 900 -H 'Accept: application/vnd.sdmx.data+csv; charset=utf-8' 'https://sdmx.oecd.org/public/rest/data/OECD.SDD.NAD,DSD_NASEC10@DF_TABLE14,/A..S1+S13...D29+D3+D39+D31+D21............?startPeriod=2017&endPeriod=2024' | gzip -n > oecd_table14_d21_d29_d3_2017_2024.csv.gz
sha256sum oecd_table14_d21_d29_d3_2017_2024.csv.gz | tee fetch_2024.log
