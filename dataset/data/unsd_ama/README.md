# UN National Accounts Main Aggregates (AMA)

- **Folder:** `data/unsd_ama/`
- **Source page:** [https://unstats.un.org/unsd/snaama/](https://unstats.un.org/unsd/snaama/)
- **Download URL / API:** https://unstats.un.org/unsd/snaama/ (API https://unstats.un.org/unsd/amaapi/api/Data/basic/2,5,22)
- **Version:**
- **Download date / origin:** copied 2026-10-20 from an earlier build, earlier-build/sources/unsd_ama
- **Licence:** UN data terms
- **Coverage (2022 or year-rule fallback):** all UN members; no TWN
- **Units:** current USD
- **Valuation basis / concept:** GDP at market prices, UN exchange rates
- **How it is used (PLAN.md stage):** Stage (h): GDP control alternative/cross-check to WDI (concepts.md C14); top-50 ranking.

## Files

| File | Bytes | SHA-256 |
|---|---|---|
| `unsd_ama/PROVENANCE.txt` | 2,097 | `f69c138658f3c71aa0b822d3654d2d8d614482cc5b513aaea194ffd5a3cd1db2` |
| `unsd_ama/expenditure_2022.csv` | 16,506 | `5f8af569c8a493591c2d6ca9fc00eaa9bb4f31fe450c347af0d4b68cf3845cc4` |
| `unsd_ama/gva_gdp_current_usd.csv` | 535,679 | `aafb4ff4eb952f63af9aba528fbb91f513c5e3658a35584efe650636c8e9c9c9` |

Per-file URLs are in `data/MANIFEST.csv`.

## 2024 files (added 30 Nov 2026, data-2024 step 2)

- `Download-GDPcurrent-USD-countries.xlsx`: AMA download "GDP and its breakdown at current prices in US Dollars (all countries)", https://unstats.un.org/unsd/amaapi/api/file/2, fetched 30 Nov 2026, data 1970-2024.
- `Download-GDPPCcurrent-USD-countries.xlsx`: "Per Capita GDP at current prices in US Dollars (all countries)", https://unstats.un.org/unsd/amaapi/api/file/9, fetched 30 Nov 2026.
- `expenditure_2024.csv`: built by `build_expenditure_year.py 2024` (reproduces `expenditure_2022.csv` to 4.5e-8 with year 2022).
- `gva_gdp_current_usd_2024.csv`: built by `build_gva_gdp_years.py 2024 ...`; same layout as `gva_gdp_current_usd.csv`, 2010-2024. On every row the two files share, values agree to 5.7e-16 (relative). The new file also has ANT 2010-2012, which the old file lacked. The AMA `Data/basic` API used for the old file returned 404 on 30 Nov 2026, so the download files are used instead.
