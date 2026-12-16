# Statutory VAT rates

- **Folder:** `data/vat_statutory/`
- **Source page:** [https://www.oecd.org/en/topics/sub-issues/consumption-tax-trends.html](https://www.oecd.org/en/topics/sub-issues/consumption-tax-trends.html)
- **Download URL / API:** see PROVENANCE.txt
- **Version:**
- **Download date / origin:** copied 2026-10-20 from an earlier build, earlier-build/sources/vat
- **Licence:** OECD with attribution; EC public compilation
- **Coverage (2022 or year-rule fallback):** as file
- **Units:** percent
- **Valuation basis / concept:** statutory (not effective)
- **How it is used (PLAN.md stage):** Stage (f): distribute TLS across buyers only (concepts.md C21).

## Files

| File | Bytes | SHA-256 |
|---|---|---|
| `vat_statutory/PROVENANCE.txt` | 2,414 | `cd088d0c743c810c7196efada69b2fa2d49e97fdb4020ec706807ede695f8887` |
| `vat_statutory/vat_statutory.csv` | 120,393 | `d1d8de44da65bb28734e63f689babdd3265b249e6667d130dfe4f17d74d9d044` |

Per-file URLs are in `data/MANIFEST.csv`.

## 2024 (added 6 Dec 2026)

`vat_statutory_2024.csv` holds the 2017 and 2022 rows of `vat_statutory.csv` unchanged, plus 2024 rows, used at base year 2024. The 2024 rows come from OECD Consumption Tax Trends 2024 (raw_2024/), Annex Table 2.A.1 (standard rate on 1 January 2024) and Table 2.A.2 (reduced rates as of 1 January 2024).

Changes from 2022:
- Standard rates: Estonia 22, Switzerland 8.1, Türkiye 20.
- Czechia food 12 (rates consolidated).
- Switzerland food and water 2.6, and Türkiye basic food 1. These rows were absent at 2022, because the standard rate changed.

The EU standard rates agree with the EU TEDB response for 1 January 2024 (raw_2024/EU_TEDB_VAT_rates_2024-01-01.xml). China's rows are unchanged, because the VAT Law takes effect in 2026.
