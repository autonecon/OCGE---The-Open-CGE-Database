#!/bin/bash
# ONS MRET (UK trade) annual series, current prices, BoP basis, GBP million: total goods exports/imports and precious
# metals (incl. non-monetary gold). Used by the big-economy deep dive (UK goods vs BoP). Comparator only.
# Series: BOKG goods exports, BOKH goods imports, FSII precious-metals exports, FSIM? (imports looked up below).
set -e
for s in bokg bokh fsii; do
  curl -sf --max-time 60 -A "Mozilla/5.0" "https://www.ons.gov.uk/economy/nationalaccounts/balanceofpayments/timeseries/$s/mret/data" -o "${s}_mret.json"
done
date -u +"fetched %Y-%m-%dT%H:%MZ" > FETCHED.txt
sha256sum *_mret.json > SHA256SUMS
