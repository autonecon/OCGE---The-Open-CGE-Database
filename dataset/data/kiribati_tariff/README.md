# S10 at 2024, export-duty regimes and VAT rates (6 Dec 2026)

- **Request:** `source request`
- **Origin:** collected for this build from the official publishers listed below.
- **Retrieval date:** `2026-12-06` (UTC)
- **Target directories:**
  - `dataset/data/export_duty_schedules_2024/raw/rus/` (Russia A1–A4)
  - `dataset/data/export_duty_schedules_2024/raw/ind/` (India B1–B5)
  - `dataset/data/vat_statutory/raw_2024/` (OECD CTT 2024 + EU TEDB 1 Jan 2024)

---

## Executive Summary & Key Corrections

1. **Russia A2 resolution number correction:** The exchange-rate-linked export duty resolution (in force 1 Oct 2023 – 31 Dec 2024, 4%/4.5%/5.5%/7% tiers + fertilisers at 7%/10% with RUB/t floors) is **Government Resolution No. 1538 of 21 September 2023** (not No. 1601 of 29 Sep 2023). The **full consolidated text through 28 Nov 2024** (incorporating all 14 amending resolutions) and **all 12 monthly Ministry of Economic Development rate notices for Jan–Dec 2024** are saved below.
   - 2024 monthly general ad valorem tier under Res. 1538: **Jan 5.5%, Feb 4.5%, Mar 5.5%, Apr 5.5%, May 5.5%, Jun 5.5%, Jul 4.5%, Aug 4.5%, Sep 4.5%, Oct 5.5%, Nov 7.0%, Dec 7.0%** (unweighted 12-month mean = **5.42%**).
2. **India B1 (Fuel SAED 2024):** Special Additional Excise Duty (SAED) on **exports of petrol, diesel, and ATF** was **`Nil` (₹0/litre)** for all of 2024 (only domestic crude oil production carried a positive fortnightly SAED until cut to Nil on 18 Sep 2024; the entire SAED windfall regime was rescinded on 2 Dec 2024 by **Notification No. 29/2024-Central Excise**).
3. **India B4/B5 (Iron ore, steel, and other 2024 changes):** No 2024 change to iron ore (HS 2601: 30% on Fe ≥ 58%, 0% on Fe < 58%) or steel intermediates (0% since **58/2022-Customs**, 18 Nov 2022). However, **WTO TPR India (`WT/TPR/S/488`, May 2026, para. 3.114)** documents two additional 2024 export-duty changes worth noting:
   - **Molasses (HS 1703):** 50% export duty imposed via `01/2024-Customs` (15 Jan 2024, effective 18 Jan 2024).
   - **Wet blue & crust leathers:** export duty cut from 40% to 20% in Union Budget 2024–25.
4. **OECD CTT 2024 (D1) & EU VAT 1 Jan 2024 (D2):**
   - **OECD *Consumption Tax Trends 2024*** (280-page official PDF, `dcd4dd36-en.pdf`) was downloaded directly from `oecd.org/content/dam/...`. It contains **Annex Table 2.A.1** (VAT rates incl. 2024 column, PDF pp. 80–81), **Annex Table 2.A.2** (reduced rates, PDF pp. 84–94), **Annex Table 2.A.3** (VAT exemptions, PDF pp. 95–101), and **Annex Table 2.A.5** (registration & collection thresholds — renumbered from 2.A.3 in earlier editions, PDF pp. 106–110) as clean, selectable text. OECD did not publish separate StatLink `.xlsx` workbooks for Annex Tables 2.A.1–2.A.5 in the 2024 edition (only `stat.link/c49hi7` for Chapter 2 VRR chart data, also saved).
   - **European Commission EU-27 VAT rates on 1 Jan 2024:** The European Commission discontinued its static PDF (*"VAT rates applied in the Member States of the European Union"*) after the 1 January 2021 edition and replaced it with the **Taxes in Europe Database (TEDB)** (confirmed on `eu_vat_rates_page.html`). We queried the official EU Commission DG TAXUD TEDB SOAP web service (`VatRetrievalService`) for `situationOn = 2024-01-01` across **all 27 EU Member States** and saved the full 1.6 MB official XML (`EU_TEDB_VAT_rates_2024-01-01.xml`), plus the Jan 2024 Tax Foundation summary table (`taxfoundation_eu_vat_2024.html`).

