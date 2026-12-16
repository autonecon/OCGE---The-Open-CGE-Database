# panama_tpa_2024: Panama's 2024 preferential rates on US goods (US-Panama TPA), for S10 at base year 2024

Same sources, parser and rules as `../panama_tpa_2022/` (see its README); the raw USTR, USDA and UNSD files are read from
`../panama_tpa_2022/raw/`, not copied. Built 6 Dec 2026 (UTC+7).

## What changes from 2022

- Calendar 2024 is **TPA year 13** (year one 2012, entry into force 31 Oct 2012, Annex 3.3 para 4; cuts on 1 January, para 5).
- `derive_panama_tpa_2024.py` computes each staging category's remaining share from its text (first year of a cut and the
  number of equal annual stages, Annex 3.3 para 1 and Panama General Notes para 3). The same function reproduces the
  2022 build's year-11 shares (asserted in the script). Rounding down to 0.1 point (para 3) as before.
- USDA FAS check against **'Rate Year 13'**: 1,419 of 1,419 comparable agricultural lines match (script stops on any mismatch).
- TRQs (Appendix I): year-13 in-quota quantities; paragraph 19 (dried kidney beans, category Q) is unlimited from year 12.
  `trq_quota_vs_baci_2024.csv` sets them against BACI 2024 US-to-Panama tonnage (the build's trq_fill_rule input).
- MFN column stays TRAINS Panama 2022 (reporter 591, H6): the WITS TRAINS 2023 bulk has no Panama file, so the 2024
  build applies that schedule to Panama.
- 86 HS6 codes change rate between year 11 and year 13; the simple mean in-quota TPA rate over all HS6 goes from 0.058 to 0.027 percent.

## Rebuild

```
python3 derive_panama_tpa_2024.py --trains-xml <trains_mfn_591_2022_reported.xml from ../trains_internal/trains_mfn_part3.tar.xz>
python3 checks_panama_tpa_2024.py --baci-csv ../baci/BACI_HS22_Y2024_V202601.csv --s10-duty <S10 2024 output>/duty_bilateral_s10.csv.gz
```
`duty_estimate_pan_usa_s10.csv` is report only (it scales an S10 2024 run's PAN<-USA duty).
