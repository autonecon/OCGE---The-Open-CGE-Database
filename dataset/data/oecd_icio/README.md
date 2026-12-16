# OECD Inter-Country Input-Output tables, 2026 edition (2024 table) and 2025 edition (2017 and 2022 tables), SML

- **Folder:** `data/oecd_icio/`
- **Source page:** [https://www.oecd.org/en/data/datasets/inter-country-input-output-tables.html](https://www.oecd.org/en/data/datasets/inter-country-input-output-tables.html)
- **Download URL / API:** https://www.oecd.org/en/data/datasets/inter-country-input-output-tables.html ; zip https://webfs-sti.oecd.org/files/STI-PIE/ICIO/2025/2016-2022_SML.zip
- **Version:** ICIO 2026 edition, 2024 table (in `ed2026/`, read at base year 2024); ICIO 2025 edition, 2017 and 2022 tables (read at base year 2022)
- **Download date / origin:** 2022_SML.csv/2017_SML.csv copied 2026-10-20 from an earlier build of this data base (downloaded from the OECD source page); docs downloaded 2026-10-20; 2026 edition downloaded 30 Nov 2026 (see `ed2026/README.md`)
- **Licence:** OECD terms; default data licence CC BY 4.0 since 1 July 2024
- **Coverage (2022 or year-rule fallback):** 76 economies + ROW = 79 of our regions; not IRN IRQ QAT KWT OMN BHR DZA LBY VEN
- **Units:** USD million, current
- **Valuation basis / concept:** basic prices; re-exports/re-imports removed; trade first balanced at FOB (ICIO 2023 methods paper pp.16-17, docs/)
- **How it is used (PLAN.md stage):** Stage (b1) governing I-O and trade for ICIO pairs. Scripted zip downloads are blocked by the site (Cloudflare 403); use a browser.

## Files

| File | Bytes | SHA-256 |
|---|---|---|
| `oecd_icio/2017_SML.csv` | 87,436,592 | `692615204a6956fdfcfb7902817dfe6dc2c7d973fcf93eea87bf68e97add4c8a` |
| `oecd_icio/2022_SML.csv` | 90,116,498 | `c27bf2ab425692b376965b90d12b73b34bd87047894cd0b1bcabdd8a8416b5cc` |
| `oecd_icio/PROVENANCE_ICIO2025.txt` | 547 | `86506519111e41348f80ac79ac57f51dcdf261b99971212d0a1a80612f2f36d9` |
| `oecd_icio/docs/ICIO2023_development_5a5d0665-en.pdf` | 2,079,819 | `59b50b100bfbbc10ed8ca0bd8c781261ef090a650ccdc1d6f05da82c9d204ccf` |
| `oecd_icio/docs/ICIO2025_annex_iioa_5640.pdf` | 1,513,764 | `e8b784acb3726c083ed7e6215dd53307f84926bc33aeedcfe104f7cca88ca0a5` |
| `oecd_icio/docs/ICIO2025_iioa_paper_5640.pdf` | 46,712 | `20e257e179efb42013bb75e75fa49c82fe7b3a24b8b7d25d167ba586bca1db8a` |
| `oecd_icio/docs/i23.txt` | 225,114 | `aef2ef74b50a5efdbe52526e99a7c3adf7d44d68dc54f58511a0489dad86a5a4` |
| `oecd_icio/docs/i25.txt` | 82,448 | `0882f8027b9eb3b06d249e1c386328e42036806ab96ee3fa0f7c2ddfedcd8178` |

Per-file URLs are in `data/MANIFEST.csv`.