---

## Part A: Russia — Export Duties in Force in 2024

All files saved under `dataset/data/export_duty_schedules_2024/raw/rus/`.

### A1. Crude Oil (HS 2709) and Refined Products (HS 2710) = 0 in 2024

| File | Description | Source URL | Retrieved |
|---|---|---|---|
| `garant_305_fz_2018.html` | Federal Law No. 305-FZ of 3 Aug 2018 amending Law No. 5003-I "On the Customs Tariff" Art. 3.1 (tax manoeuvre: sets export duty coefficient to 0 from 1 Jan 2024) | `https://base.garant.ru/72005494/` | 2026-12-06 |
| `garant_fts_2024_oil_duty_zero.html` | Federal Customs Service (FTS) notice confirming 0 USD/t export duties on crude oil and petroleum products from 1 Jan 2024 | `https://www.garant.ru/products/ipo/prime/doc/408236329/` | 2026-12-06 |
| `garant_med_jan2024_oil_zero.html` | Ministry of Economic Development notice for Jan 2024 confirming 0 USD/t on crude oil & oil products | `https://www.garant.ru/products/ipo/prime/doc/408333039/` | 2026-12-06 |
| `garant_med_dec2024_oil_zero.html` | Ministry of Economic Development notice for Dec 2024 confirming 0 USD/t on crude oil & oil products | `https://www.garant.ru/products/ipo/prime/doc/411141351/` | 2026-12-06 |

### A2. Exchange-Rate-Linked Export Duties (Resolution No. 1538 of 21 Sep 2023)

- **Scope & period:** 1 Oct 2023 – 31 Dec 2024. General tiers based on monthly CBR RUB/USD average: `<80` = 0%, `80–85` = 4%, `85–90` = 4.5%, `90–95` = 5.5%, `≥95` = 7%. Mineral fertilisers (HS 3102/3103/3104/3105) at 7% or 10% (when RUB/USD ≥ 85) with RUB/t floors (e.g., 1,100 RUB/t for nitrogenous HS 3102).
- **2024 monthly general rates (all 12 months verified):**
  - Jan: **5.5%** | Feb: **4.5%** | Mar: **5.5%** | Apr: **5.5%** | May: **5.5%** | Jun: **5.5%**
  - Jul: **4.5%** | Aug: **4.5%** | Sep: **4.5%** | Oct: **5.5%** | Nov: **7.0%** | Dec: **7.0%**
  - Simple 12-month average: **5.42%** (time-weighted by calendar days in 2024 leap year: **5.42%**).

