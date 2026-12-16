# Release notes

## v0.7-beta (16 December 2026): reference years 2024 and 2022

167 regions, 51 sectors, one data base, two reference years: **2024** (new) and **2022** (corrected). Both carry the China and Taiwan trade corrections.

The 2022 build with national social accounting matrices (the beta v6 line, 17 SAMs) is not in this release. Its corrected version, with the same China and Taiwan corrections and the same checks, follows as v0.7.1.

### What's new

#### 1. A 2024 reference year
The 2024 data base is built on the 2024 table of the OECD Inter-Country Input-Output tables, 2026 edition (OECD, 2026), with BACI 2024 goods trade (Gaulier and Zignago, 2010), OECD-WTO BaTIS 2024 services trade, World Bank WDI and UN national accounts for 2024, 2024 energy volumes and prices, OECD Global Revenue Statistics and IMF government finance statistics, and the 2024 tariff measures that could be sourced. Kenya, Mauritius and Zambia now have their own OECD table. Fifteen economies without one take their structure from their own IFPRI Nexus social accounting matrix, as in beta v6.

#### 2. What "2024" does and does not mean
- **Measured for 2024:** trade flows, GDP and its spending split, energy volumes and prices, taxes, and the 2024 tariff changes listed below.
- **Projected or carried forward:** for most countries the input-output structure is the OECD's projection of an older official table to 2024 totals (only 9 economies had an official 2024 table: Cameroon, Czechia, Japan, Kazakhstan, Peru, Rwanda, Taiwan, Ukraine and the United States; 31 had an official 2023 one). Applied tariffs are the latest UNCTAD TRAINS schedules (2023), plus the 2024 changes. Capital stocks (IMF to 2019, Penn World Table to 2023), some labour splits and transport mode shares (WTO TiSMoS 2022) are rolled forward. Behavioural parameters are not year-specific.
- **Not in it:** anything after 2024, including the 2025 and 2026 tariff rounds. Add them as shocks.

The documentation, Appendix O, gives the full list with the year of each source.

#### 3. China and Taiwan trade
China's bilateral trade in earlier versions missed goods routed through Hong Kong, Singapore and the Netherlands. Goods re-exported through Hong Kong are now booked from their origin to China, capped at China's own customs record of each origin. Where the build takes the exporter's record of a route, goods recorded as passing through a hub are put back on the route from hub records already removed, so no goods are created; no route may exceed the importer's own record and no importer its own world imports. China's services trade follows its balance of payments. Taiwan's exports are held at Taiwan's customs record.

Effect, 2024 (2022): China's goods exports are 0.92 (0.91) of China's customs record and imports 0.99 (0.99); Taiwan's exports 0.98 (1.02) of its own record. China's net exports are 4.0% (4.3%) of GDP, against 4.9% (4.6%) before the fix and 2.9% in WDI.

