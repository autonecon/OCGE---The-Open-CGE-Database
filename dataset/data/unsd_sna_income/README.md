# UN SNA official country data: compensation of employees, operating surplus and mixed income (total economy), 2019-2022

Used by S12 (v6.1, choice `donor_own_total`): a single-economy region whose labour/capital split comes from a donor keeps the
donor's sector pattern, scaled so its D1 share of D1 + B2g + B3g equals the economy's own total.

- Source: UNdata, National Accounts Official Country Data (UNSD), Table 4.1 "Total economy (S.1)", generation of income
  account, uses (group 401), else Table 2.3 "Output, gross value added and fixed assets by industries at current prices",
  total economy (group 203). As reported to UNSD by each national statistical office.
- Rows: every economy with a donor split in the v6 release (107 single-economy regions), years 2022, else 2021, 2020, 2019;
  each page's URL is in the `url` column. 45 economies have a usable total (D1 with B2g); the rest publish neither table.
- Fetch: `fetch_undata_sna.sh ISO3 M49 GROUP YEAR` per page, then `python3 parse_undata_sna.py <dir>`; fetched 2026-11-06.
- Columns: iso3, m49, year, table, series, sna (1993 or 2008), currency, b1g, d1, d2_d3, b2g, b3g, b2g_b3g (national
  currency), url. b1g is GDP in Table 4.1 (resources side) and gross value added at basic prices in Table 2.3; d2_d3 is
  taxes less subsidies on production and imports. S12 checks that B1g - D1 - B2g - B3g lies within -1% to 25% of B1g
  (check S12-Hdonorsna). A blank b3g means the country books mixed income inside B2g, and S12 then takes B2g alone.
- Macao (MAC) uses 2022, when casino income was still depressed by the pandemic, so its own D1 share of D1 + B2g (0.65)
  sits well above the PWT and ILO shares (0.38 and 0.36 on the model's basis). It is kept as
  published, with no exception, because it is Macao's own account for the release year.
- Iraq (IRQ) publishes no B3g and no D2-D3, and B1g - D1 - B2g is exactly zero, so B2g looks like a residual that holds
  any mixed income. Its D1 share (0.21) cannot be checked against the income identity; it is used as published.
- Licence: UNdata terms of use (free use with attribution to the United Nations Statistics Division).
- Citation: United Nations Statistics Division (2026) *National Accounts Official Country Data*, Tables 2.3 and 4.1. Available at: https://data.un.org/Data.aspx?d=SNA (accessed 6 November 2026).
