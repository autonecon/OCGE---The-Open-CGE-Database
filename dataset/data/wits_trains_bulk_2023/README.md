# WITS / UNCTAD TRAINS bulk: MFN and preferential AVEs (U2), requested 2023–2024

**not shipped — internal use only.** WITS/TRAINS terms: no (not shipped); no TRAINS-derived rate file is ever published or redistributed.

## Bottom line
- **No 2024 data exists in WITS/TRAINS as of 2026-12-03.** The job asked for all reporters, 2024 and 2023. WITS returned 2023 only. Three checks agree:
  1. The Bulk Download (TRAINS) year list (`PopulateYears`) stops at **2023** for all four duty types: MFN, MFN incl. AVE, Pref and Pref incl. AVE.
  2. The current TRAINS Tariff Measures table has 1,762 rows for 2023 (130 reporters) and **0 rows for 2024**.
  3. The public SDMX API answers HTTP 404 for USA 2024 (`.../reporter/840/partner/000/product/010121/year/2024/datatype/reported`) and HTTP 200 for 2023.
- The zip names keep the requested `2023_2024` label so they line up with the request, but **every inner file is 2023**.

## What was downloaded
- **Page:** WITS > Advanced Query > Bulk Download (TRAINS), https://wits.worldbank.org/WITS/WITS/AdvanceQuery/TRAINSBulkExport/TRAINSBulkExportQueryDefination.aspx?Page=TRAINSBulkExport. Logged in with a registered WITS account (no credential is stored here).
- **Selections:** Selective Download. Duty type "MFN Applied Rates (Including AVE)" (code 6), then "Preferential Rates (Including AVE)" (code 5). Estimate method "UNCTAD Method" (U2). **All** reporters in the list (MFN 140, Pref 157). Years 2024 and 2023 (year string `2024,2023;`).
- **WITS jobs (file URLs are one-time job links from Results > Download and View Results):**
  - MFNAVE2023_2024: job 3231909, https://wits.worldbank.org/data/3231909_3E1B0853-D.ZIP, 490,051 rows.
  - PREFAVE2023_2024: job 3231910, https://wits.worldbank.org/data/3231910_F057DB92-2.ZIP, 3,116,618 rows.
  - Both were submitted 2026-12-03 13:01 UTC+7 and downloaded 2026-12-03 13:01 UTC+7.
