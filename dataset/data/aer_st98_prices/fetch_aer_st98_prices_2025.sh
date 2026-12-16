#!/usr/bin/env bash
# 2024 reference year: AER ST98-2025 price workbook, where 2024 is an actual (AECO-C, Table S1.2). New name; older files kept.
set -euo pipefail
cd "$(dirname "$0")"
UA='Mozilla/5.0 (Matra data build)'
curl -sSfL --retry 3 --max-time 300 -A "$UA" -o st98-2025-prices-and-capital-expenditure-data.xlsx \
  https://www.aer.ca/documents/sts/ST98/2025/st98-2025-prices-and-capital-expenditure-data.xlsx
sha256sum st98-2025-prices-and-capital-expenditure-data.xlsx | tee fetch_2025.log
