# China export tariff tables 2022 and 2024 (official)

- `raw/chn_2022_tariff_plan_annex7_export_rates.pdf`: Shui Wei Hui [2021] No.18 (2022 tariff adjustment plan), Annex 7, export commodity rate table (出口商品税率表), gov.cn, https://www.gov.cn/zhengce/zhengceku/2021-12/15/5660939/files/7682f3b4dede434bb50d7f3a695d28f2.pdf
- `raw/chn_2024_tariff_plan_annex4_export_rates.pdf`: Customs Tariff Commission Announcement 2023 No.10 (2024 tariff adjustment plan), Annex 4, pp.253-256 of https://www.gov.cn/zhengce/zhengceku/202312/P020231221682762078375.pdf
- Saved during the source review on 6 Dec 2026 (evidence B4 and B5), copied unchanged.
- `build_chn_export_annex.py` parses both tables (106 and 107 rows), writes `extracted/` and `build/config/s10/export_tax_chn_annex_<year>.csv` (S10 choice `export_tax_chn_rates`). The rules are in its docstring.
- Open: China Customs 8-digit export values 2022 and 2024 for the listed lines (trade weights instead of simple means; the partial HS6 lines 030192, 282690, 410390, 750890).