- **Files (all saved unchanged; only the outer job zips were renamed):**
  - `trains_mfn_ave_2023_2024.zip`: the WITS job zip. It holds 88 `AVEMFN_<nomen>_<ISO>_2023_U2.zip` members plus the stray `[Content_Types].xml`, the same structure as `wits_trains_bulk_2017_2022/`. Each member holds `JobID-<n>_AVEMFN_…CSV` with `NomenCode, Reporter_ISO_N, Year, ProductCode, Sum_Of_Rates, Min_Rate, Max_Rate, SimpleAverage, Nbr_NA_Lines, Nbr_Free_Lines, Nbr_AVE_Lines, Nbr_Dutiable_Lines, TotalNoOfValidLines, TotalNoOfLines, EstCode`.
  - `trains_pref_ave_2023_2024.zip`: 103 `AVEPref_<nomen>_<ISO>_2023_U2.zip` members plus `[Content_Types].xml`. Inner CSV columns: `NomenCode, Reporter_ISO_N, Year, ProductCode, Partner, ExcludedFrom, Sum_Of_Rates, Min_Rate, Max_Rate, SimpleAverage, TotalNoOfLines, Nbr_Pref_Lines, Nbr_MFN_Lines, Nbr_NA_Lines, EstCode`.
  - Vintage: the inner WITS CSVs are dated 2025-01-31 to 2025-08-28.
  - `groups/wits_tariff_measures_full.csv` (30,349 rows) and `groups/wits_pref_beneficiaries_full.csv` (28,789 data lines; WITS reports 28,031 rows):
    - Source: WITS Support Materials > TRAINS Tariff Measures and Preference Beneficiaries (https://wits.worldbank.org/WITS/WITS/Support%20Materials/TrfMeasures.aspx?Page=TfMeasures), Download > CSV.
    - Jobs: 3231912 (https://wits.worldbank.org/data/3231912_32CEE802-1.ZIP, downloaded 13:01 UTC+7) and 3231914 (https://wits.worldbank.org/data/3231914_E7973399-5.ZIP, downloaded 13:03 UTC+7). The single CSV in each job zip is saved byte for byte, in the Windows-1252 encoding WITS serves.
    - Compared with the October 2026 pull in `dataset/data/wits_trains_bulk_2017_2022/groups/`: same line counts, and the only differing lines are the accented or dash characters, which that copy had re-encoded. **No content change.**
    - A first beneficiaries job (3231913, request type "TRAINS Preference Beneficiaries") produced nothing. The retry with request type "TRN Preference Beneficiaries" worked. The empty job 3231913 is left in the WITS account.
  - `TRAINSPreferenceBenficiaries.xls` (server Last-Modified 2018-09-14) and `AllCountries.xls` (2011-02-03): http://wits.worldbank.org/data/public/TRAINSPreferenceBenficiaries.xls and http://wits.worldbank.org/data/public/AllCountries.xls, downloaded 2026-12-03 13:03 UTC+7. Byte-identical to the copies in `wits_trains_bulk_2017_2022/`.
  - `DERIVED_reporter_coverage_2023_2024.csv`: one row per reporter on either bulk list (190 codes). It shows whether the reporter is on each list and which nomenclature WITS served for 2023 and 2024 (blank means none).

## Coverage
| | Reporters on the bulk list | Files for 2023 | Files for 2024 |
|---|---|---|---|
| MFN AVE (U2) | 140 | 88 reporter codes (EUN plus the 27 EU member states listed separately) | 0 |
| Pref AVE (U2) | 157 | 103 reporter codes (EU only as EUN) | 0 |

Major reporters:
- **2023 MFN AVE:** USA H6, CHN, JPN, IND, AUS, EUN (plus the EU member states), KOR, CAN, MEX, IDN, TUR, GBR, ZAF.
- **No 2023 MFN AVE file:** BRA, ARG, RUS, SAU. BRA and ARG do have 2023 Pref AVE files.
- **2023 Pref AVE:** USA, CHN, JPN, IND, BRA, AUS, EUN, KOR, CAN, MEX, IDN, TUR, GBR, ZAF, ARG.
- **2024:** none of USA, CHN, JPN, IND, BRA, AUS or EU has 2024. **Every reporter is 2023-only or has neither.**

Under the year rule (2022, otherwise the latest earlier year), these 2023 files are newer than the 2022 target. They matter only if a 2024 base year is adopted.

| File | Bytes | SHA-256 |
|---|---|---|
| `AllCountries.xls` | 43520 | `a8558f0b84ff416e9616042a2f2743f5d7e786d32dd8daaa9b43b8fc5831b7b8` |
| `DERIVED_reporter_coverage_2023_2024.csv` | 6224 | `70f2379d3f7991c6e593f6259888fa26793a2104264805827b0ea6f3e2209c09` |
| `TRAINSPreferenceBenficiaries.xls` | 1659392 | `56d6c8b162942411179270bd29e59898c0625100e3acf2323b32dc278c188a39` |
| `groups/wits_pref_beneficiaries_full.csv` | 1664634 | `610815041be8f4c60047075dd21f35f785030dc5ed4adf1553c39fd71fc9056a` |
| `groups/wits_tariff_measures_full.csv` | 2459365 | `d14f583c8c45ea4d6b3cdbe921353dd92f911756b3f4a47e88a08930be39a6d2` |
| `trains_mfn_ave_2023_2024.zip` | 2929448 | `d6f6a6bff5be1f0e78ec14de93e33f460c6836be80e26fbcfa678b4af96b57a8` |
| `trains_pref_ave_2023_2024.zip` | 9122704 | `1bc159e696cbeceef966ca748816b9ec2f5cce1c6b4341f44cee829687f78a18` |
