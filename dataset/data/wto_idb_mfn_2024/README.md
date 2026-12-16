# D2 — WTO applied MFN tariffs, HS6 simple averages, 2024 (fallback 2023)

This folder also holds the **D2b reference-year files** (2023 for 15 importers, 2022 for 39 importers, plus a Uruguay check). See the D2b section below.

Source: WTO Tariff and Trade Data portal (TTD), Analytical Database (ADB) download "MFN applied duty", whose rows are labelled `WTO IDB` (plus `World Tariff Profiles` for three economies).

**Citation (as required in the WTO email):** World Trade Organization. WTO Tariff and Trade Data. Accessed on 03/12/2026. https://ttd.wto.org.
Use of the data is subject to the TTD terms of use (https://ttd.wto.org/download-static/terms-of-use) and the WTO data dissemination policy (Annex 4 of G/MA/367).

## Sources and endpoints
- Request form (browser, Cloudflare Turnstile; result delivered by email): https://ttd.wto.org/en/download/six-digit
- 2024 file (52 economies) link (valid 24 h from 03 Dec 2026 15:09 UTC+7): https://ttd.wto.org/downloads/dac06bf1-7212-4965-a45c-ee828adc407a
- 2023 file (VNM, VEN, CMR) link: https://ttd.wto.org/downloads/d578dbc8-cd1c-4655-8c51-97c072c100aa
- 2023 file (THA) link (valid 24 h from 03 Dec 2026 15:20 UTC+7): https://ttd.wto.org/downloads/d62ec8f4-463b-4a10-8121-87e2992771fc
- Availability page used to decide coverage (saved raw): https://ttd.wto.org/en/resources/data-availability/tariffs-and-import-notifications
- Earlier WITS Advanced Query cross-check (WTO-IDB data source, logged in): https://wits.worldbank.org/WITS/WITS/AdvanceQuery/TariffAndTradeAnalysis/AdvancedQueryDefinition.aspx

## Files (all raw files unchanged; the three TTD CSVs have only been renamed to avoid colons in git filenames)
| File | Original name | Obtained (UTC+7) | Bytes | sha256 |
|---|---|---|---|---|
| wto_ttd_adb_mfn_applied_2024.csv | adb_mfn_applied_duty_03_12_2026_09:09:28.csv (WTO email: 28.43 MB; the file is 29812240 bytes) | email 03 Dec 2026 15:09; downloaded 15:11 | 29812240 | b755e09512240c8d59983a9fa25ebda58aa78ac2b000b99c88bb4310b81b8a44 |
| wto_ttd_adb_mfn_applied_2023_VNM_VEN_CMR.csv | adb_mfn_applied_duty_03_12_2026_09:10:39.csv (WTO email: 1.71 MB) | email 03 Dec 2026 15:10; downloaded 15:11 | 1792982 | 92c1c18178906488564a50c65e7e38ae3cbd4921374c52e58cdb08a9be40a5c9 |
| wto_ttd_adb_mfn_applied_2023_THA.csv | adb_mfn_applied_duty_03_12_2026_09:20:08.csv (WTO email: 541.33 kB; the file is 554324 bytes) | email 03 Dec 2026 15:20; downloaded 15:21 | 554324 | f9f70e105d4c3130d3f00ad9ab29374c7b61267f6de1b23c23b3b7a181bca9d5 |
| ttd_data_availability_tariffs_and_import_notifications.html | page HTML | fetched 03 Dec 2026 13:30 | 3065030 | 59f6e948dc759495b48f902b885114bd4fc4d28d0918f1746e7cbfc8300652f0 |
| wits_idb_BRA_2324.zip | WITS job 3231932 (superseded by TTD 2024; kept as a cross-check, carries line counts) | 03 Dec 2026 13:36 | 108044 | 2f306e68c9a6ab6b466d30f02d819fc10acc860f5f9b58742be206f6f4a0b79b |
| wits_idb_TWN_2324.zip | WITS job 3231950 (superseded by TTD 2024; kept as a cross-check, carries line counts) | 03 Dec 2026 14:10 | 108809 | ecdf94976ebdb603474edf29e1b311a26c6be13a0603b7d7fa40b3974d48d1ab |
| DERIVED_ttd_idb_tariff_availability_2019_2026.csv | derived from the availability HTML (`bg-cyan-400` = final, `bg-cyan-200` = provisional) | — | 4583 | f89a389c7368655f2aca8a6587636ee99b3e2a089415a9821b8de4eb809c50e1 |
| DERIVED_idb_mfn_inventory_2024.csv | one row for each of the 72 requested importers, verified against the files above | — | 19144 | c2e7cd4518962ead0fbed1c3129f0c0296e595c25678c65e1e33312e3bbf0637 |

Vintage: tariff year 2024 (HS22 label) in the 2024 file; tariff year 2023 in the two 2023 files. All extracted from TTD on 03 Dec 2026.

## Coverage (verified in the CSVs)
2024 file: 291,852 rows, **52 economies**. 2023 files: 16,613 rows (VNM, VEN, CMR) plus 5,612 rows (THA).

**Priority A (57)**
- **fetched_2024: 38**
  - Of these, ARE, KWT and MOZ come from the "World Tariff Profiles" series, which TTD marks provisional for 2024.
  - The other 35 come from "WTO IDB".
- **fetched_2023: 3** — VNM, VEN and CMR. The WTO IDB / six-digit ADB has no 2024 data for them.
- **not_notified_2023_2024: 15**
  - RUS: latest year 2026; 2023 and 2024 are absent.
  - EGY 2019, PER 2022, DZA 2017, SRB 2010, KGZ 2020, BLR 2001, COD 2020, YEM 2016.
  - IRQ, UZB, IRN, LBY, LBN, BIH: no IDB tariff data at all.
- **not_in_ttd_six_digit_2023_2024: 1** — URY. The TTD availability matrix lists both 2023 and 2024 as final (and lists years through 2026), but a checked six-digit ADB request returns 0 rows for both years. No file could be obtained.

**Priority B (15)**
- **fetched_2024: 14** — USA, CHN, EU (one schedule, reporter U918), GBR, JPN, IND, KOR, MEX, CAN, CHE, TUR, MYS, AUS, IDN.
- **fetched_2023: 1** — THA (5,612 HS6 rows, HS22, all non-blank). The six-digit ADB has no 2024 rows for Thailand, even though the availability matrix lists 2024 as final.
- **not_notified: 0.**
- **Unexpected gaps remaining: 0**, other than the URY ADB discrepancy already counted under Priority A.

HKG, MAC and SGP were skipped by instruction. Trade remedies are out of scope.

## Caveat summary
- The values are TTD-published **simple averages of the ad valorem MFN rate across national lines within each HS6**. They are not national-line data, and the six-digit ADB file has no line counts, no weights, and no AVE or specific-duty flags.
- AVEs are **not** included. The TTD viewer states "Ad valorem equivalents (AVEs) are not included."
- **Blank vs 0 is clearly distinct.** A blank `value` means no rate was published for that HS6. A literal `0` is a published simple average of zero. There are no `0.0` variants, no whitespace-only cells, and no `NA`/`N/A` strings in any of the three CSVs. Counts: 2024 file 558 blanks and 81,630 zeros; VNM/VEN/CMR 2 blanks and 2,093 zeros; THA 0 blanks and 1,995 zeros. See KEY_EXCERPTS.md.
- The six-digit ADB file still cannot show, at the national-line level, how many lines sit under each HS6 or how many of those are per-unit duties with no AVE. A blank average cannot be split into "all lines missing" versus "only non-ad-valorem lines with no equivalent".


---

# D2b — reference years 2023 (15 importers) and 2022 (39 importers + URY check)

Same TTD Analytical Database (ADB) “MFN applied duty” product as D2, for the prior years used to measure how rates changed. **Citation:** World Trade Organization. WTO Tariff and Trade Data. Accessed on 03/12/2026. https://ttd.wto.org.

These six-digit simple averages are for year-to-year *changes*, not for the level of rates on quota or specific-duty products (the TTD six-digit file can understate those; for example Korea rice).

## Sources and endpoints
- Request form (browser, Cloudflare Turnstile; result delivered by email): https://ttd.wto.org/en/download/six-digit
- 2023 file (15 reference importers) link (valid 24 h from 03 Dec 2026 17:40 UTC+7): https://ttd.wto.org/downloads/70dc79a7-b31c-402a-ae4d-823edac553f1
- 2022 file (39 reference importers + URY check) link (valid 24 h from 03 Dec 2026 17:41 UTC+7): https://ttd.wto.org/downloads/185c9cad-3f60-4cd0-a172-a8911d109857
- Availability page (saved in this folder): https://ttd.wto.org/en/resources/data-availability/tariffs-and-import-notifications
- WITS Advanced Query, WTO-IDB source (logged-in attempt for Uruguay): https://wits.worldbank.org/WITS/WITS/AdvanceQuery/TariffAndTradeAnalysis/AdvancedQueryDefinition.aspx
- Full national-line (tariff-line) IDB download: https://ttd.wto.org — “For WTO Members and authorized international organizations only.” This was skipped, as specified in source request; the public six-digit ADB files are what is committed here.

## Files (raw CSVs unchanged except for portable filenames; colons removed)
| File | Original name | Obtained (UTC+7) | Bytes | sha256 |
|---|---|---|---|---|
| wto_ttd_adb_mfn_applied_2023_ref15.csv | adb_mfn_applied_duty_03_12_2026_11:40:16.csv (WTO email: 8.15 MB; the file is 8548332 bytes) | email 03 Dec 2026 17:40; downloaded 17:42 | 8548332 | a256cbd284ccb524936e440ad007e1c5307db74c250a50f8adf3ee9cb1536f75 |
| wto_ttd_adb_mfn_applied_2022_ref39.csv | adb_mfn_applied_duty_03_12_2026_11:41:44.csv (WTO email: 21.05 MB; the file is 22070409 bytes) | email 03 Dec 2026 17:41; downloaded 17:42 | 22070409 | b13fa5b738d72a0ef4bae2c1bf01445195c470db33d110a3db88a437885983d1 |
| DERIVED_idb_mfn_reference_years_inventory_2022_2023.csv | one row for each of the 15 + 39 importers and for URY, verified against the files above | — | 17943 | 4295eb5d9d52f806b8dec4f48f4b5c422b8a65cc9953750a99dcbc852eb67f9e |

No WITS Uruguay zip is included: the query did not complete (see below).

Vintage: tariff year 2023 (mostly HS22; Chinese Taipei HS17) and tariff year 2022 (HS22 or HS17 as notified / presented). Extracted from TTD on 03 Dec 2026.

## Coverage (verified in the CSVs)

**2023 reference importers (15 of 15 present).** 83,963 rows, all `source=WTO IDB`, partner World. No importer from the requested list is missing.
- Fetched, all HS22 except TWN: AUS, CAN, CHE, CHN, EUN (U918, one schedule), GBR, IDN, IND, JPN, KOR, MEX, MYS, TUR, USA — 5,612 or 5,613 HS6 rows each.
- Fetched, HS17: TWN (Chinese Taipei), 5,388 HS6 rows (5,387 non-blank).
- Blanks vs zeros: 150 blanks and 28,341 literal `0` values. The two encodings are distinct (no `0.0`, no whitespace, no `NA` strings). KOR and USA have zeros and no blanks.

**2022 reference importers (39 of 39 present).** 216,864 rows, all `source=WTO IDB`, partner World. No importer from the requested 39 is missing.
- HS22 (30 importers): 5,612 or 5,613 HS6 rows each — ALB, ARE, BOL, BRA, CHL, COL, CRI, DOM, GHA, GIN, GTM, HND, ISR, KHM, KWT, LBR, MAR, MMR, MNG, NGA, NIC, PAK, PAN, PRY, QAT, SAU, SEN, SLV, TGO, CMR.
- HS17 (9 importers): AGO 5,388; ARG 5,388; GEO 5,388; CIV 5,387; LAO 5,387; MOZ 5,387; PHL 5,387; VNM 5,388; VEN 5,387.
- Blanks vs zeros: 536 blanks and 47,186 literal `0` values, same distinct encodings as above.

**Uruguay (URY) — not in the six-digit ADB for 2022, 2023 or 2024.**
- The TTD availability matrix lists 2022 as provisional and 2023 and 2024 as final (and lists years through 2026, some provisional). Checked six-digit ADB requests returned 0 rows for 2024, 2023, and 2022. URY is absent from `wto_ttd_adb_mfn_applied_2022_ref39.csv`.
- **WITS WTO-IDB:** Uruguay is in the reporter list (code 858, “Uruguay -- URY”). The Advanced Query year picker does not publish a country-specific list of available years; it offers a continuous range from 1962 to 2026. A logged-in query `IDB_URY_222324` (qid 3010047) was submitted on 03 Dec 2026 at 17:42 UTC+7 for applied MFN, all HS6, years **2024, 2023 and 2022 only** (2025 and later were not requested). It stayed at “Query Waiting” (template −1) for more than five minutes — the same stalled WITS batch queue seen during D2. The query was then cancelled. No zip was downloaded, so WITS cannot confirm which of 2022–2024, if any, are actually in the WITS copy of IDB.

**National-line IDB files for 2024** were not downloaded. The TTD full tariff-line IDB download is restricted to WTO Members and authorized international organizations, so it was skipped as specified in source request.

Duty basis for every fetched D2b importer is `ad_valorem_only` (TTD: “Ad valorem equivalents (AVEs) are not included.”). The six-digit file has no line counts and no flag for per-unit duties without an AVE. A blank is a missing published average; a `0` is a published average of zero.
