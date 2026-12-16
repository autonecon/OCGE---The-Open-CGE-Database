# Eurostat EU-LFS: employment by occupation (ISCO-08 1-digit) and economic activity (NACE Rev.2 sections), lfsa_eisn2

- **Folder:** `data/eurostat_lfs/`
- **Source page:** [https://ec.europa.eu/eurostat/databrowser/view/lfsa_eisn2/default/table](https://ec.europa.eu/eurostat/databrowser/view/lfsa_eisn2/default/table)
- **Download URL / API:** https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/lfsa_eisn2/A..T...THS_PER.?format=SDMX-CSV&startPeriod=2011&endPeriod=2022
- **Version:** lfsa_eisn2 DSD v63.0, 2011-2022, ages 15+ and 20-64, both sexes
- **Download date / origin:** 2026-10-20
- **Licence:** Eurostat reuse policy: free reuse with acknowledgement (CC BY 4.0 equivalent, Commission Decision 2011/833/EU)
- **Coverage (2022 or year-rule fallback):** EU-27 + CH, NO, IS, UK, TR, RS, MK, ME, BA; 2022 for all EU countries missing from ILOSTAT EC2 (DEU NLD POL BEL SWE IRL DNK ROU FIN) and 2022 for ITA, ESP; many cells flagged u (low reliability) or suppressed
- **Units:** thousand persons (employed, incl. self-employed)
- **Valuation basis / concept:** persons, LFS (residence basis)
- **How it is used (PLAN.md stage):** Stage (h): occupation x industry employment for European regions missing from ILOSTAT EC2; occupation SHARES within NACE sections.

## Files

| File | Bytes | SHA-256 |
|---|---|---|
| `eurostat_lfs/lfsa_eisn2_2011_2022.csv` | 15,689,565 | `bc4a5062aa7313786b09a266d32571d37e8b1450c0b0bd2cf5c81d44eeac0bd6` |
| `eurostat_lfs/lfsa_eisn2_2023_2024.csv` | 2,555,171 | `2360172da7a5611d6d8f103f9a93ac6eeb073e8f655f81454acda6bfae589923` |

Per-file URLs are in `data/MANIFEST.csv`.

## 2023-2024 file (added 2026-12-09)

Same query with startPeriod=2023&endPeriod=2024 (Eurostat LAST UPDATE 30/10/26), fetched 2026-12-09 from the dissemination API for the 2024 base year. Used from S12 by the national labour tables (config/s12/national_labour_sources.csv, reader eurostat_lfsa_eisn2; stress test A14) for the European countries whose ILOSTAT window has no occupation x activity table: base year, else the latest year at or before it, ages 15+.
