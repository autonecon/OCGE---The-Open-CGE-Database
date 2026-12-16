# export_duty_schedules_2024: 2024 export-duty regimes for RUS, IND and CHN (S10 at 2024)

Built 6 Dec 2026 from the files the independent review delivered (ANSWERS_DATA_s10_2024_export_duties_vat_2026-12-06.md,
branch) and the amending resolutions of Res. 1538 fetched here (raw/rus/alta_res_*).
Same method as `../export_duty_schedules_2022/` (GTAP 12 ch.17A eq. 17.30: ad valorem rate on FOB; specific and formula
duties over the exporter's BACI unit value; part-year duties time-weighted over 366 days).

| File | What |
|---|---|
| `export_duty_regimes_2024.csv` | One row per duty regime with legal basis, dates and URL. |
| `rus_res1538_monthly_2024.csv` | Russia's exchange-rate-linked duty (Res. 1538 of 21 Sep 2023): the rate of each 2024 MED notice (all 12 read in raw/rus: 5.5, 4.5, 5.5, 5.5, 5.5, 5.5, 4.5, 4.5, 4.5, 5.5, 7, 7; time-weighted 5.42%). |
| `rus_crude_export_duty_2024.csv`, `ind_saed_fuel_exports_2024.csv` | Zero in 2024 (Russian oil duty abolished by the tax manoeuvre; Indian fuel-export levy nil). Kept so the 2024 inputs mirror the 2022 ones. |
| `derive_export_duty_aves_2024.py` | Derives `derived_aves_2024.csv` (rules in its docstring). Run: `python3 -I derive_export_duty_aves_2024.py ../baci/BACI_HS22_Y2024_V202601.csv`. |
| `build_export_tax_rates_2024.py` | Writes `dataset/build/config/s10/export_tax_rates_2024.csv` from `derived_aves_2024.csv`. |
| `raw/` | Legal texts and notices (see ANSWERS_DATA and MANIFEST for URLs). |

**Checked against the primary texts (the build, 6 Dec 2026).**
- Res. 1538 monthly rates: all 12 MED notices read (copies on Consultant, Garant, Alta).
- Res. 1538 scope: paragraph 1 of the consolidated text (government.ru, as amended to 28 Nov 2024); paragraph 2 excludes goods rated in Res. 117 (grain), 546 (sunflower oil), 2068 (export tariff) and 532 (sunflower meal); paragraph 3 excludes Res. 276 goods (oil).
- Coal: Res. 553 of 27 Apr 2024 exempts 2701 except coking coal 2701 12 100 0 from 1 May to 31 Aug 2024; Res. 1405 of 19 Oct 2024 extends that to 30 Nov and the pig-iron exemption to 31 Dec; Res. 1656 of 28 Nov 2024 exempts all of 2701 from 1 to 31 Dec 2024. Pig iron 7201 10 and wire rod 7213 10: exempt 1 Jun to 31 Dec 2024 (paragraph 3 of the consolidated text).
- India rice and onions: notification texts 24, 43, 44 and 46 of 2024 read.
- Fertilisers 10%: MED notices for March to December 2024.

**Secondary or not re-read (flagged in derived_aves sources):**
- Sunflower oil monthly duty (0 in Jan to Oct, 2,891.1 RUB/t in Nov, 9,195.8 RUB/t in Dec) is from Interfax only.
- India molasses 50% (from 18 Jan 2024) and leather 40% to 20% (24 Jul 2024) are from WTO TPR WT/TPR/S/488 paras 3.113-3.114. The notification texts are not in raw/.
- India fuel-export levy nil throughout 2024: taken from the source review. Only the rescinding notification (2 Dec 2024) is in raw/.
- Russian soy, sunflower seed and metal-scrap rates are carried from the 2022 regime file. Their 2024 rows in Res. 2068 were not re-read.

**Grain:** the weekly MCX series is not available, so the Res. 117 damper is applied with the BACI 2024 FOB unit value as the indicative price, at the WDI 2024 rate. The duty uses the base price of each half-year. Result:
- wheat 19.3%, barley 17.2%, maize 13.5%;
- about 1.98 bn USD on BACI 2024 exports, including EAEU flows that S10 takes out of the base.

Against that, the agent quotes 2024 budget receipts from grain duties of 141.19 bn RUB (1.53 bn USD; Agroinvestor, secondary).

**Unit values:** only BACI rows with a quantity are used (the 2022 script also counts value on rows without a quantity; flagged for the 2022 reference year).

**Known limits:**
- **Not modelled for Res. 1538:**
  - in-year changes to the paragraph 1 list (the 28 Nov 2024 list is used);
  - tariff quotas (Res. 168 and 1024);
  - the 200-euro threshold;
  - brown coal 2702 below 63 USD/t;
  - Res. 1160 of 28 Aug 2024, which is classified.
- **Partial HS6:** exclusions at 8 or 10 digits are not taken out of their HS6. An HS6 with any line in the Res. 2068 tariff is left to that tariff, and is booked only where a 2024 row exists in export_duty_regimes_2024.csv.
- **EAEU:** S10 already takes EAEU routes out of the duty base for non-energy sectors (export_tax_union_exempt).
