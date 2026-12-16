# UN Comtrade own goods trade by partner, every reporter (GTAP reliability reconciliation, S07)

Made by `../fetch_comtrade_pairs.sh <year>` on 9 Dec 2026 (UN Comtrade public preview API, no key). One file per reporter
and flow: `X_<reporterCode>.json` (own total exports, cmdCode TOTAL, by partner) and `M_<reporterCode>.json` (own total
imports, by partner), customsCode C00, motCode 0, partner2Code 0. Reporters = every reporter of `../un_comtrade_reporters/da_HS_<year>.json`
(170 for 2022; 150 for 2024). Partner rows include World (partnerCode 0). `fetch.log` lists each call with its SHA256; `SHA256SUMS`
binds the files and S07 checks it before use.

Use: S07 choice `mirror_reliability_pick` (stress test B8, we option B, 9 Dec 2026 04:59 UTC): GTAP 7 Data Base
documentation ch.9A (Gehlhar), reporter reliability index from the share of each reporter's trade its partners confirm
within 20% after the CIF/FOB margin; each pair both partners report takes the more reliable side's total, BACI's HS6
mix kept within the pair (`../../build/prep_trade/reliability.py`).

UN Comtrade terms of use (public API data, attribution).
