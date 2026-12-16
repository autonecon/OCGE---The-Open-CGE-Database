# WTO AG-IMS tariff-rate quotas: Table MA:2 (imports under TRQs, fill), latest up to 2024

- **Page:** WTO AG-IMS > Tariff and Other Quotas, https://agims.wto.org/en/TariffandOtherQuotas/TRQSearchResults. Keyless public search > View Results > Export to Excel (`ExportToExcelReport?Length=20`), run by `fetch_agims_trq.py`.
- **Downloaded:** 2026-12-03 12:58 UTC+7. Notification PDFs: 2026-12-03 12:59 UTC+7.
- **Licence:** WTO AG-IMS public data (data.wto.org lists AG-IMS datasets as CC BY 4.0). WTO documents are public (derestricted).
- **Raw export, saved unchanged:** `agims_trq_ma1_ma2_all_members_all_years.xls`.
  - 26,492 rows, 39 notifying members, implementation years 1995–2026.
  - The export **ignored the report type and the member filter**: MA1 and MA2 returned the same rows. So this is the combined MA:1 (allocation) plus MA:2 (imports) table.
  - Check the doc symbol against the PDF to tell the two apart. For example, G/AG/N/JPN/290 is MA:1 for FY2024/25 and G/AG/N/JPN/305 is MA:2 for FY2024/25.
- **2024 Table MA:2 notifications:** all six requested members have one. Each PDF comes from `https://docs.wto.org/dol2fe/Pages/SS/directdoc.aspx?filename=q:/G/AG/N<MEM><NO>.pdf` and was saved unchanged.

| Member | 2024 MA:2 doc | Period | Circulated | Rows in AG-IMS (2024, this doc) | Rows with notified imports | File |
|---|---|---|---|---|---|---|
| Canada | G/AG/N/CAN/176 | CY2024, MY/QY 2023/24 | 9 Jul 2025 | 21 | 20 | `G_AG_N_CAN_176.pdf` |
| Switzerland (+ Liechtenstein) | G/AG/N/CHE/136 | CY2024 | 25 Aug 2025 | 26 | 26 | `G_AG_N_CHE_136.pdf` |
| Norway | G/AG/N/NOR/139 | CY2024 | 19 Dec 2025 | 246 | 18 | `G_AG_N_NOR_139.pdf` |
| Japan | G/AG/N/JPN/305 | FY2024/25 (1 Apr 2024–31 Mar 2025) | 3 Jul 2025 | 20 | 18 | `G_AG_N_JPN_305.pdf` |
| Israel | G/AG/N/ISR/98 | CY2024 | 18 Jun 2025 | 10 | 8 | `G_AG_N_ISR_98.pdf` |
| China | G/AG/N/CHN/78 | CY2024 | 20 Aug 2025 | 7 | 7 | `G_AG_N_CHN_78.pdf` |

- **Later filings (not needed for 2024, but already in the export):**
  - Imports for implementation year 2025: Canada G/AG/N/CAN/186, Switzerland G/AG/N/CHE/142, Japan G/AG/N/JPN/317 (FY2025/26), China G/AG/N/CHN/79.
  - Israel 2025 (G/AG/N/ISR/109) has no import quantities in AG-IMS.
  - Norway has nothing after 2024.
- **Norway:** 246 rows for 2024, but only 18 carry import quantities. The PDF (p. 1) says only quotas whose in-quota tariff is below the bound MFN tariff are notified. The other rows are tariff-only quotas.
- **`DERIVED_ma2_fill_rates_2024_CAN_CHE_NOR_JPN_ISR_CHN.csv`** (built by `build_derived_fill_2024.py`): the rows of the six 2024 MA:2 docs, with `fill_rate = Notified Import Qty / Final Qty`, uncapped. **Caveat:** the notified fill-rate column is capped at 100% in some notifications (Israel p. 3: "fill rates are capped at 100%"), so uncapped ratios above 1 (for example Israel ISRQ002, 4,174 t against 1,200 t) mean in-quota imports exceeded the quota.
- Median uncapped ratio by member: CAN 0.82, CHE 1.11, NOR 0.565, JPN 0.453, ISR 4.51, CHN 1.00. These are simple medians across TRQ lines in mixed units, for orientation only.
- **Coverage across all members:** 28 of the 39 members have rows for 2024. These are MA:1 and/or MA:2 rows, not separated.

| File | Bytes | SHA-256 |
|---|---|---|
| `DERIVED_ma2_fill_rates_2024_CAN_CHE_NOR_JPN_ISR_CHN.csv` | 67534 | `4dd1d2ca9bd1efecbd8186415e8c3eecc489a154994ad6cd606dddb4303b1edf` |
| `G_AG_N_CAN_176.pdf` | 498098 | `076a30b87cd9a62a7e810070c9429972b9112764768672b09ef13556366b30b6` |
| `G_AG_N_CHE_136.pdf` | 558354 | `0800a18f86aadc15827ab133716dcddc9c71cc087ae0675353d1427e09969698` |
| `G_AG_N_CHN_78.pdf` | 485787 | `d16118ff9a3383f3a5db9dca7beaecdccf970a67d86f0e75815f82ef9a4a203c` |
| `G_AG_N_ISR_98.pdf` | 486820 | `599d511b7f0cad2412c4e941ccd2a5cd4c5cf26a5713986148a1462696d8b5a3` |
| `G_AG_N_JPN_305.pdf` | 496216 | `750501294f5905363b302ad7c6949ceb85cd8a208aed83c2285c76a7005ffaa1` |
| `G_AG_N_NOR_139.pdf` | 71551 | `600eed751a8a516a809c385c3dddb1ce76c8d8859520a3a9a3436d5b75ad44d3` |
| `agims_trq_ma1_ma2_all_members_all_years.xls` | 14884352 | `184e082398776bcaa7d93edff2ba78feb1a8953b4f5593168a985dcf83da4493` |
| `build_derived_fill_2024.py` | 1774 | `ff9a5952887fbfcefdb6e8b07dfa772f4e9db407bf99eae656b8f6b42a2b1db3` |
| `fetch_agims_trq.py` | 2112 | `5482a2eead028df73183ba435277c8fa92cf7b1afeedb39a77d80d6bf57e7ed0` |