| File | Description | Source URL | Retrieved |
|---|---|---|---|
| `gov_ru_res_1538_2023_consolidated.html` | Official Russian Government portal consolidated text of **Resolution No. 1538 of 21 Sep 2023** as amended through 28 Nov 2024 (all 14 amending resolutions + full HS list) | `http://government.ru/docs/all/149648/` | 2026-12-06 |
| `garant_res_1538_2023.html` | Garant text of Resolution No. 1538 of 21 Sep 2023 | `https://www.garant.ru/products/ipo/prime/doc/407584262/` | 2026-12-06 |
| `consultant_med_1538_jan2024.html` | MED notice for 1–31 Jan 2024 (5.5%) | `https://www.consultant.ru/document/cons_doc_LAW_465406/bb9929ff2adb22f4840d2c29588e06e15eecdade/` | 2026-12-06 |
| `consultant_med_1538_feb2024.html` | MED notice for 1–29 Feb 2024 (4.5%) | `https://www.consultant.ru/document/cons_doc_LAW_467967/60c692db11b1ed4ecdf92d7fb7dc81027c435e1a/` | 2026-12-06 |
| `garant_med_1538_408503459.html` | MED notice for 1–31 Mar 2024 (5.5%) | `https://www.garant.ru/products/ipo/prime/doc/408503459/` | 2026-12-06 |
| `garant_med_1538_408672225.html` | MED notice for 1–30 Apr 2024 (5.5%) | `https://www.garant.ru/products/ipo/prime/doc/408672225/` | 2026-12-06 |
| `garant_med_1538_408842075.html` | MED notice for 1–31 May 2024 (5.5%) | `https://www.garant.ru/products/ipo/prime/doc/408842075/` | 2026-12-06 |
| `garant_med_1538_408981062.html` | MED notice for 1–30 Jun 2024 (5.5%) | `https://www.garant.ru/products/ipo/prime/doc/408981062/` | 2026-12-06 |
| `garant_med_1538_409151830.html` | MED notice for 1–31 Jul 2024 (4.5%) | `https://www.garant.ru/products/ipo/prime/doc/409151830/` | 2026-12-06 |
| `garant_med_1538_409329219.html` | MED notice for 1–31 Aug 2024 (4.5%) | `https://www.garant.ru/products/ipo/prime/doc/409329219/` | 2026-12-06 |
| `garant_med_1538_409476835.html` | MED notice for 1–30 Sep 2024 (4.5%) | `https://www.garant.ru/products/ipo/prime/doc/409476835/` | 2026-12-06 |
| `alta_med_1538_oct2024.html` | MED notice for 1–31 Oct 2024 (5.5%) | `https://www.alta.ru/tamdoc/24bn0152/` | 2026-12-06 |
| `garant_med_1538_410518154.html` | MED notice for 1–30 Nov 2024 (7.0%) | `https://www.garant.ru/products/ipo/prime/doc/410518154/` | 2026-12-06 |
| `garant_med_1538_410895698.html` | MED notice for 1–31 Dec 2024 (7.0%) | `https://www.garant.ru/products/ipo/prime/doc/410895698/` | 2026-12-06 |

### A3. Grain Floating Export Duties (Wheat, Barley, Maize) in 2024

- **Statutory formula (in force all 2024):** $\text{Duty} = \max(0,\, 0.7 \times (P_{\text{ind, USD}} \times \text{FX}_{\text{RUB/USD}} - P_{\text{base, RUB}}))$.
  - **1 Jan – 27 Jun 2024:** $P_{\text{base}}$ = **17,000 RUB/t** (wheat) and **15,875 RUB/t** (barley & maize).
  - **28 Jun – 31 Dec 2024 (Resolution No. 875 of 28 Jun 2024):** $P_{\text{base}}$ raised to **18,000 RUB/t** (wheat) and **16,875 RUB/t** (barley & maize).
- **Gap / fallback note:** The Ministry of Agriculture portal (`mcx.gov.ru`) did not respond (network block/timeout from this VM), and neither Garant nor Consultant.ru hosts a single downloadable 52-week 2024 CSV/XLSX table. We saved the exact statutory texts (`Res. 117` + `Res. 875`) plus the opening 12 Jan 2024 weekly notice (`garant_mcx_2024_weekly_grain_duties.html`). For the 2024 build, the build agent can either:
  1. Compute the 2024 annual ad valorem equivalent directly from the statutory damper formula using BACI 2024 FOB unit values and CBR 2024 average RUB/USD (with time-weighted $P_{\text{base}}$ = 17,511 RUB/t for wheat and 16,386 RUB/t for barley/maize), OR
  2. Use the 2024 Russia grain rows from `oecd_export_restrictions_rus_ind_chn_2024.csv` already on the build box.
  - (Cross-check: Russian Ministry of Finance budget explanatory note cited by Agroinvestor reports 2024 federal budget receipts from grain export duties = **141.19 bn RUB**.)

| File | Description | Source URL | Retrieved |
|---|---|---|---|
| `alta_res_117_2021_grain_damper.html` | Government Resolution No. 117 of 6 Feb 2021 (grain damper formula & HS codes 1001/1003/1005) | `https://www.alta.ru/tamdoc/21ps0117/` | 2026-12-06 |
| `alta_res_875_2024_grain_baseprice.html` | Government Resolution No. 875 of 28 Jun 2024 raising 2024 base prices to 18,000 RUB/t (wheat) and 16,875 RUB/t (barley/maize) | `https://www.alta.ru/tamdoc/24ps0875/` | 2026-12-06 |
| `garant_mcx_2024_weekly_grain_duties.html` | Ministry of Agriculture weekly grain export duty notice (12 Jan 2024, effective 17 Jan 2024) | `https://www.garant.ru/products/ipo/prime/doc/408264865/` | 2026-12-06 |

