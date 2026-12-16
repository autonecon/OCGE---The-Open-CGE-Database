#!/usr/bin/env bash
# Fetch UN SNA official country data pages (Table 4.1 group 401, Table 2.3 group 203) for one economy-year.
# usage: fetch_undata_sna.sh ISO3 M49 GROUP YEAR   -> ISO3_GROUP_YEAR.html ; then python3 parse_undata_sna.py <dir>
r=$1; m=$2; g=$3; y=$4
curl -sSL -m 90 -o ${r}_${g}_${y}.html "https://data.un.org/Data.aspx?d=SNA&f=group_code:$g;country_code:$m;fiscal_year:$y"