#### 4. Corrections in both reference years
- Trade: Mexico's import valuation (FOB, not CIF); one valuation basis for transit caps and WTO totals; the more reliable partner's record on each route (the GTAP reliability index), with BACI's product mix kept; the Slovenia-Switzerland pharmaceutical round trip removed (goods for processing, BPM6).
- Margins: route mode data, with intra-EU routes from Eurostat freight by mode by the GTAP method and land neighbours on the EU land mix; Poland's zero margins filled.
- Services: each country's services exports and imports kept within 1.5 times its own balance of payments.
- Tariffs: refined petroleum (HS 271000) at its applied rate (0% in beta v5.5); US fuel duties by the specific-duty AVE method; China's export taxes from the official annex.
- Energy: official base-year prices where a primary file exists (Japan electricity from METI, Russia coal from Rosstat and others).
- Labour: European skill mix from the Eurostat labour force survey; labour held to each country's employee-pay total.
- Fit: energy spread by world input coefficients times each column's size; no crude in households; net gold imports to investment; product taxes scaled to IMF totals; firm product-tax rates above 100% outside energy capped (Turkey, Ireland).
- 2024 only: Malaysia's re-exports removed with official re-export shares; Zambia's copper exports capped at the Bank of Zambia value and its ore output held at mine output; 2024 tariff measures (Swiss abolition of industrial tariffs, Brazil's 2024 GECEX changes, withdrawal of most-favoured-nation treatment from Russia and Belarus, UAE-India CEPA).

#### 5. Reference year 2022
The 2022 reference year is built as beta v5.5 was (donor tables, no national social accounting matrices), with every correction above. It replaces beta v5.5 for 2022 work. The 2022 build with the social accounting matrices of beta v6 follows as v0.7.1; the 2024 reference year already uses 15 of them.

### Checks and tests
- Every build check passes in both data bases (S01 to S16). In the S16 map suite, 2024: 47 of 49 maps pass, with two accepted model-limit exceptions (the saving-tails map, and Afghanistan alone, where a saving share of -0.37 gives a tariff rise the wrong sign); 2022: 48 of 49, the saving-tails map excepted.
- A standing integrity checklist runs on every data base: accounting identities, saving, value-added and labour-share bounds, labour share against the ILO, capital stocks, trade against the World Bank, tax-rate bounds and tariff revenue against customs and IMF data. Results, with the bound of each check, are in the documentation (Part III).
- Model tests: replication, homogeneity, numeraire swaps, reversibility, Walras' law, a US tariff ladder on China and a Gulf oil-supply ladder all pass in both data bases (in 2022 the -75% oil step needs 16 solver steps), and 12 core shocks solve.

### Known issues
1. China's goods exports are still 8% below China's customs record, and its net exports 1.1 points of GDP above WDI.
2. Services levels: only China is held to its own balance of payments on both sides; India, France, Japan, Korea and Brazil follow the trade-in-services data set (India's services exports USD 248 bn against 375 bn in its BoP).
3. Russia's imports are below its BoP (USD 242 against 302 bn): mirror data under sanctions and transit.
4. United Kingdom net exports are -5.7% of GDP against -0.7% in WDI (2024).
5. Manufacturing value added in processing exporters (Viet Nam, Cambodia) is far above the UN national accounts. These regions are graded data-weak.
6. Twenty regions (2024) save less than -15% of income; never show them alone.
7. The base holds applied MFN and preferential duties only: US Section 301 and 232 duties are not in it.
8. US computers and electronics value added is 0.89 of output (OECD table) against 0.74 in the BEA table.
9. Region code XEF is Rest of East Africa here, Rest of EFTA in GTAP 10.

The documentation lists every open issue with its size.

### Data sources and attribution
This data was provided in part by the International Food Policy Research Institute (IFPRI). IFPRI bears no responsibility for the analyses or interpretations of the data presented here. The fifteen IFPRI social accounting matrices used in the 2024 build were modified for this data base (mapped to the 51 sectors, split with donor tables, rebalanced to our 2024 national accounts, trade and energy data); their use does not imply endorsement by IFPRI. They are cited by DOI under the v0.6.0-beta references below. Every other source is credited in `NOTICE.md`.

### References
- Gaulier, G. and Zignago, S. (2010) *BACI: International Trade Database at the Product-Level. The 1994-2007 Version*. CEPII Working Paper 2010-23.
- OECD (2026) *OECD Inter-Country Input-Output Database, 2026 edition*, with Yamano, N., Webb, C., Cimper, A., Keeble, E., Lioussis, M. and Pazos, R. (2026) *Development of OECD Inter-Country Input-Output Database, 2026 edition: Supplementary Notes*. OECD Directorate for Science, Technology and Innovation. https://www.oecd.org/en/data/datasets/inter-country-input-output-tables.html

## v0.6.0-beta (tag v0.6-beta, 1 November 2026): OCGE Data Base beta v6, work in progress

Base year 2022, 167 regions, 51 sectors. GDP is unchanged in every region.

### What's new

#### 1. National social accounting matrices for 17 countries
Ethiopia, Ghana, Guatemala, Honduras, Kenya, Malawi, Mali, Nepal, Niger, Papua New Guinea, Rwanda (in Rest of East Africa), Sierra Leone, Sri Lanka, Sudan (in Rest of North Africa), Tanzania, Uganda and Zambia had no input-output table of their own in v5.5, and took a donor country's table. They now use their own IFPRI Nexus social accounting matrix (IFPRI, 2021-2025). The SAM sets each country's value added mix, input recipes, product taxes, import shares and final demand. A donor table only splits each SAM sector group across the 51 sectors, the way GTAP splits a contributed table using a representative table (Aguiar et al., 2025, ch. 8).

- Power and refining keep the donor's input recipe inside the SAM, scaled to measured output, because the SAMs book small fuel bills against our measured fuel use. In these two columns the donor's commodity shares are also held within each SAM group, so power and refining buy no more metals than the donor's recipe implies: metals are 0.2% to 3.7% of power output in Kenya, Nepal, Uganda, Sri Lanka, Ethiopia and Zambia (v5.5: 0.2% to 6.1%).
- Mining: the SAMs book mines and smelters as one activity. The mine-to-smelter ore sale is restored before the split, so ore mining keeps its value added.
- Effect: agriculture and construction shares are now close to the UN national accounts (UN, 2024). For example, as shares of value added over the six UN sector groups, Ethiopia agriculture is 37.8% (UN 38.8%; v5.5 20.2%), Ethiopia construction 20.8% (UN 17.9%; v5.5 1.8%) and Tanzania agriculture 28.2% (UN 28.3%; v5.5 16.8%).
- Labelled departures from GTAP: SAMs are not contributed GTAP tables; nine SAM groups are split by a single donor country or by world output; SAM years range from 2018 to 2023 (Mali and Niger 2018, Honduras 2019, Guatemala, Sudan and Zambia 2021, Kenya, Sri Lanka, Papua New Guinea and Sierra Leone 2023, the rest 2022); levels are 2022.

#### 2. Gas liquids valued at source
Natural gas plant liquids used at home are now gas output, at the EIA 2022 NGL composite price (EIA, 2023): refinery intake goes to refining, and fractionated liquids go to the users in the UN energy statistics (UNSD, 2024), mainly chemicals and households. Exports stay in petroleum products, so trade is unchanged. US refining value added is now 230.8 bn (BEA, 2023: 229.6). Labelled departure: GTAP classes ethane and LPG as petroleum products.

#### 3. Ethiopia power price
Ethiopia power output is now valued at the measured tariff, 36.09 USD/MWh (EEU, 2022; UNSD, 2024; World Bank, 2024). Output is 0.605 bn, against 6.16 bn in v5.5.

#### 4. Product classification fixes
Milk and cream (HS 0401) moves from crops to processed food, and live plants (HS 060290) from fishing to crops, as in GTAP. World fish trade falls by about 8 bn, and processed food rises by about 10 bn.

#### 5. Model code requirement
In the SAM countries, many buyers buy none of the first commodity (crops). The GTAPv7 Julia calibration assumed every buyer buys it, so these countries would not calibrate when split out. The fix makes calibration leave free the first commodity each buyer actually buys. Wherever calibration already worked, results are identical with it, on v5.5 and on other data bases; some set-ups that failed before now calibrate. Use the copy of GTAPv7-Julia 0.1.11 with this fix in `dataset/build/s15_har/julia/vendor/`, which the S15/S16 Julia project loads.

### How much changed: v6 against v5.5

- **The other 150 countries:** the data hardly moved. The median change across their data is 0.0002%; the largest moves are in Saudi Arabia (1.1%) and Egypt (0.4%), from the gas liquids change. Sector shares of value added correlate at 0.998 or higher with v5.5, and the median correlation is 1.000. The lowest are gas and refining economies (Saudi Arabia, Thailand, Iran), from the gas liquids change.
- **Model results outside the SAM countries:** unchanged. In the country shock tests on the release (62 non-SAM focus countries on the 7 test maps, 6 shocks each), headline results correlate at 1.00 with v5.5. The all-region maps (small, large and Gulf) on the test build correlated at 0.9999 or higher with v5.5; the release changes only the SAM countries' data.
- **The 17 SAM countries:** their structure changed a lot (sector-share correlation with v5.5 between 0.48 and 0.98, median 0.85). Their shock results correlate at 0.97 with v5.5 (Ethiopia, Ghana, Sri Lanka, Tanzania and Zambia, the SAM countries among the focus countries); the largest moves are in Ethiopia and Sri Lanka export volumes.
- **Single-country calibration:** fewer regions fail when modelled alone: 51 against 56 in v5.5. No region newly fails. Burkina Faso, DR Congo, Cambodia and Chad now pass because of the model calibration fix (with it, v5.5 has 52 failures), and Kuwait because of the v6 data. In this single-region test (each region alone against the rest of the world), most remaining failures are economies with negative net saving, a known limit of the test; Uzbekistan fails from thin subsidised power, as in v5.5.

### Known caveats new in v6

1. SAM countries: the mining and metals split over six sectors follows the donor, so sector labels can be off (for example Kenya construction buys 0.46 bn of mining support services; Sri Lanka investment buys 0.66 bn of steel). Group totals follow the SAM.
2. Papua New Guinea and Honduras power value added is thin (about 2% and 4.5% of output). Treat power results there as indicative.
3. Guatemala, Honduras, Malawi, Niger, Nepal, Sierra Leone, Rest of East Africa and Rest of North Africa do not calibrate when modelled alone (negative net saving), as in v5.5. Pool them with neighbours. Papua New Guinea and Iran calibrate alone.
4. US and Saudi fuel users: road, air and trade fuel purchases are about 5% (US) and 15% (Saudi Arabia) below v5.5 after the gas liquids move.
5. Some SAM features are kept as they are, though unusual: for example, Sudan government services, Nepal investment in real estate, Ghana business services exports and Zambia power exports. Some SAM cells look empty rather than truly zero (restaurants or government buying no food crops).
6. Ghana and Tanzania mining stays below the UN share (10.7% against 15.1%, and 8.9% against 10.5%).
7. Remaining scrap and waste stays in water and waste, as in ISIC Rev. 4, pending a check of the OECD HS-to-ISIC key.
8. Users of the development GTAP-RD dynamic model need its savings-price fix (the current version of that model); without it Ethiopia, Ghana and Iran can fail to calibrate when pooled with the large economies.
9. Release checks: 28 hard checks, 16 guards and 48 of 49 S16 test maps pass; the exception is a saving-tails map, accepted since beta v3. Algeria alone on a coarse 7-sector map needs the exact Hessian (the S16 suite runs it that way); if calibration stalls on another coarse map, try the exact Hessian or pool differently.
10. Services trade in small economies (known issue, fix planned for the next version): in 37 of the 143 regions with a WDI figure, services exports plus margins are more than 1.5 times WDI 2022 services exports (World Bank, 2024); the excess is about 63 bn outside Hong Kong (Hong Kong 126 bn). Afghanistan's services exports are 3.4 bn (about 24% of GDP), including 1.05 bn of public administration from the BaTIS estimates (for example 0.49 bn to the US and 0.28 bn to the UK, though both embassies closed in 2021); Chad and Gabon show the same pattern. GTAP uses the same BaTIS source and mapping (Aguiar et al., 2025, ch. 10B). Treat services trade results for small economies with care.

Caveats from v5.5 still apply, apart from the two items fixed here (gas liquids and the SAM countries). The main ones are China imports below customs data, routed via third countries, and thin power value added in subsidised power markets.

### Data sources and attribution

This data was provided by the International Food Policy Research Institute (IFPRI). IFPRI bears no responsibility for the analyses or interpretations of the data presented here.

The 17 IFPRI social accounting matrices were modified for this data base: mapped to the 51 sectors, split with donor tables, rebalanced to our 2022 national accounts, trade and energy data, and adjusted as described above. Their use here does not imply any endorsement by IFPRI. Each dataset is cited with its DOI under References.

### Mapping warning: region code XEF

In this data base, XEF is **Rest of East Africa** (including Burundi, Rwanda and Somalia). In GTAP 10, the same code XEF means **Rest of EFTA** (European Free Trade Association). When you build a GTAP 10 comparison, or reuse a GTAP 10 aggregation file, check the XEF mapping by country, not by code, so that East Africa is not mapped to Europe.

### References
- Aguiar, A., Chepeliev, M., Corong, E. and van der Mensbrugghe, D. (2025) *The GTAP Data Base: Version 12*. Center for Global Trade Analysis, Purdue University.
- BEA (2023) *GDP by Industry*. U.S. Bureau of Economic Analysis.
- EEU (2022) *Facts in Brief 2021/22*. Ethiopian Electric Utility.
- EIA (2023) *Natural Gas Liquids Composite Price; Natural Gas Plant Liquids Production*. U.S. Energy Information Administration.
- IFPRI Nexus social accounting matrices, one dataset per country, IFPRI Dataverse (Harvard Dataverse), under the IFPRI Datasets Terms of Use (CC BY 4.0 by default). Each is cited with its data paper, as the dataset page asks:
  - IFPRI (2024) *2022 Social Accounting Matrix for Ethiopia* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/UNGXIW. Data paper: International Food Policy Research Institute (2024) *2022 Social Accounting Matrix for Ethiopia: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute. https://hdl.handle.net/10568/155059
  - IFPRI (2024) *2022 Social Accounting Matrix for Ghana* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/OPGYHL. Data paper: International Food Policy Research Institute (2024) *2022 Social Accounting Matrix for Ghana: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute. https://hdl.handle.net/10568/155501
  - IFPRI (2024) *2021 Social Accounting Matrix for Guatemala* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/Y3UTRM. Data paper: International Food Policy Research Institute (2024) *2021 Social Accounting Matrix for Guatemala: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute. https://hdl.handle.net/10568/155499
  - IFPRI (2025) *2019 Social Accounting Matrix for Honduras* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/Z0UIKQ. Data paper: International Food Policy Research Institute (IFPRI) (2025) *2019 Social Accounting Matrix for Honduras: A Nexus Project SAM*. Data Paper. Washington, DC: IFPRI. https://hdl.handle.net/10568/176226
  - IFPRI (2025) *2023 Social Accounting Matrix for Kenya* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/4CNPIE. Data paper: International Food Policy Research Institute (IFPRI) (2025) *2023 Social Accounting Matrix for Kenya: A Nexus Project SAM*. Data Paper. Washington, DC: IFPRI. https://hdl.handle.net/10568/178940
  - IFPRI (2024) *2022 Social Accounting Matrix for Malawi* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/RX3FYD. Data paper: International Food Policy Research Institute (2024) *2022 Social Accounting Matrix for Malawi: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute. https://hdl.handle.net/10568/155542
  - IFPRI (2021) *2018 Social Accounting Matrix for Mali* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/WRHK8L. Data paper: Randriamamonjy, Josée (2021) *2018 Social Accounting Matrix for Mali: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute (IFPRI). https://doi.org/10.2499/p15738coll2.134818
  - IFPRI (2025) *2022 Social Accounting Matrix for Nepal* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/FPQHBR. Data paper: International Food Policy Research Institute (IFPRI) (2025) *2022 Social Accounting Matrix for Nepal: A Nexus Project SAM*. Data Paper. Washington, DC: IFPRI. https://hdl.handle.net/10568/176249
  - IFPRI (2021) *2018 Social Accounting Matrix for Niger* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/VHXYGI. Data paper: Randriamamonjy, Josée; Thurlow, James (2021) *2018 Social Accounting Matrix for Niger: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute (IFPRI). https://doi.org/10.2499/p15738coll2.134806
  - IFPRI (2025) *2023 Social Accounting Matrix for Papua New Guinea* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/VXRM8G. Data paper: International Food Policy Research Institute (IFPRI) (2025) *2023 Social Accounting Matrix for Papua New Guinea (PNG): A Nexus Project SAM*. Data Paper. Washington, DC: IFPRI. https://hdl.handle.net/10568/178963
  - IFPRI (2024) *2022 Social Accounting Matrix for Rwanda* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/JRLHAT. Data paper: International Food Policy Research Institute (2024) *2022 Social Accounting Matrix for Rwanda: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute. https://hdl.handle.net/10568/155102
  - IFPRI (2025) *2023 Social Accounting Matrix for Sierra Leone* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/LSMGLL. Data paper: International Food Policy Research Institute (IFPRI) (2025) *2023 Social Accounting Matrix for Sierra Leone: A Nexus Project SAM*. Data Paper. Washington, DC: IFPRI. https://hdl.handle.net/10568/176223
  - IFPRI (2025) *2023 Social Accounting Matrix for Sri Lanka* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/J65L1Y. Data paper: International Food Policy Research Institute (IFPRI) (2025) *2023 Social Accounting Matrix for Sri Lanka: A Nexus Project SAM*. Data Paper. Washington, DC: IFPRI. https://hdl.handle.net/10568/176225
  - IFPRI (2024) *2021 Social Accounting Matrix for Sudan* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/IKW7UT. Data paper: International Food Policy Research Institute (2024) *2021 Social Accounting Matrix for Sudan: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute (IFPRI). https://hdl.handle.net/10568/155103
  - IFPRI (2024) *2022 Social Accounting Matrix for Tanzania* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/CFYF98. Data paper: International Food Policy Research Institute (2024) *2022 Social Accounting Matrix for Tanzania: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute (IFPRI). https://hdl.handle.net/10568/155120
  - IFPRI (2024) *2022 Social Accounting Matrix for Uganda* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/LKK29W. Data paper: International Food Policy Research Institute (2024) *2022 Social Accounting Matrix for Uganda: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute. https://hdl.handle.net/10568/155063
  - IFPRI (2022) *2021 Social Accounting Matrix for Zambia* [dataset]. Harvard Dataverse. https://doi.org/10.7910/DVN/MYDTH5. Data paper: Pauw Karl; Randriamamonjy, Josée; Thurlow, James (2022) *2021 Social Accounting Matrix for Zambia: A Nexus Project SAM*. Data Paper. Washington, DC: International Food Policy Research Institute (IFPRI). https://doi.org/10.2499/p15738coll2.136513
- UN (2008) *International Standard Industrial Classification of All Economic Activities, Revision 4*. Statistical Papers M/4/Rev.4. United Nations.
- UN (2024) *National Accounts Main Aggregates Database*. United Nations Statistics Division.
- UNSD (2024) *Energy Statistics Database, 2022*. United Nations Statistics Division.
- World Bank (2024) *World Development Indicators*.

## v0.5.5-beta (28 October 2026): OCGE Data Base beta v5.5, work in progress

Base year 2022, 167 regions, 51 sectors. First public release. Beta v5.5 is beta v5 plus one fix to the power sector in countries with electricity subsidies.

The data in the release files are the beta v5.5 build unchanged. Only the label in the DREL header (and the same label in the JLS copy) was renamed to `ocge_gtapv7`.

### Final checks (S16)
- 28 hard checks and 16 guards, 0 failures.
- 48 of 49 aggregation maps pass calibration, the unshocked test and the homogeneity test; 15 maps also run a tariff shock. The exception is `aggregation_B` (see caveat 9).
- GHA, KAZ and KEN calibrate when modelled alone.

### Changes from beta v5 (v5.5)
- In the 36 countries with an IEA electricity subsidy and no measured power price, power output is valued at tariff level as in beta v4, less the intra-industry resale that the beta v5 resale fix removes everywhere. The booked electricity subsidy rate is capped at half the basic price, so the subsidy fits inside that output instead of being counted twice.
- Power output (bn USD): RUS 264.7 to 133.2, IRN 48.8 to 18.1, UKR 30.0 to 8.5, EGY 33.7 to 15.4, KAZ 23.2 to 6.6, VEN 16.4 to 5.0, BHR 6.0 to 2.1, GHA 5.1 to 1.8. World 4,397.2 to 4,097.7 bn. Every other region is unchanged, and GDP is unchanged in every region.
- Power value added falls in 22 regions (RUS 78.6 to 29.7 bn, IRN 23.9 to 3.9, UKR 23.3 to 3.9, UZB 5.3 to 0.3). This is what power looks like at subsidised tariffs, but treat power-sector results in these regions as indicative.
- Electricity subsidy booked: 300.3 to 256.2 bn. The cap drops 41.4 bn of IEA subsidy (largest UKR 9.2, EGY 8.9, KAZ 6.6, VEN 4.4, BGD 2.8).
- 56 regions fail calibration when modelled alone (beta v5: 54). New are UZB and NGA: pool them with neighbours.

### Changes from beta v4 to beta v5
- **Macro (S02):** YEM GDP 24.7 bn (IMF WEO), Cuba 26.4 bn (ONEI at 24 CUP/USD), SSD 7.5 bn, SDN GFCF 4.5 bn.
- **South Africa households (S03):** spending split by COICOP.
- **Trade (S07):** gold re-exports dropped or rerouted, Hong Kong domestic-export cap, transit caps, and a China importer floor with a strict partner cap (CHN imports +50.3 bn to 2,210.4 bn). World goods trade 22,295.7 bn.
- **Services (S09):** Bermuda reinsurance routing; USA financial exports 154.2 bn.
- **Taxes (S10):** energy taxes now in 2022 terms (671.9 bn).
- **Energy (S11):** contract gas routes; IRN crude and refined reference prices.
- **Power (S13):** measured prices in 49 regions plus the resale fix.
- **GDP (S14):** world GDP 102,759.4 bn.

### Known caveats
1. **China imports (largest caveat).** China's goods imports are about 340 bn below China's own customs. China records imports by origin, while partners (TWN, KOR, JPN, MYS, VNM, THA) record exports by destination of shipment, so goods routed through third countries cannot simply be topped up without double counting. The partner cap keeps every partner within its own customs total. China's trade surplus is about 535 bn above the WDI balance of payments. Planned fix: move the flow from the partner's exports to the transit country using transit and re-export data.
2. **US insurance imports** are 41.9 bn against BEA's 64.1 bn (exports match: 24.7 against 24.9), because of the Bermuda reinsurance routing.
3. **Natural gas liquids** keep the beta v4 treatment; the full GTAP 12 ch.12 treatment is planned.
4. **Power in GNQ, AFG, AGO and ETH** has no measured price and uses the resale fix only.
5. **Cuba (XCB)** borrows its sector structure from Brazil. All donor regions borrow sector structure: trade and macro results are usable, sector results are indicative.
6. **Switzerland non-ferrous metals:** exports are only just covered by output plus imports (1.05 times) after the gold adjustment.
7. **Hong Kong** domestic-export cap is partial (exports 41.1 to 35.0 bn).
8. **Algeria gas** price is the 2010 regulated price held flat.
9. **Map exception:** `aggregation_B` stops at the iteration limit (10 of its 12 regions dissave at once). `alone_afg` has sigma_qinv of 1.0004, just above 1 (negative saving).
10. **Capital shocks on a region modelled alone:** depreciation exceeds investment in XNF, CAF, STP, SYR, TLS, GNQ and LBY. Pool them with neighbours.
11. **58 regions have no crude oil production.** Merge crude with another sector when modelling one of them alone.
12. **Zero-weight aggregation:** fill such cells with the unweighted member mean, as the S16 suite does (`dataset/build/s15_har/julia/prepare_for_solve.jl`).
13. **Single-region calibration:** UZB and NGA fail when modelled alone; pool them with neighbours.
