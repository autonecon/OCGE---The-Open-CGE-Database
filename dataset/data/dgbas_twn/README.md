# DGBAS Taiwan national accounts: GDP and deflators by expenditure, annual since 1981 (na8102a5a), plus 2021 GNI extract

- **Folder:** `data/dgbas_twn/`
- **Source page:** [https://data.gov.tw/dataset/44224](https://data.gov.tw/dataset/44224)
- **Download URL / API:** https://ws.dgbas.gov.tw/001/Upload/461/relfile/11525/230514/na8102a5a.xml (via data.gov.tw dataset 44224; host certificate chain incomplete, fetched with TLS verification off, SHA recorded)
- **Version:** na8102a5a as downloaded 2026-10-20; dgbas_twn_gni_2021.csv from repo-audit
- **Download date / origin:** 2026-10-20
- **Licence:** Open Government Data License, version 1.0 (Taiwan)
- **Coverage (2022 or year-rule fallback):** TWN 1981-2025; 2022 current-price: C 10,462,359; G 3,178,150; GFCF 6,406,426; inventories -11,331; X 15,377,124; M 12,592,298; GDP 22,820,430 (NT$ million)
- **Units:** NT$ million, current prices; chained 2021 NT$; deflators 2021=100
- **Valuation basis / concept:** market prices (GDP), purchasers prices (expenditure)
- **How it is used (PLAN.md stage):** Stage (h): TWN macro controls (TWN absent from WDI); stage (b2) TWN I-O targets.

## Files

| File | Bytes | SHA-256 |
|---|---|---|
| `dgbas_twn/dgbas_gdp_expenditure_2022_extract.csv` | 5,479 | `a825fff8d9d17c1d2fa8fa124f7cc086700283ed849ef6267e82959a0c9e8850` |
| `dgbas_twn/dgbas_twn_gni_2021.csv` | 93 | `c11dcd7e345f791ee62b3478b93deae823473a39aded26e653bdf36596d7b63b` |
| `dgbas_twn/na8102a5a_gdp_by_expenditure_annual.xml` | 1,060,940 | `bb91098f630f928af0d1075147a856ba7d86f608f7f1319e20d3c29174b33e39` |

Per-file URLs are in `data/MANIFEST.csv`.

## 2024 additions (30 Nov 2026, data-2024 steps 2-3)

- `dgbas_gdp_expenditure_2024_extract.csv`: 2024 original-value rows of `na8102a5a_gdp_by_expenditure_annual.xml` (the same rule reproduces the 2022 extract).
- `na8101a1a_national_income_main_annual.xml`: DGBAS national income main indicators, annual, from https://ws.dgbas.gov.tw/001/Upload/461/relfile/11525/230514/na8101a1a.xml, fetched 30 Nov 2026 with TLS verification on (the certificate chain now verifies).
- `dgbas_twn_gni_2024.csv`: built by `build_gni_year.py 2024` from that table: average rate 32.11 NT$/US$, GNI per head NT$1,142,070 (US$35,567). With 2021 the script reproduces `dgbas_twn_gni_2021.csv` byte for byte.

## Added 30 Nov 2026 (2024 step 3 review)

- `na8102a5a_gdp_by_expenditure_annual_2026nov.xml`: na8102a5a as served 30 Nov 2026, fetched with TLS verification on. DGBAS has
  revised 2024 and 2025 since the 20 Oct download (178 of 5,670 observations; 2024 GDP 25,737,088 -> 25,728,120 NT$ m,
  GFCF 6,646,891 -> 6,654,442); 1981-2023 unchanged. Used by the 2024 build only; the 2022 build keeps the 20 Oct file.
- `build_expenditure_extract.py <xml> <year>` writes `dgbas_gdp_expenditure_<year>_extract.csv`; it reproduces the 2022
  extract byte for byte from the 20 Oct file. `dgbas_gdp_expenditure_2024_extract.csv` is now built from the 30 Nov file.
