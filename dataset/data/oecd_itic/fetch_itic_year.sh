#!/usr/bin/env bash
# Fetch ITIC total CIF/FOB margins (DF_ITIC 1.1, all importers and partners, commodities total, percent of CIF imports)
# for the base year and the year before, as ITIC_total_2022.csv (2021-2022). Added 30 Nov 2026 for the 2024 build.
# Usage: bash fetch_itic_year.sh 2024   (writes ITIC_total_2024.csv holding 2023 and 2024)
set -euo pipefail
Y="$1"; P=$((Y-1)); cd "$(dirname "$0")"
curl -sS --fail -m 900 -o "ITIC_total_$Y.csv" \
  "https://sdmx.oecd.org/sti-public/rest/data/OECD.SDD.TPS,DSD_ITIC@DF_ITIC,1.1/..C_F.C._T.A.PT_IM_CIF?startPeriod=$P&endPeriod=$Y&format=csvfilewithlabels"
sha256sum "ITIC_total_$Y.csv"
