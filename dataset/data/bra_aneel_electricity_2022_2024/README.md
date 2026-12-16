# Brazil — average billed electricity tariff by consumer class, 2022 and 2024

Fetched 2026-12-03 (UTC+7) (Matra Economics). Official primary sources only; nothing estimated.

## Pages
- EPE Anuário Estatístico de Energia Elétrica (publications page): https://www.epe.gov.br/pt/publicacoes-dados-abertos/publicacoes/anuario-estatistico-de-energia-eletrica
- ANEEL "Tarifas e Informações Econômico-Financeiras": https://www.gov.br/aneel/pt-br/centrais-de-conteudos/relatorios-e-indicadores/tarifas-e-informacoes-economico-financeiras
- MME Informativo Tarifário: https://www.gov.br/mme/pt-br/assuntos/secretarias/secretaria-nacional-energia-eletrica/informativo-tarifario-do-setor-eletrico and https://www.gov.br/mme/pt-br/assuntos/secretarias/secretaria-nacional-energia-eletrica/publicacoes/informativo-setor-eletrico

## Files (saved unchanged)
| File | File URL | Downloaded | Vintage / notes | Bytes | sha256 |
|---|---|---|---|---|---|
| `anuario-workbook.xlsx` | https://www.epe.gov.br/sites-pt/publicacoes-dados-abertos/publicacoes/PublicacoesArquivos/publicacao-160/topico-168/anuario-workbook.xlsx | 2026-12-03 13:35 UTC+7 (via Cloudflare WARP; direct TLS failed) | EPE Anuário Estatístico de Energia Elétrica 2026 (base year 2025) workbook; server Last-Modified 2026-08-21 08:00 UTC+7; Tabela 2.15 note: ANEEL SAMP data accessed 27/04/2026 | 1855242 | `2aa054b501ca59b5c206ac8f93dfa7e23c6651d178bfbd066f4604697e1c1ddf` |
| `anuario-workbook-2025.xlsx` | https://www.epe.gov.br/sites-pt/publicacoes-dados-abertos/publicacoes/PublicacoesArquivos/publicacao-160/topico-168/anuario-workbook-2025.xlsx | 2026-12-03 13:35 UTC+7 (via WARP) | EPE Anuário 2025 (base year 2024) workbook; Tabela 2.12 note: SAMP data accessed 24/04/2025 | 1658026 | `47c3eada34edf338e8ffdea66a8ed551804cfa3413af356c3295d300a73907a8` |
| `informativo-tarifario-do-setor-eletrico-ano-2024.pdf` | https://www.gov.br/mme/pt-br/assuntos/secretarias/secretaria-nacional-energia-eletrica/informativo-tarifario-do-setor-eletrico/informativo-tarifario-do-setor-eletrico-ano-2024.pdf/@@download/file | 2026-12-03 13:31 UTC+7 (direct) | MME/SNEE Informativo Tarifário do Setor Elétrico – Ano 2024 (45 pp); Tabela 7 = month of December 2024 only | 1477246 | `f753a8ab4ef4a7cd3891952a2a50102934e78f182ce0c8768ece2fa3a5eac81e` |
| `informativo-gestao-setor-eletrico-ano-2022.pdf` | https://www.gov.br/mme/pt-br/assuntos/secretarias/secretaria-nacional-energia-eletrica/publicacoes/informativo-setor-eletrico/informativo-gestao-setor-eletrico-ano-2022.pdf/@@download/file | 2026-12-03 13:34 UTC+7 (direct) | MME Informativo Gestão do Setor Elétrico – Ano 2022; Tabela 7 = month of October 2022 only | 1636349 | `44e62aae18dccd9c0e8c995d4132543fb16f86698415000a3db9fe412b67d2bb` |

## Findings (calendar-year average tariff, Brazil total, R$/MWh, **excluding taxes**)
Source: EPE Anuário 2026 workbook `anuario-workbook.xlsx`, sheet `Tabela 2.15` "Tarifas Médias por Região e Classe (R$/MWh)", block "Média Brasil". Table source line: ANEEL Relatório Mercado Cativo – SAMP (data accessed 27/04/2026). Note (1): "Sem impostos."

| Class | 2022 | 2024 | Unit | Tax basis | Cell (2022 / 2024) |
|---|---|---|---|---|---|
| Residencial | **653.95** | **695.02** | R$/MWh | excl. taxes (ICMS, PIS/COFINS not included — "Sem impostos") | U11 / W11 |
| Industrial | **605.62** | **669.18** | R$/MWh | excl. taxes | U12 / W12 |
| Comercial (context) | 687.27 | 733.82 | R$/MWh | excl. taxes | U13 / W13 |
| Média das Classes (context) | 635.88 | 683.91 | R$/MWh | excl. taxes | U22 / W22 |

Previous edition (Anuário 2025, `anuario-workbook-2025.xlsx`, sheet `Tabela 2.12`, SAMP accessed 24/04/2025): Residencial 2022 653.95 / 2024 695.24; Industrial 2022 605.62 / 2024 669.28. The 2024 values were revised slightly in the 2026 edition; 2022 unchanged. Use the 2026 edition (latest).

### Caveats
- **Class definition:** the EPE/ANEEL class is "Residencial" (the whole residential class in SAMP). It is not labelled "B1"; whether low-income (baixa renda) subclass is inside is not stated in the table (not verified). B1 is the residential low-voltage tariff group, and the MME Tabela 6 lists homologated B1 tariffs by distributor, not a national average.
- **Captive market only.** The tariffs are for the regulated captive market (mercado cativo). ANEEL's page says: "dados não contemplam mercados de suprimento e livre". Most large industrial load in Brazil is in the free market (ACL), so the Industrial figure covers captive industrial consumers only.
- The ANEEL raw data (SAMP open data, `dadosabertos.aneel.gov.br/dataset/samp`, annual CSVs of 293 to 371 MiB) could not be reached: direct TLS closed, and WARP SOCKS connect failed. The old ANEEL SSRS report (rap.aneel.gov.br … "Relatório Fornecimento") returns rsItemNotFound, and portalrelatorios.aneel.gov.br/luznatarifa/cativo returns HTTP 403 both direct and via WARP. EPE's table is the official published tabulation of that same SAMP data.
- **MME Informativo Tabela 7 is a single-month snapshot, not a calendar-year average**, and it prints no tax note. In the 2024 edition (PDF p.35) the table is headed "Dezembro - 2024": Residencial 692,63, Industrial 694,65. In the 2022 edition (PDF p.33) it is headed "Outubro - 2022": Residencial 632,62, Industrial 577,14. Both are filed as cross-checks only. Their tax basis is **not verified** from the table itself.
- No tax table was needed because the headline figures are tax-exclusive per the source note.
