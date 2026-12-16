# Lesotho — petroleum-products imports, 2022 and 2024

Fetched 2026-12-03 (UTC+7). The primary sources are from the Bureau of Statistics Lesotho (BOS). UN Comtrade is filed as a clearly labelled **secondary** cross-check: it carries Lesotho's own reported customs data (reporter 426), disseminated by UNSD.

## Pages
- BOS publications: https://www.bos.gov.ls/publications.htm (the old https://www.bos.gov.ls/Trade.htm now returns 404)
- Petroleum Fund publications: https://petroleum.org.ls/publications/. The Annual Reports for 2021-22 to 2024-25 were downloaded and searched, but they contain no import or sales volume tables (only narrative mentions), so they were not filed.

## Files (saved unchanged)
| File | File URL | Downloaded | Vintage / notes | Bytes | sha256 |
|---|---|---|---|---|---|
| `Foreign_Trade_Statistics_Report_2023.zip` | https://www.bos.gov.ls/Bos_Reports/Copy%20of%20Economics/Foreign_Trade_Statistics_Report_2023.zip | 2026-12-03 13:36 UTC+7 (direct) | BOS Foreign Trade Statistics Report 2023 (PDF inside dated 2024-04-19) | 501254 | `f5f70b4cf032ec27000a3ac4743bb84b308216678080801f053cc3e762e1ed37` |
| `Foreign_Trade_Statistics_Report_2024.zip` | https://www.bos.gov.ls/Bos_Reports/Copy%20of%20Economics/Foreign_Trade_Statistics_Report_2024.zip | 2026-12-03 13:36 UTC+7 (direct) | BOS Foreign Trade Statistics Report 2024 (PDF inside dated 2025-04-16) | 412284 | `0578db60d4818636657dafc1012a7d552ab60387516c51e89c9ee98b6a894ea0` |
| `Foreign_Trade_Statistics_Report_2025.zip` | https://www.bos.gov.ls/Bos_Reports/Copy%20of%20Economics/Foreign_Trade_Statistics_Report_2025.zip | 2026-12-03 13:36 UTC+7 (direct) | BOS Foreign Trade Statistics Report 2025 (PDF inside dated 2026-05-25) | 437169 | `751a3b2d25aaafb71c702ddb37e89d1358242f869ef31c45e5e8784fc546a827` |
| `2022_Energy_Report.pdf` | https://www.bos.gov.ls/Bos_Reports/Environment%20and%20Energy/2022_Energy_Report.pdf | 2026-12-03 13:37 UTC+7 (direct) | BOS 2022 Energy Report (PDF created 2023-05-10); NOT linked on publications.htm, found at this URL on the BOS server (identical sha to the PDF inside 2022_Energy_Report.zip at the same folder) | 795531 | `a5971be00cae31eed5b90a56421abe5499d6471921e8181a9af7d0db1612cd1b` |
| `2024_Energy_Report.zip` | https://www.bos.gov.ls/Bos_Reports/Environment%20and%20Energy/2024_Energy_Report.zip | 2026-12-03 13:36 UTC+7 (direct) | BOS 2024 Energy Report (PDF inside dated 2025-06-19) | 714927 | `be9de5b764db45d38046852347a54f83ff08ab2a51611d2ac1f26bea75707808` |
| `UNCOMTRADE_LSO_M_2022_HS2710_2711.json` | https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=426&period=2022&partnerCode=0&cmdCode=2710,2711,271012,271019,271119,271111,271112,271113,271114,271121,271129&flowCode=M&includeDesc=true | 2026-12-03 13:39 UTC+7 (direct) | SECONDARY: UN Comtrade public preview API, reporter Lesotho (426), imports from World; raw JSON as returned | 11630 | `afcf39ff9d72464bd7555447a5939e64c7f4d68372b8e641f968a73089deca35` |
| `UNCOMTRADE_LSO_M_2024_HS2710_2711.json` | https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode=426&period=2024&partnerCode=0&cmdCode=2710,2711,271012,271019,271119,271111,271112,271113,271114,271121,271129&flowCode=M&includeDesc=true | 2026-12-03 13:39 UTC+7 (direct) | SECONDARY: UN Comtrade public preview API, reporter Lesotho (426) | 11620 | `3a7efc3a36c3e415bda732e351ceab36df0cc0b21ff71c08a28af382acd989e0` |

