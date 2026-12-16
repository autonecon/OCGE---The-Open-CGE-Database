# UN Comtrade data availability (reporters), HS, annual, 2021-2024

Fetched 2 Dec 2026 from the public endpoint `https://comtradeapi.un.org/public/v1/getDA/C/A/HS?period=<year>` (no key).
Each file lists the reporters with annual HS data for that year, with `firstReleased`.

Used by S07 (data-2024 step 9b, review A3): at non-2022 base years, a country pair absent from BACI is filled from an
earlier BACI year only if neither partner is a base-year reporter released before 2026-01-01 (BACI V202601 cut-off,
an assumption). Counts: 2021 172, 2022 170, 2023 169, 2024 150 reporters (2024 list includes later releases).
