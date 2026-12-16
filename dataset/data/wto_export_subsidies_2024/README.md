# WTO AG-IMS export-subsidy notifications: re-fetch for latest at or before 2024

- **Page:** WTO AG-IMS > Export Subsidies, https://agims.wto.org/en/ExportSubsidies/SearchResults. Keyless public search > View Results > Export to Excel, run by `fetch_agims_export_subsidies_2024.py`.
  - All 165 members, all products, all implementation years 1995–2026.
  - Each table in its own session. The October script's 2015–2024 year filter returned an empty ES:2 file when re-run on 2026-12-03, so every year was requested instead.
- **Downloaded:** 2026-12-03 12:56–12:57 UTC+7.
- **Licence:** CC BY 4.0 (data.wto.org dataset page `expsub`).
- **Raw files (unchanged):**
  - `agims_es1_members_rc_all_years.xls`: Table ES:1, members with reduction commitments. 748 rows, years 2015–2024. **Byte-identical** to `dataset/data/wto_export_subsidies/agims_es1_members_rc_2015_2024.xls` (sha256 76ad93f3…), so AG-IMS holds no ES:1 data before 2015 or after 2024.
  - `agims_es2_developing_art94_all_years.xls`: Supporting Table ES:2, developing members under Art. 9.4. 571 rows, years 1995–2023. Its 150 rows for 2015 onward are exactly the 150 rows of the October file, with no new or changed product line.
  - `agims_es2_significant_exporters_all_years.xls`: Supporting Table ES:2 for significant exporters (total export quantities, not subsidies). 10,474 rows, years 1995–2025. Context only.
- **New 2024 export-subsidy filings compared with the October files: none.**
  - The only 2024 ES:1 notification is Canada's G/AG/N/CAN/177 (zero outlays). It was already in the October ES:1 file.
  - No member has an ES:2 (Art. 9.4) year after 2023.
  - Members whose latest year moved up against the 2022 table, because the year cap rose from 2022 to 2024:
    - Brazil 2022 → 2023 (G/AG/N/BRA/80, zero).
    - Canada 2022 → 2024 (G/AG/N/CAN/177, zero).
    - Korea 2022 → 2023 (G/AG/N/KOR/100, ES:2, **KRW 31.79 bn**).
- **`DERIVED_export_subsidies_latest_le2024.csv`** (built by `build_derived_le2024.py`): same schema and rules as `export_subsidies_latest_le2022.csv`, with `latest_year_le2024` replacing `latest_year_le2022`. It covers ES:1 plus ES:2 (Art. 9.4), years 2015–2024, each member's latest year at or before 2024. 16 members, 150 rows.
  - Positive outlays:

    | Member | Year | Table | Outlay |
    |---|---|---|---|
    | Korea | 2023 | ES:2 | KRW 31.79 bn |
    | Türkiye | 2022 | ES:1 | USD 1,563,641.4 |
    | Morocco | 2022 | ES:2 | MAD 336,079 thousand |
    | Mauritius | 2021 | ES:2 | MUR 191,378 |
    | Tunisia | 2019 | ES:2 | TND 15,820,930 |
    | Pakistan | 2017 | ES:2 | USD 338.6 m |

  - Zero in the latest year: Brazil 2023, Canada 2024, Iceland 2022, Norway 2022, EU 2019, US 2015, Australia, Israel and South Africa 2018, Uruguay 2016.
  - Members with only pre-2015 ES:2 rows are outside the 2015–2024 scope, as in the 2022 table: Sri Lanka and Thailand 1997, Barbados 2006, Mexico 2012, India 2013.
- AG-IMS can lag the WTO document system. A notification circulated but not yet loaded into AG-IMS would not appear here; docs.wto.org was not searched for ES:1/ES:2 2024.

| File | Bytes | SHA-256 |
|---|---|---|
| `DERIVED_export_subsidies_latest_le2024.csv` | 15315 | `5e809c1c214613cd89cd607201f0a29a7c8a32eb629159666aef3e053bc17c23` |
| `agims_es1_members_rc_all_years.xls` | 396288 | `76ad93f3287ab6ce5df33cde361c4bb8d8aff7be976dc0c5e2fdbb9c48819718` |
| `agims_es2_developing_art94_all_years.xls` | 256000 | `adc882c78bd1052ce8a5c3c5bfb95dca69702e5ea7fb5761de82b5bf8b66678c` |
| `agims_es2_significant_exporters_all_years.xls` | 4612608 | `a9c9098bd5710f23a1f02aeeeecbb70c7501b2bc0293184078c8970cade72e10` |
| `build_derived_le2024.py` | 1875 | `8a7027dfbdec0edc5e18ebb3ad05c8943e565ba772e60c598e3ba1349525de82` |
| `fetch_agims_export_subsidies_2024.py` | 2076 | `859198265955aa1ce7f131defa123113528072fe7843fbf45308ac44a243dfd6` |