### A4. Other 2024 Export Duties (Fertilisers, Sunflower Seed & Oil, Timber/Wood)

- **Fertilisers (HS 3102–3105):** Covered by Resolution No. 1538 (7%/10% with RUB/t floors; see A2 above).
- **Sunflower seed (HS 1206 00) & Timber/wood (HS 4401/4403/4407):** Governed by **Government Resolution No. 2068 of 27 Nov 2021** (as amended; full schedule in `garant_108095_export_duties_consolidated.html`). Roundwood coniferous/valuable hardwood exports remained subject to prohibitive duties/restrictions in 2024 (e.g., €100–€370/m³ on high-moisture/unprocessed timber under Res. 2068).
- **Sunflower oil (HS 1512) & meal (HS 2306 30):** Monthly floating damper (Res. 546 of 6 Apr 2021 & Res. 532 of 31 Mar 2022, extended in Aug 2024 to Sep 2026). **Sunflower oil duty was 0 RUB/t from Jan through Oct 2024** (base price 82,500 RUB/t), then jumped to **2,891.1 RUB/t in Nov 2024** and **9,195.8 RUB/t in Dec 2024**.

| File | Description | Source URL | Retrieved |
|---|---|---|---|
| `garant_108095_export_duties_consolidated.html` | Garant consolidated Russian export tariff schedule (Res. 2068, incl. HS 1206 sunflower seed, HS 1512 sunflower oil, HS 4403/4407 timber, HS 3102–3105 fertilisers) | `https://base.garant.ru/108095/` | 2026-12-06 |
| `interfax_sunflower_oil_nov2024.html` | Interfax report confirming sunflower oil export duty jumped to 2,891.1 RUB/t in Nov 2024 after being 0 RUB/t since Jun 2023 (Jan–Oct 2024 = 0) | `https://interfax.com/newsroom/top-stories/107280/` | 2026-12-06 |
| `interfax_sunflower_oil_dec2024.html` | Interfax report confirming sunflower oil export duty rose to 9,195.8 RUB/t in Dec 2024 | `https://www.interfax.ru/business/994388` | 2026-12-06 |

---

## Part B: India — Export Duties in Force in 2024

All files saved under `dataset/data/export_duty_schedules_2024/raw/ind/`.
Note: `taxinformation.cbic.gov.in` serves an Angular SPA wrapper and uses an Indian NIC/CCA intermediate CA not in Ubuntu's trust store, so full verbatim notification texts were retrieved from World Trade Scanner and TaxGuru, alongside official DGFT PDFs (`content.dgft.gov.in`) and the official WTO 8th Trade Policy Review of India (`WT/TPR/S/488`).

### B1. Fuel "Windfall" Levy (SAED)
- **Petrol, diesel, and ATF export SAED:** **`Nil` (₹0/litre) throughout all of 2024.**
- **Withdrawal:** **Notification No. 29/2024-Central Excise** (2 Dec 2024) rescinded the entire SAED windfall levy framework (including crude petroleum and fuel exports) with immediate effect.

### B2. Rice (Parboiled & Non-Basmati White Rice)
- **Parboiled rice (HS 1006 30 10):** 20% from 25 Aug 2023 (`49/2023-Customs`) → cut to **10%** on 27 Sep 2024 (`44/2024-Customs`) → cut to **`Nil`** on 22 Oct 2024 (`46/2024-Customs`; also cut paddy `1006 10 90` and husked brown rice `1006 20 00` from 10% to `Nil`).
- **Non-basmati white rice (HS 1006 30 90):** Export **prohibited** from 20 Jul 2023 (`DGFT 20/2023`) through 27 Sep 2024 → export duty cut to **`Nil`** on 27 Sep 2024 (`44/2024-Customs`) and ban lifted to **Free with MEP \$490/t** on 28 Sep 2024 (`DGFT 31/2024-25`) → MEP lifted on 23 Oct 2024 (`DGFT 37/2024-25`).