## A. Value — BOS Foreign Trade Statistics, Table 1 "Distribution of Imports ('Million Maloti) by SITC Categories" (imports valued CIF)
| Item | 2022 | 2024 | Unit | Source |
|---|---|---|---|---|
| SITC 3 "Mineral fuels, lubricants and related materials" | **5,025.1** (2023 & 2024 reports); 5,025 (2025 report) | **5,065.88** (2024 report); 5,066 (2025 report) | million maloti (LSL), CIF | 2024 report PDF p.9 (printed p.4); same table in 2023 and 2025 reports, PDF p.9 |
| HS-group "Mineral fuels and mineral oils" share of total imports (2024) | not verified | 15.0 % of total imports; total imports 2024 = 33,970.40 million maloti (Table 1 Total row, PDF p.9) | % | 2024 report, Figure 3, printed p.5 |

Caveat: SITC 3 includes electricity (SITC 351) and coal, not only petroleum products. BOS does not publish a petroleum-only value or a by-product value split (not verified).

## B. Volumes — BOS Energy Reports (data supplied by Petroleum Fund / Dept of Energy / LPG companies / aviation operators)
| Product | 2022 | 2024 | Unit | Source |
|---|---|---|---|---|
| ULP 93 (petrol) | 42.82 | Jan–Jun only: 14,390.69 kl (DERIVED sum) | 2022 Ml; 2024 kl | 2022 report Table 8, PDF p.21; 2024 report Fig 10, PDF p.17 |
| ULP 95 (petrol) | 77.77 | Jan–Jun: 44,680.36 kl (DERIVED) | Ml / kl | same |
| Diesel 50ppm | 120.59 | Jan–Jun: 61,703.96 kl (DERIVED) | Ml / kl | same |
| Illuminating paraffin (IP) | 118.38 | Jan–Jun: 10,291.93 kl (DERIVED) | Ml / kl | same |
| Jet A-1 | 837,102 | 159,873 | litres | 2022 report Fig 10/text PDF p.21–22; 2024 report Fig 12/text PDF p.18 |
| Avgas | 57,610 | 50,000 | litres | same |
| LPG | 9,847.31 | 7,161 (DERIVED sum of 12 monthly chart labels) | tonnes | 2022 report Fig 11, PDF p.23; 2024 report Fig 11, PDF p.17 |

**Road-fuel volumes for full-year 2024 are not verified.** The 2024 Energy Report publishes only January–June (Figure 10), and no 2025 Energy Report exists on the BOS server (`2025_Energy_Report.zip` returns 404).

Data-quality flags in the 2022 report:
- (a) June and July 2022 rows of Table 8 are identical for all four products (2.94 / 5.59 / 8.53 / 9.26 Ml).
- (b) The summary (PDF p.24) says "LPG imports were 9,847.31 litres", while Figure 11 and its text say tonnes.
- (c) IP is 118.38 Ml in 2022 but only 10.29 Ml (10,291.93 kl) in Jan–Jun 2024. This break is not explained in either report.
- (d) The 2022 Energy Report PDF is not linked on publications.htm. It was found at the BOS URL above (the 2023 Energy Report zip also exists, unlinked; it was not needed and not filed).

## C. SECONDARY cross-check — UN Comtrade (Lesotho-reported imports, partner World, CIF USD, net kg)
| HS | 2022 value (USD) | 2022 net kg | 2024 value (USD) | 2024 net kg |
|---|---|---|---|---|
| 2710 petroleum oils (not crude) | 233,439,587.53 | 217,460,731.59 | 203,117,664.34 | 253,338,931.73 |
| 2711 petroleum gases | 16,184,045.98 | 14,198,400.01 | 13,993,514.06 | 11,481,624.98 |

2022 is HS2017 (H5) and 2024 is HS2022 (H6). Lesotho books almost all 2710 under 271012 "light oils" (which would include diesel/paraffin misclassification; not verified) and most LPG under 271111 "liquefied natural gas". The figures are reported as printed. Full detail is in `DERIVED_uncomtrade_lso_imports_hs2710_2711_2022_2024.csv`.

SACU/SARS partner data was not fetched. Lesotho's own BOS data plus its Comtrade reporting covered value and volume.
