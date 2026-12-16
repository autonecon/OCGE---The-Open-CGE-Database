# US Census imports/hs extracts, CY2024

`fetch_census_year.py 2024` (fetched 30 Nov 2026; CENSUS_API_KEY from the environment, never stored):
- `imports_hs_hs6_charges_2024.json`: 5,493 HS6 rows (world totals, value and charges by mode). Done.
- `imports_hs_hs2_cty_charges_2024.json`: 13,172 rows (2022: 13,315), same columns as 2022. The single all-chapter query
  times out (HTTP 524), so `fetch_hs2_cty_by_chapter.py 2024` makes one call per HS2 chapter and joins them (the API's
  extra predicate column is dropped). Uses CENSUS_API_KEY from the environment; no key is stored.
US government work, public domain.