### B3. Onions (HS 0703 10)
- Export ban (in place from Dec 2023) ended 4 May 2024, replaced by **40% export duty** from 4 May 2024 (`24/2024-Customs`, dated 3 May 2024) → cut to **20% export duty** from 14 Sep 2024 (`43/2024-Customs`, dated 13 Sep 2024), remaining 20% through 31 Dec 2024.

### B4 & B5. Iron Ore, Steel, and Consolidated Second Schedule (2024)
- **Iron ore (HS 2601) & steel intermediates:** Unchanged in 2024 since **Notification No. 58/2022-Customs** (18 Nov 2022, effective 19 Nov 2022): **30%** on iron ore lumps/fines with Fe ≥ 58%, **0%** on Fe < 58% and iron ore pellets, and **0%** on pig iron and steel intermediates.
- **Other 2024 changes (from WTO TPR India `WT/TPR/S/488`, para. 3.114):** 50% export duty on **molasses (HS 1703)** from Jan 2024 (`01/2024-Customs`, 15 Jan 2024); export duty on **wet blue & crust leathers** cut from 40% to 20% in Union Budget 2024–25.
- **Consolidated Second Schedule PDF:** `upload.indiacode.nic.in` timed out from this VM; **WTO TPR India (`WT/TPR/S/488`, May 2026)** is saved in full as the authoritative multilateral summary of India's Second Schedule and 2021–2025 export-duty changes (Section 3.2.2, pp. 99–101, and Section 4.3, p. 176).

| File | Description | Source URL | Retrieved |
|---|---|---|---|
| `CBIC_29_2024_CE_saed_withdrawal.html` | Notification No. 29/2024-Central Excise (2 Dec 2024) rescinding SAED windfall levy | `https://worldtradescanner.com/29-CE-02.12.2024.htm` | 2026-12-06 |
| `CBIC_44_2024_Customs_rice.html` | Notification No. 44/2024-Customs (27 Sep 2024) cutting parboiled rice to 10% and white rice to Nil | `https://worldtradescanner.com/Ntfn%2044-Cus-27.09.2024.htm` | 2026-12-06 |
| `CBIC_46_2024_Customs_rice_nil.html` | Notification No. 46/2024-Customs (22 Oct 2024) cutting parboiled, husked brown, and paddy rice to Nil | `https://worldtradescanner.com/Ntfn%2046-Cus-22.10.2024.htm` | 2026-12-06 |
| `DGFT_31_2024_25_white_rice_mep.pdf` | Official DGFT Notification No. 31/2024-25 (28 Sep 2024) lifting white rice ban with \$490/t MEP | `https://content.dgft.gov.in/Website/dgftprod/b6cecc3e-1c54-4e85-a542-3040ed937630/Notificantion%20No.%2031%20-Eng.pdf` | 2026-12-06 |
| `DGFT_37_2024_25_white_rice_mep_lift.pdf` | Official DGFT Notification No. 37/2024-25 (23 Oct 2024) removing \$490/t MEP on white rice | `https://content.dgft.gov.in/Website/dgftprod/28145972-b272-44ac-8778-c52502d4c5bd/Notification%20No.%2037-2024-25%20dated%2023.10.2024%20-English.pdf` | 2026-12-06 |
| `CBIC_24_2024_Customs_onions_40pct.html` | Notification No. 24/2024-Customs (3 May 2024, eff. 4 May 2024) imposing 40% export duty on onions (HS 0703 10) | `https://taxguru.in/custom-duty/amendment-import-duty-exemption-desi-chana-export-duty-onions-extension-yellow-peas.html` | 2026-12-06 |
| `CBIC_43_2024_Customs_onions_20pct.html` | Notification No. 43/2024-Customs (13 Sep 2024, eff. 14 Sep 2024) reducing onion export duty to 20% | `https://taxguru.in/custom-duty/cbic-extends-yellow-peas-exemption-imposes-onion-export-duty-updates-oil-duties.html` | 2026-12-06 |
| `CBIC_58_2022_Customs_iron_steel.html` | Notification No. 58/2022-Customs (18 Nov 2022) — baseline still in force in 2024 for iron ore (30% Fe≥58% / 0% Fe<58%) and steel intermediates (0%) | `https://taxguru.in/custom-duty/govt-withdrawn-export-duty-iron-ore-steel-products.html` | 2026-12-06 |
| `WTO_TPR_India_WT_TPR_S_488.pdf` | WTO 8th Trade Policy Review of India (`WT/TPR/S/488`, 26 May 2026, 244 pp.) — Section 3.2.2 export duties/MEPs & Section 4.3 minerals/steel | `https://www.wto.org/english/news_e/news_docs/S488_e.pdf` | 2026-12-06 |

