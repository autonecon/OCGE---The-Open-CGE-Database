# UN Statistics Division energy statistics, UNdata SDMX extract for 2022

- **Folder:** `data/unsd_energy/`
- **Source page:** [https://unstats.un.org/unsd/energystats/data/](https://unstats.un.org/unsd/energystats/data/)
- **Download URL / API:** https://data.un.org/WS/rest/data/UNSD,DF_UNDATA_ENERGY,/?startPeriod=2022&endPeriod=2022&format=csv
- **Version:** DF_UNDATA_ENERGY 1.2, 2022
- **Download date / origin:** 2026-10-20
- **Licence:** UNdata terms of use (free, attribution)
- **Coverage (2022 or year-rule fallback):** 158 of 159 single economies (ITA absent from this extract; covered by EI/JODI/EIA)
- **Units:** natural units (TN, GWh, TJ) with conversion factors
- **Valuation basis / concept:** physical volumes
- **How it is used (PLAN.md stage):** Stage (g): energy volume gap-fill for countries without IEA balances, as GTAP 12 ch.12 pp.5-7.

## Files

| File | Bytes | SHA-256 |
|---|---|---|
| `unsd_energy/undata_energy_2022.csv` | 4,694,938 | `6666a18840ab8f0ae1de04a0e04d0e947723018ac3af30de2ca62a4d8fb3fa43` |

Per-file URLs are in `data/MANIFEST.csv`.

## 2023 and 2024 (added 30 Nov 2026, data-2024 step 2)

- `undata_energy_2023.csv`, `undata_energy_2024.csv`: same query with startPeriod=endPeriod=2023 / 2024. The URL now redirects to
  `https://data.un.org/legacy/ws/rest/...` (curl -L). A refetch of 2022 on 30 Nov 2026 is byte-identical to `undata_energy_2022.csv`.
- 2024 is thin: 24,477 observations for 208 areas, against 63,896 for 230 areas in 2023 and 64,200 in 2022. Most countries'
  2024 energy balances are not yet in UNdata, so a 2024 build needs a fill rule (latest year per country and item) for this source.
