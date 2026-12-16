# census_imdb_2024: US Census imports, December 2024 IMDB file (CY2024), and its summaries

- **Source:** US Census Bureau, IMDB December 2024 file, https://www.census.gov/trade/downloads/2024/Merch/im_m/IMDB2412.ZIP (fetched 30 Nov 2026). Public download, no API key. US government work, public domain.
- **Files:** `IMDB2412.ZIP` (174.7 MB; committed as `.part00`/`.part01`, rebuilt by `reassemble_split_files.sh`), `agg.py` (the 2022 script with the output name changed), `fetch_imdb2412.sh`, `hs10_cty_rp_2024.csv`, `hs6_cty_rp_2024.csv` (same layout as 2022).
- **Totals 2024:** imports for consumption 3,248.68 bn USD customs value; calculated duty 76.631 bn USD; CIF 3,340.47 bn USD (2022: 3,223.68; 89.763; 3,352.88). The record layout is the same as for 2022 (same byte offsets; totals are plausible), not separately verified against the 2024 record layout document.
- **Use:** as in 2022, S10 US scrutiny, report only.