---

## Part C: China

Nothing requested (already covered on the build box via `oecd_export_restrictions_rus_ind_chn_2024.csv`).

---

## Part D: VAT Rates on 1 January 2024

All files saved under `dataset/data/vat_statutory/raw_2024/`.

### D1. OECD *Consumption Tax Trends 2024* (published 21 Nov 2024, DOI `10.1787/dcd4dd36-en`)
- **Official PDF downloaded in full (280 pages, 4.4 MB)** from OECD's DAM CDN (`OECD_Consumption_Tax_Trends_2024.pdf`).
  - **Annex Table 2.A.1 (VAT rates, 2005–2024 standard rates + 2024 reduced/regional rates):** PDF pp. 80–81 (report pp. 78–79). Key 1 Jan 2024 standard-rate changes vs 2023: **Estonia 20% → 22%**, **Luxembourg 16% → 17%**, **Switzerland 7.7% → 8.1%**, **Türkiye 18% → 20%** (raised mid-2023); **Czechia** consolidated reduced rates 10%/15% → **12%**. OECD unweighted average standard VAT rate = **19.3%** on 1 Jan 2024 (up from 19.1% in 2023).
  - **Annex Table 2.A.2 (Application of reduced VAT rates):** PDF pp. 84–94.
  - **Annex Table 2.A.3 (VAT exemptions):** PDF pp. 95–101.
  - **Annex Table 2.A.5 (Annual turnover concessions for VAT registration and collection):** PDF pp. 106–110 *(note: renumbered from 2.A.3 in earlier editions)*.
- **XLSX availability note:** In the 2024 edition, OECD did not publish separate StatLink `.xlsx` workbooks for Annex Tables 2.A.1–2.A.5 (only `https://stat.link/c49hi7` for Chapter 2 VRR chart data, saved as `oecd_statlink_c49hi7.xlsx`). All four Annex tables are directly text-extractable from `OECD_Consumption_Tax_Trends_2024.pdf`.

### D2. European Commission — EU-27 VAT Rates at 1 January 2024
- **Discontinuation of legacy PDF:** The European Commission ceased publishing the static PDF *"VAT rates applied in the Member States of the European Union"* after the **1 January 2021** edition and replaced it with the online **Taxes in Europe Database (TEDB)** (confirmed on `eu_vat_rates_page.html`).
- **Official replacement retrieved:** We queried the official European Commission DG TAXUD TEDB SOAP web service (`https://ec.europa.eu/taxation_customs/tedb/ws/`, operation `RetrieveVatRates`) with `situationOn = 2024-01-01` for **all 27 EU Member States** and saved the complete 1.6 MB official XML (`EU_TEDB_VAT_rates_2024-01-01.xml`), covering standard, reduced, super-reduced, and parking rates plus CN-code mappings.

