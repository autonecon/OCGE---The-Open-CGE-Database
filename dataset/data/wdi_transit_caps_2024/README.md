# World Bank WDI: 2024 import totals for the S07 transit-cap regions

Fetched 1 Dec 2026 from the World Bank API (TLS verified), JSON as returned:
- `TM_<ISO3>.json`: TM.VAL.MRCH.CD.WT (WTO merchandise imports, current USD), 2022-2024, for AFG ARM BEN GMB KEN KGZ KHM LBN MOZ POL TGO. The 2022 values equal the 2022 config rows.
- `KGZ_components.json`: NE.IMP.GNFS.CD, BM.GSR.NFSV.CD, NE.EXP.GNFS.CD, BX.GSR.GNFS.CD (source=2), 2022-2024, for the KGZ retained-import cap.
- Use: `config/s07/transit_import_caps_2024.csv` and `transit_import_caps_v5_2024.csv`. Licence CC BY 4.0 (World Bank).
