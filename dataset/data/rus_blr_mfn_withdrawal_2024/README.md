# MFN withdrawn from Russia and Belarus: statutory tariffs in force in 2024

not shipped is not needed here (official texts only), but the derived table is built from BACI and is not shipped (it is rebuilt from BACI by the stage).

S10 choice `tariff_rus_blr_mfn_withdrawal_2024` (decided 6 Dec 2026 04:59 UTC: "for 2024, we would want that baseline").
Retrieved 6 Dec 2026.

| Importer | Partners | Measure in force all of 2024 | Raw file | URL |
|---|---|---|---|---|
| USA | RUS, BLR | Column 2 rates (Suspending Normal Trade Relations with Russia and Belarus Act, Public Law 117-110, 8 Apr 2022) | raw/PLAW-117publ110.pdf; rates from usitc_hts_2024 | https://www.congress.gov/117/plaws/publ110/PLAW-117publ110.pdf |
| CAN | RUS, BLR | General Tariff, 35% on virtually all goods; cobalt-60 exempt (MFN Tariff Withdrawal Order (2022-2), SOR/2022-209) | raw/SOR-2022-209.pdf | https://laws-lois.justice.gc.ca/PDF/SOR-2022-209.pdf |
| JPN | RUS | WTO tariff benefits withdrawn from 21 Apr 2022, extended each year (2025 extension outline; MOF notice of the 2026 extension) | raw/customs_japan_2025seirei138_youkou.pdf, raw/mof_japan_customs_tariff_sonota_index.html, raw/jpn_tariff_2024_04_01/*.htm.gz | https://www.customs.go.jp/kaisei/seirei/2025seirei138/youkou.pdf ; https://www.mof.go.jp/policy/customs_tariff/trade/plan/sonota/index.html ; https://www.customs.go.jp/english/tariff/2024_04_01/data/e_NN.htm |
| AUS | RUS, BLR | Additional duty 35% of customs value from 25 Apr 2022, extended to 24 Oct 2025 | raw/abf_acn_2023-42.pdf | https://www.abf.gov.au/help-and-support-subsite/CustomsNotices/2023-42.pdf |
| NZL | RUS | 35% tariff on goods of Russian origin from 25 Apr 2022 (Russia Sanctions Amendment Regulations (No 2) 2022, LI 2022/114); still in force per MFAT guidance note of 7 Aug 2026 | raw/nzl_mfat_russia_sanctions_trade_measures_2026-08-07.pdf | https://www.mfat.govt.nz/assets/Countries-and-Regions/Europe/Ukraine/Russia-Sanctions-Guidance-note-Trade-Measures-7-August-2026.pdf |
| GBR | RUS, BLR | Additional duty 35 points, product list Tables 1-3 (2022), 5 (4 Dec 2023) and the 35-point line of Table 4 (sunflower-seed oil, 1 Jan 2023) | raw/uk-product-list-...odt, raw/govuk_additional_duties_russia_belarus.html | https://www.gov.uk/guidance/additional-duties-on-goods-originating-in-russia-and-belarus |

Not booked: EU duties on Russian and Belarusian cereals (from 1 Jul 2024, not the whole year); UK Table 4's two 6-point end-use lines (urea, titanium tubes) and Table 6 (from 18 Jul 2025); New Zealand's import bans of 4 Nov 2022 (luxury and energy goods; trade bans, not tariffs).

`rus_blr_rates_2024.csv` (built by `build_rus_blr_2024.py <dataset/data>`): one row per importer, exporter and HS6 that the pair traded in BACI 2022 or 2024.
- `delta` (USA, JPN): non-MFN rate minus MFN rate from the importer's own 2024 schedule, simple average over national lines; S10 adds it to the MFN it books. US specific rates per kg are converted at the BACI 2024 unit value of US imports of the HS6; lines in other units are left out of both averages.
- `delta` lines: US rows read the 8-digit legal line whether its rate sits on the 8- or 10-digit row; Japan's MFN is the lower of the temporary/general rate and the WTO rate (a bracketed WTO rate is bound above the applied rate); Japanese lines with a specific WTO rate are left out of both averages.
- `add` (AUS, NZL, GBR): points added to the MFN rate (the applied rate where there is no MFN). `replace` (CAN): S10 applies max(35, MFN), so no line falls. UK Table 3's 8-digit codes and the Table 4 sunflower line are booked on their whole HS6.
- hs6 `*`: the pair default for an HS6 that the table does not list (CAN replace 35, AUS and NZL add 35). Other pairs default to MFN. CAN 284440 (cobalt-60) is an explicit delta 0.
Size in the S10 2024 run (S10-Rrusblr, e9e01bf2): 9.46 bn of 2024 imports on these pairs; duty 0.314 bn at the statutory rates against 0.066 bn at MFN, so 0.248 bn added.