| File | Description | Source URL | Retrieved |
|---|---|---|---|
| `OECD_Consumption_Tax_Trends_2024.pdf` | Official OECD *Consumption Tax Trends 2024* (280 pp.) — contains Annex Tables 2.A.1 (pp. 80–81), 2.A.2 (pp. 84–94), 2.A.3 (pp. 95–101), and 2.A.5 (pp. 106–110) | `https://www.oecd.org/content/dam/oecd/en/publications/reports/2024/11/consumption-tax-trends-2024_57c7322a/dcd4dd36-en.pdf` | 2026-12-06 |
| `oecd_statlink_c49hi7.xlsx` | OECD CTT 2024 Chapter 2 StatLink workbook (VRR / OECD VAT chart data) | `https://stat.link/c49hi7` | 2026-12-06 |
| `EU_TEDB_VAT_rates_2024-01-01.xml` | Official European Commission DG TAXUD TEDB SOAP response for all 27 EU Member States at `situationOn = 2024-01-01` (standard, reduced, super-reduced, parking rates + CN codes) | `https://ec.europa.eu/taxation_customs/tedb/ws/` (`RetrieveVatRates`, `2024-01-01`) | 2026-12-06 |
| `eu_vat_rates_page.html` | European Commission DG TAXUD VAT Rates landing page (confirming migration to TEDB) | `https://taxation-customs.ec.europa.eu/taxation/vat/vat-directive/vat-rates_en` | 2026-12-06 |
| `eu_youreurope_vat_rates.html` | European Union *Your Europe* VAT rules and rates reference page | `https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm` | 2026-12-06 |
| `taxfoundation_eu_vat_2024.html` | Tax Foundation *VAT Rates in Europe, 2024* (published 30 Jan 2024; clean summary table of EU-27 + EFTA + UK + Türkiye rates as of 1 Jan 2024, compiled from TEDB) | `https://taxfoundation.org/data/all/eu/value-added-tax-2024-vat-rates-europe/` | 2026-12-06 |


---

## Part E: UAE — Import Tariffs on Indian Goods under the India-UAE CEPA (added 6 Dec 2026)

All files saved under `dataset/data/uae_cepa_india_2024/raw/`.

- **Agreement entry into force:** **1 May 2022**. Tariff reduction years run **1 May to 30 April**:
  - **Year 1:** 1 May 2022 – 30 Apr 2023
  - **Year 2:** 1 May 2023 – 30 Apr 2024 *(covers 1 Jan – 30 Apr 2024 = 121 days of leap year 2024)*
  - **Year 3:** 1 May 2024 – 30 Apr 2025 *(covers 1 May – 31 Dec 2024 = 245 days of leap year 2024)*
- **2024 calendar-year rate formula:** $\tau_{2024} = \frac{121}{366}\,\text{Year 2} + \frac{245}{366}\,\text{Year 3}$ (for Category A immediate-elimination lines, covering >80% of lines / ~90%+ of bilateral trade value, both Year 2 and Year 3 are **0.0%**).
- **Schedule layout (`India_UAE_CEPA_Annex_2B_UAE_Tariff_Schedule.pdf`, 145 pages, clean selectable text):** Every 8-digit UAE HS line includes `Sl. No. | Product (HS8) | Description | UAE Tariff (%) | Offer (A–H) | Year 1 | Year 2 | ... | Year 10`. UAE offered **no TRQs** (confirmed in `India_UAE_CEPA_FAQs_DoC.pdf`).

| File | Description | Source URL | Retrieved |
|---|---|---|---|
| `India_UAE_CEPA_Annex_2B_UAE_Tariff_Schedule.pdf` | Official Indian Dept. of Commerce PDF of **Annex 2B: Schedule of Specific Tariff Commitments of the UAE** (145 pp., all ~7,541 8-digit HS lines with staging category & Year 1–10 rates) | `https://www.commerce.gov.in/files/2025-04/Chapter-2-Annex-2B-Final-UAE-Revised-Market-Access-Offer-2118-Dec-18-2021.pdf` | 2026-12-06 |
| `India_UAE_CEPA_Final_Agreement.pdf` | Official UAE Ministry of Economy full text of the India–UAE CEPA (320 pp., incl. Chapter 2 Art. 2.4 tariff-elimination rules and staging definitions) | `https://www.moet.gov.ae/documents/20121/1347101/Final+Agreement_UAE+India+CEPA.pdf` | 2026-12-06 |
| `India_UAE_CEPA_FAQs_DoC.pdf` | Official Indian Dept. of Commerce India–UAE CEPA FAQs (20 pp., line counts by modality: immediate elimination, 5-yr/10-yr phased elimination, 50% reduction, 187 exclusions, no UAE TRQs) | `https://www.commerce.gov.in/files/2025-07/FAQs_on_CEPA_For_Uploading_on_DoCs_website_05-May-2022_0.pdf` | 2026-12-06 |

---

## Part F: Kiribati — Customs Tariff in Force in 2022 and 2024 (added 6 Dec 2026)

All files saved under `dataset/data/kiribati_tariff/raw/`.

