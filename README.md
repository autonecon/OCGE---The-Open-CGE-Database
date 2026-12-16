# OCGE Data Base

**Release beta v0.7 (16 December 2026): reference years 2024 and 2022.** A Matra project.

The OCGE (Open CGE) Data Base is a global, balanced data base for computable general equilibrium (CGE) analysis: production, consumption, trade, taxes, factor incomes and energy in **167 regions and 51 sectors**, now for two reference years:

- **2024**, built on the 2024 table of the OECD Inter-Country Input-Output tables (2026 edition) with 2024 trade, national accounts, energy and tax data.
- **2022**, the 2022 reference year with every correction found since (built without national social accounting matrices; the 2022 build with them follows as v0.7.1).

It is built by the published method of the GTAP Data Base (GTAP 12 documentation chapters) from open, cited sources, and it is meant as a complement to GTAP. The files use the standard GTAP version 7 layout, so GTAP-style models can read them. They are tested with the GTAPv7 model in Julia (Ivanic 2025).

Not everything in the 2024 data base is measured in 2024. Trade flows, GDP and spending, energy, taxes and the documented 2024 tariff changes are; for most countries the input-output structure is an OECD projection from an older official table, tariffs are the 2023 schedules plus the 2024 changes, and capital stocks are rolled forward. Nothing after 2024 is in it. The documentation (Appendix O) and the release notes say what is and is not 2024 data.

Read the known issues in the release notes before you use the numbers. Results for regions graded data-weak should be shown only inside larger groups.

## Getting the data base

Download the data base from the **Releases** page (tag `v0.7-beta`), not from the git tree:

| File | What it is |
|---|---|
| `OCGE_v0.7-beta_2024.zip` | Reference year 2024 |
| `OCGE_v0.7-beta_2022.zip` | Reference year 2022 |
| `OCGE_documentation.pdf` | Full documentation: every stage, source, decision and known issue |

Each zip holds:

| File | What it is |
|---|---|
| `gsdfset.har`, `gsdfpar.har`, `gsdfdat.har` | The data base in GTAP v7 HAR format (sets, parameters, data) |
| `gtap_s15.jls.gz` | The same data as a gzipped Julia serialisation for GTAPv7-Julia |
| `cde_calibration_s15.csv.gz`, `cde_target_rows_s15.csv`, `parameters_by_sector_s15.csv` | Demand-system calibration and parameter tables |
| `household_crude_seed_s15.csv`, `household_zero_seed_s15.csv`, `model_check_s15.txt`, `smoke_map_gate_s15.csv` | Seed cells added for the levels model (crude and other zero household cells), and the S15 model check and smoke-map results |
| `SHA256SUMS` | Checksums of every file |

To solve with GTAPv7-Julia: the data base keeps one-sided Armington agents (an agent that buys a commodity only from domestic producers or only from imports). The Julia levels model cannot take these as they stand, so run `dataset/build/s15_har/julia/prepare_for_solve.jl` (`armington_swap!`) on each aggregated data base before calibration, as `model_check.jl` does. Use the copy of GTAPv7-Julia 0.1.11 in `dataset/build/s15_har/julia/vendor/`, which carries the calibration fix for buyers that buy none of the first commodity.

**Region code XEF:** in this data base XEF is Rest of East Africa (including Burundi, Rwanda and Somalia). In GTAP 10 the same code means Rest of EFTA. Map XEF by country, not by code, when you reuse a GTAP 10 aggregation.

## What is in this repository

```
dataset/
  build/          the build pipeline, stages S01-S16 in GTAP construction order
    sNN_*.py      one script per stage; sNN_*/ hold each stage's modules
    config/       every decision, concordance and hand-transcribed value, with its source and who decided it
    specs/        a plain-English specification of each stage
    tests/        unit and mutation tests (python3 -m unittest discover -s tests -t .)
    tools/        data preparation, pin updates, release gate
  data/
    MANIFEST.csv  every raw input file: URL, version, download date, size, SHA-256, licence, redistribution status
    <source>/     a README per source and, where there is one, its fetch script
  prep/           donor-table choices for economies without an OECD ICIO table
  SOURCES.md      the list of sources in plain words
NOTICE.md         credits and terms for every source
```

## Rebuilding from the sources

Raw source files are **not** in this repository. Many sources do not allow redistribution, and the rest are too large for git. To rebuild:

1. Download each file listed in `dataset/data/MANIFEST.csv` into `dataset/data/<path>`, from the URL given there (or with the folder's fetch script). Every stage checks each input against its SHA-256 in the MANIFEST and stops on a mismatch, so you need the exact version listed.
2. Some sources need an account or have terms that restrict use (for example UNCTAD TRAINS through WITS). Their MANIFEST rows say so. You must obtain them yourself under the publisher's terms.
3. S01 reads three GTAP 12 documentation chapters, which the GTAP Center publishes and which are not shipped here. Download them from the GTAP website into `dataset/docs/literature/gtap12/` as `GTAP12_ch09D_representative_table_composite_regions.pdf`, `GTAP12_ch10B_services_trade.pdf` and `GTAP12_ch14B_labor_payments.pdf`.
4. Run `bash dataset/build/tools/prepare_data.sh`, then the stages in order (`cd dataset/build && python3 s01_sets_registry.py`, then S02 to S16). See `dataset/build/README.md` and the stage specs. After you commit each of S01, S05, S07, S08 and S09, run `python3 tools/update_pins.py --after SNN`, because later stages pin the upstream snapshots they read.

Stage snapshots contain values from sources with restrictive terms. Rebuild in a **private** fork and do not publish the snapshots.

To build the 2024 data base, set `GTAP_BASE_YEAR=2024 GTAP_VARIANT=c` (stages go to `dataset/stages_2024_c/`); for reference year 2022 set `GTAP_BASE_YEAR=2022 GTAP_VARIANT=v56c` (`dataset/stages_2022_v56c/`). Each reads its own configuration twins (`*_2024*.csv`, `*_v56*.csv`).

Tested with Python 3.13 (`numpy`, `pandas`, `scipy`, `duckdb`, `openpyxl`, `xlrd`; S15 pins its versions in `dataset/build/requirements-s15-build.txt`) and Julia 1.12 (`dataset/build/s15_har/julia/Project.toml`).

## Licences

- **Code:** MIT (`LICENSE`).
- **Data base files (release assets):** CC BY 4.0 (`DATA_LICENSE.md`).
- **Sources:** each keeps its own terms; see `NOTICE.md`.

## Citing

See `CITATION.cff`. The documentation PDF on the release page describes the method in full.

## Status

Planned next: services levels against each country's balance of payments beyond China, the rest of China's export gap, and own tables for more economies. The full list of open issues is in the release notes and the documentation.
