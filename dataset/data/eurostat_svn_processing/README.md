# Eurostat: Slovenia pharma processing evidence (choice processing_roundtrip, S07)

Collected 12 Dec 2026, pulled's
agent from the Eurostat SDMX 2.1 API (CSV as downloaded):

- `eurostat_bop_its6_det_SA_SI_2021_2024.csv`: bop_its6_det, Slovenia, EBOPS SA (manufacturing services on physical
  inputs owned by others), credit/debit/balance, partner World and Switzerland, MIO_EUR. 2024 credit 287.5 (CH 174.7);
  2022 credit 217.5 (CH 96.2).
- `eurostat_nama_10_a64_C21_DE_SI_2021_2024.csv`: nama_10_a64, C21 output (P1) and GVA (B1G), DE and SI, CP_MEUR.
  SI 2024 P1 3,787.3, B1G 1,835.0.
- `eurostat_sbs_ovw_act_C21_DE_SI_2021_2024.csv`: sbs_ovw_act, C21, DE and SI (SI 2024 confidential).
- `eurostat_eur_usd_2022_2024.csv`: EUR/USD annual average.

Used as evidence that BACI's Slovenia <-> Switzerland HS 30 flows are goods for processing (no change of ownership):
config/s07/processing_roundtrip_2024.csv and _v56.csv. Eurostat re-use policy (attribution).
