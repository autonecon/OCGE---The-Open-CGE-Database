# Senegal national accounts, base 2021 (ANSD)

- **Publisher:** Agence Nationale de la Statistique et de la Démographie (ANSD), https://www.ansd.sn
- **Files** (downloaded by the independent review on 30 Nov 2026). The reviewer fetched them with TLS verification off; our container could not reach ansd.sn with verification either. The figures were cross-checked across three ANSD files, and the 2021 figure matches our earlier independent check.
  - `Tableaux-publication_30_06_2026_Base2021_cor.xlsx`: https://www.ansd.sn/sites/default/files/2026-08/Tableaux-publication_30_06_2026_Base2021_cor.xlsx (ANSD tables for *Comptes nationaux semi-définitifs 2024 et définitifs 2023*, base 2021).
  - `Note-analyse_CN_SEMI_VF_30_06_2026.pdf`: https://www.ansd.sn/sites/default/files/2026-06/Note-analyse_CN%20SEMI_VF_30_06_2026.pdf (June 2026; Tableau 4 p.9: nominal GDP 17,316 / 19,197 / 21,295 / 22,746 bn FCFA for 2021-2024).
  - `Note-synthetique-resultats-comptes-nationaux-renoves-base2021.pdf`: https://www.ansd.sn/sites/default/files/2025-11/Note-synthetique-resultats-comptes-nationaux-renoves-base2021.pdf (November 2025 rebasing note: 2021 GDP 17,316 bn FCFA against 15,261 bn on base 2014, +13.5%).
- **`sen_base2021_gdp_expenditure_2021_2024.csv`** (ours, from the xlsx, in FCFA):
  - GDP: sheet "Les trois approches du PIB", row 5.
  - General government consumption: sheet "Ressources et emplois de B&S", row 11.
  - GFCF: sheet "Agrégats", row 6.
  - The row labelled "Household final consumption expenditure" is total final consumption (Agrégats row 5) less government consumption. So it is households plus NPISH, which is the same coverage as WDI's household consumption.
  - The labels follow the UN SNA table 1.1 extract format that `s02_capital/gdp_official.py` reads.
- **Use:** S02 base 2024, `config/s02/gdp_official_rate_2024.csv`, at the WDI 2024 official rate (PA.NUS.FCRF 606.345 FCFA per USD). ANSD's own table uses 585.0.
