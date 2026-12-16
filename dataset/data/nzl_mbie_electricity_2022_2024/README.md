# New Zealand — electricity prices (MBIE), 2022 and 2024

Fetched 2026-12-03 (UTC+7). The MBIE HTML pages are behind an Incapsula bot check (returns a 212-byte JS stub both direct and via WARP), but the `/assets/` Excel files download directly.

## Pages
- Energy prices: https://www.mbie.govt.nz/building-and-energy/energy-and-natural-resources/energy-statistics-and-modelling/energy-statistics/energy-prices/ (Incapsula; not fetched)
- Electricity cost and price monitoring: …/energy-prices/electricity-cost-and-price-monitoring/ (Incapsula; not fetched)

## Files (saved unchanged)
| File | File URL | Downloaded | Vintage / notes | Bytes | sha256 |
|---|---|---|---|---|---|
| `energy-prices-june-2026.xlsx` | https://www.mbie.govt.nz/assets/Data-Files/Energy/nz-energy-quarterly-and-energy-in-nz/energy-prices-june-2026.xlsx | 2026-12-03 13:29 UTC+7 (direct; asset URL not behind Incapsula) | MBIE Energy Prices, June 2026 quarter release | 467454 | `b7a923e55e9150f9c0b1a97aa8db8c27fbf22434075e8bc60ae10fba2c488e1d` |
| `qrss-june-2026.xlsx` | https://www.mbie.govt.nz/assets/Data-Files/Energy/nz-energy-quarterly-and-energy-in-nz/qrss-june-2026.xlsx | 2026-12-03 13:29 UTC+7 (direct) | MBIE Sales-based electricity costs, "Introduction - Report for June 2026" | 128895 | `58b52012207010f733b57396434fe9fa66838f14c199114ad660e9bbb8affac8` |

Latest release check: `energy-prices-june-2026.xlsx` is the June 2026 quarter release. Probes for September 2026 names returned 404 before the Incapsula stub began answering, so no newer release is verified. QSDEP (Quarterly Survey of Domestic Electricity Prices) was **not used**.

## Findings — `energy-prices-june-2026.xlsx`, sheet `5 - Annual c per unit (nom.)`, "Electricity Costs (c/kWh)"
Column B "Includes GST?" is Y for residential and N for commercial and industrial.

| Sector | Period basis | 2022 | 2024 | Unit | Tax basis | Cells |
|---|---|---|---|---|---|---|
| Residential | March year (YE Mar) | 30.2200 | 33.0561 | NZ c/kWh | **incl. GST** | AX32 / AZ32 |
| Residential ex-GST | March year | 26.2783 (DERIVED, ÷1.15) | 28.7445 (DERIVED, ÷1.15) | NZ c/kWh | excl. GST | derived |
| Commercial | March year | 18.4956 | 21.3763 | NZ c/kWh | excl. GST | AX33 / AZ33 |
| Industrial | March year | 17.0934 | 17.8446 | NZ c/kWh | excl. GST | AX34 / AZ34 |
| Commercial | **Calendar year estimate** | **19.3307** | 22.9947 | NZ c/kWh | excl. GST | AY42 / BA42 |
| Industrial | Calendar year estimate | **15.9744** | 21.3342 | NZ c/kWh | excl. GST | AY43 / BA43 |

**The 19.33 check:** 19.33 c/kWh is the **commercial calendar-year 2022 estimate** (cell AY42), and 15.97 is industrial calendar 2022 (AY43), from this same workbook and release. The residential series in this release is published **only on a March-year basis and including GST**. There is no calendar-year residential row, so a "residential 2022 calendar" figure from the same table does not exist.

## Residential calendar-year figure (DERIVED, not an MBIE-published number)
From `qrss-june-2026.xlsx`, sheet `Quarterly Residential Elec Cost`: the sum over the 4 quarters ended Mar/Jun/Sep/Dec of "$ per household per quarter" (col B), divided by the sum of "kWh per household per quarter" (col C). Published values include GST; the ex-GST value is ÷1.15.

| Year | Cells | c/kWh incl. GST | c/kWh excl. GST (÷1.15) |
|---|---|---|---|
| 2022 | B48:C51 | 31.1938 | 27.1251 |
| 2024 | B56:C59 | 34.1339 | 29.6816 |

Caveat: this weighting uses per-household averages, so it is not identical to MBIE's sales-total method. For an official figure use the March-year series above. The workbook's annual sheet `Annual Residential Elec Cost` repeats the March-year residential values (B30 = 30.2200 for 2022, B32 = 33.0561 for 2024).

`DERIVED_nzl_electricity_prices_2022_2024.csv` holds all of the above.
