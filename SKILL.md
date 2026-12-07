---
name: evtea-socioeconomia-relatorio
description: >-
  Gera o relatório socioeconômico completo (Item 3.1 do Manual EVTEA do DNIT,
  Quadros 3 a 27) para qualquer rodovia federal brasileira em Excel (.xlsx),
  CSV, Markdown e auditoria de completude, com delimitação automática da AII
  por contiguidade espacial e aplicação da regra de municípios > 100 mil hab.
---

# EVTEA Socioeconomia — Relatório Padrão DNIT (Quadros 3 a 27)

Skill global para gerar o levantamento socioeconômico oficial (Item 3.1 do *Anexo Relatório de Metodologia — Concepção do Estudo 13024169* do DNIT) para qualquer corredor rodoviário federal no Brasil.

## Escopo e Padrões Adotados

1. **Entregáveis Gerados:**
   - Planilha Excel formatada (`EVTEA_Socioeconomia_<rodovia>.xlsx`) com uma aba por quadro e aba `Sumário`.
   - Arquivos CSV individuais por quadro (`csv/quadro_03.csv` ... `csv/quadro_27.csv`, separador `;`, UTF-8 BOM).
   - Relatório consolidado em Markdown (`EVTEA_Socioeconomia_<rodovia>.md`).
   - Auditoria de completude (`relatorio_completude.csv`) contabilizando registros e eventuais valores `N/D`.
   - **Regra dos 100k na AII:** Se houver municípios na AII com população > 100.000 habitantes, gera automaticamente a aba extra `AII_Acima_100k` e o arquivo `csv/AII_100k_indicadores_completos.csv` com todos os indicadores exigidos para a AID.

2. **Delimitação Automática da AII:**
   - Utiliza **contiguidade espacial de 1ª ordem** (todos os municípios da UF que fazem divisa física com a AID) automaticamente quando não for fornecido um arquivo de AII específico.

3. **Série Temporal Oficial Automática (2010 ao ano consolidado mais recente):**
   - **População (Quadros 3, 4 e 26):** 2010 (Censo IBGE T202) a 2022 (Censo IBGE T9514).
   - **PIB e VABs Setoriais (Quadros 5 a 14):** 2010 a 2021 (IBGE SIDRA T5938 — último ano com VABs setoriais consolidados sem supressão).
   - **Renda per capita e IDHM (Quadros 15 a 18):** 2000 a 2010 (Atlas Brasil / PNUD via IPEA Data OData).
   - **Frota de Veículos (Quadros 19 a 21):** 2010 a 2021 (SENATRAN via IBGE Pesquisa 22).
   - **Produção Agrícola Municipal (Quadros 22 e 23):** 2010 a 2024 (IBGE PAM T5457).
   - **Balança Comercial (Quadros 24 e 25):** 2021 (MDIC Comex Stat `/cities` e `/general` em US$ FOB).

4. **Restrições Metodológicas Obrigatórias:**
   - **CAGR:** $\left(\frac{V_f}{V_i}\right)^{1/n} - 1$, exibido em formato brasileiro (`XX,XX%`); retorna `N/D` se $V_i \le 0$ ou dado inexistente.
   - **Quadro 27 (NCM de Cargas):** Exige microdados locais de pesquisa O/D da PNT (`--pnt-carga-csv`) com **expurgo obrigatório de caminhões vazios**. Caso não seja fornecido, não inventar dados — registrar formalmente como `❌ Ausente` no relatório de completude.

---

## Como Executar

O script CLI empacotado em `scripts/run_evtea_rodovia.py` aceita a AID por shapefile/GPKG, por códigos IBGE (7 dígitos) ou por nomes dos municípios.

### Opção A — A partir de códigos IBGE ou nomes de municípios da AID
```powershell
python "$HOME\.gemini\config\skills\evtea-socioeconomia-relatorio\scripts\run_evtea_rodovia.py" `
  --rodovia "BR-222/PA — SNV 222BPA0712 ao 222BPA0810" `
  --uf PA `
  --aid-nomes "Abel Figueiredo,Bom Jesus do Tocantins,Dom Eliseu,Marabá,Rondon do Pará" `
  --output-dir "output_evtea_BR222_PA"
```

### Opção B — A partir de Shapefile / GeoPackage da AID (e opcionalmente PNT para Quadro 27)
```powershell
python "$HOME\.gemini\config\skills\evtea-socioeconomia-relatorio\scripts\run_evtea_rodovia.py" `
  --rodovia "BR-158/290/RS" `
  --uf RS `
  --aid-gpkg "caminho/para/AID.gpkg" `
  --pnt-carga-csv "caminho/para/pnt_cargas.csv" `
  --output-dir "output_evtea_BR158_RS"
```

### Quando o usuário informar apenas trechos SNV (sem lista de municípios)
1. Baixe/consulte a malha SNV oficial do DNIT ou identifique os municípios interceptados pelo traçado do segmento SNV na UF informada.
2. Passe os códigos IBGE (`--aid-cods`) ou nomes (`--aid-nomes`) ou o arquivo espacial (`--aid-gpkg`) para `run_evtea_rodovia.py`.
3. Apresente ao usuário os links clicáveis para a planilha Excel, o relatório Markdown, a auditoria de completude e destaque os municípios da AII > 100k (se houver) e eventual pendência do Quadro 27.
