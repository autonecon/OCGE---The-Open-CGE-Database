# eurostat_naio_product_taxes: taxes less subsidies on products by CPA product (for S10)

- **Source:** Eurostat, supply table at basic prices including a transformation into purchasers' prices (`naio_10_cp15`), row `ind_impv = D21X31` (taxes less subsidies on products), every CPA product (`prd_amo`), million EUR, every reporting country, 2015-2022. Keyless SDMX 2.1.
- **Fetched:** 2026-10-25 (UTC+7) by `fetch_naio_10_cp15_d21x31.sh` (the exact query is in the script). The dataset's last update stamp in the file is 2026-10-21.
- **Licence:** Eurostat reuse policy (CC BY 4.0). Redistributable with attribution.
- **Coverage:** 2022 tables for the EU-27, Norway, Albania, Serbia and North Macedonia (Kosovo to 2019 only, not used).
- **Not used:** `naio_10_cp1630` (taxes less subsidies by product and user) is confidential for Germany, so the stage uses the supply-table product totals, which every country publishes.
- **Use:** S10 `product_tax_pattern` (QA round 2 P1): the product control of the non-energy product taxes. S13 RASes the column TLS layers towards these shares on the non-energy rows (GTAP 12 ch.8, national I-O valuation layers). The energy products (B05, B06, C19, D) are left out because S13 holds the energy excise on those rows.

| File | Bytes | SHA-256 |
|---|---|---|
| `eurostat_naio_product_taxes/fetch_naio_10_cp15_d21x31.sh` | 610 | `0fae9c5702f043504998b1d336a14a7782951af4b5f4514377a7d87caa9e5e8f` |
| `eurostat_naio_product_taxes/naio_10_cp15_d21x31_2015_2022.csv` | 1929648 | `13df0319706c20f04f79910d0cb6769c6937621b8e02956dedafb16f183a917a` |

## Bases for product-tax rates (fetched 2026-12-08 01:45 UTC+7, fetch_naio_bases_2022_2024.sh)

Deep QA bug 1: Eurostat naio_10_cp15 TS_BP (total supply at basic prices by CPA product), naio_10_cp1610 P6 (exports at basic prices) and P3_S14 (household final consumption at basic prices), million EUR, 2022-2024. Domestic use at basic prices = TS_BP - P6; the product-tax rate = D21X31 / that base.

| File | Bytes | SHA-256 |
|---|---|---|
| `naio_10_cp15_ts_bp_2022_2024.csv` | 406228 | `42eb2793a68c4be68583b5f880c04c8fe427074f46c8ab45014281e117be0c08` |
| `naio_10_cp1610_p6_2022_2024.csv` | 245771 | `cf9f94dc32997d790dee00d92adc8cd6215f8ac25175b8d76d7d18a842fd2196` |
| `naio_10_cp1610_p3_s14_2022_2024.csv` | 259128 | `d50538194ad94f4f67d34437c87dfd9a09a16d7f222deba568bedb37bf8ed2a2` |
| `fetch_naio_bases_2022_2024.sh` | 778 | `82aa042ba9b16084c151b4649c58aee6fd468bb81b63c4ecfb7f4b56efa03ea0` |

## Fallback bases (fetched 2026-12-08 UTC+7, fetch_naio_bases_fallback.sh)

`naio_10_cp1610` (use table at **basic** prices) P6 is published at the base year for 18 countries only. S13 (`ptax_source.eurostat_source_rates`, choice `non_energy_rates`) uses, per CPA product: the same-year cp1610 P6; else the export share P6 / TS_BP of the latest earlier cp1610 year (countries that send the table every 5 years, mostly 2020); else (Germany, confidential in every year) the `naio_10_cp16` P6 at **purchasers'** prices times the ratio of P6 at basic to P6 at purchasers' prices, pooled over the countries that publish both. Do not subtract cp16 P6 from TS_BP directly: it includes the export margins (for clothing it is 10-120% above P6 at basic prices).

| File | Bytes | SHA-256 |
|---|---|---|
| `naio_10_cp15_ts_bp_2015_2021.csv` | 1732312 | `14526f52684d33c07601753f8cf0d94d3b7ae1adb78da963338ff0161dbb94ce` |
| `naio_10_cp1610_p6_2015_2021.csv` | 1200122 | `5c1b088a5cb18eb1cf24effcab97b9289fb58ad7d80b65b9b978c277530529a1` |
| `naio_10_cp16_p6_2015_2024.csv` | 1896622 | `e827e01b2de5e30461ce184348faac9e8ef2c1e01335fc2fd936dcee97d38db4` |
| `fetch_naio_bases_fallback.sh` | 1270 | `8b9208df0ce20fef7ba1b9ccca9e5b6e5d03894fcbbef2e034d8a20469adad59` |