- **Resolution of the WITS TRAINS discrepancy:**
  - **The WITS TRAINS 2021 (HS2017) all-zeros schedule is CORRECT (not a placeholder).** Kiribati abolished customs import duties across the board in **2014** when it replaced import tariffs with a **12.5% Value Added Tax** (`Value Added Tax Act No. 14 of 2013`, effective 1 Jan 2014) and a domestic/border **Excise Tax** (`Excise Tax Act No. 15 of 2013`, effective 1 Jan 2014; IMF 2023 Article IV notes excise rates have not changed since 2014). The `Customs Act 2019` (Act No. 8 of 2019, commenced 18 Dec 2019) replaced the Customs Act 2005 for customs administration without reinstating positive MFN customs duties.
  - **Official fiscal proof (`Kiribati_MFED_2024_Recurrent_Budget.pdf`, Table 1(B), p. 22 / report p. 13):** Total Central Government Tax Revenue consists **exclusively** of four line items — **Personal Income Tax, Company Tax, Excise Tax, and VAT** — with **AUD 0 customs import duty**:
    - **2022 Actual:** Tax Revenue = AUD 62,980,228 = PIT (13,966,018) + Company Tax (12,898,816) + Excise Tax (8,506,093) + VAT (27,609,302).
    - **2024 Budget:** Tax Revenue = AUD 80,666,046 = PIT (14,700,000) + Company Tax (17,072,910) + Excise Tax (13,147,136) + VAT (35,746,000).
  - **Therefore:** The WITS TRAINS 2023 (HS2002) file averaging 17% (clothing 60%, fish 60%, spirits up to 447%) is a **stale pre-2014 schedule** mis-dated in TRAINS. Both **2022 and 2024** should book **0% customs import tariff** for Kiribati (removing the spurious Rest-of-Oceania 6.8% → 8.5% jump).
- **Gap note:** The subsidiary *Excise Tax Rates Order 2014* PDF is not publicly downloadable (UNCTAD `api-trains2.unctad.org` returned HTTP 403 for that filename and `tax.gov.ki` / PacLII did not index a direct PDF), though the parent `Excise Tax Act 2013` and `VAT Act 2013` are saved below and confirm that excise & VAT are non-tariff consumption taxes rather than MFN customs duties.

| File | Description | Source URL | Retrieved |
|---|---|---|---|
| `Kiribati_MFED_2024_Recurrent_Budget.pdf` | Official Kiribati Ministry of Finance & Economic Development **2024 Recurrent Budget** (145 pp.) — Table 1(B) (PDF p. 22) confirms **AUD 0 import duty** in 2022 Actual, 2023 Revised, and 2024 Budget (tax revenue = PIT + CIT + Excise + VAT only) | `https://mfed.gov.ki/sites/default/files/2025-06/2024%20RB%20GRAND%20FINAL%2030.11.23%20AS%20APPROVED%20Dec23.pdf` | 2026-12-06 |
| `Kiribati_Customs_Act_2019.pdf` | Official **Customs Act 2019** (Act No. 8 of 2019, 82 pp., commenced 18 Dec 2019, repealing Customs Act 2005) | `https://faolex.fao.org/docs/pdf/kir224959.pdf` | 2026-12-06 |
| `Kiribati_Excise_Tax_Act_2013.pdf` | Official **Excise Tax Act 2013** (Act No. 15 of 2013, 25 pp., effective 1 Jan 2014) | `https://api-trains2.unctad.org/get-regulation-file?filename=Excise%20Tax%20Act%202013.pdf` | 2026-12-06 |
| `Kiribati_VAT_Act_2013.pdf` | Official **Value Added Tax Act 2013** (Act No. 14 of 2013, 52 pp., 12.5% VAT effective 1 Jan 2014) | `https://api-trains2.unctad.org/get-regulation-file?filename=Value%20Added%20Tax%20Act%20No.14%20of%202013-min.pdf` | 2026-12-06 |
| `kiribati_tradeportal_menu4.html` | Official Kiribati Trade Portal legislation index (listing Customs Act 2019 & related trade statutes) | `https://kiribati.tradeportal.org/menu/4/` | 2026-12-06 |
