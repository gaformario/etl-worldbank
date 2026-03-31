# etl_worldbank

## Visão geral

Este projeto implementa um pipeline ETL para coletar indicadores socioeconômicos da World Bank Data API v2, transformar os dados conforme as regras do enunciado e carregá-los em um banco PostgreSQL. O objetivo é consolidar uma base reexecutável e idempotente com dados de países reais dos grupos de renda `LIC`, `MIC` e `HIC`, cobrindo a série histórica de 2010 até o ano corrente.

Os indicadores obrigatórios tratados pelo pipeline são:

- `NY.GDP.PCAP.KD` - PIB per capita (USD constante de 2015)
- `SP.POP.TOTL` - População total
- `SH.XPD.CHEX.GD.ZS` - Gasto em saúde (% do PIB)
- `SE.XPD.TOTL.GD.ZS` - Gasto em educação (% do PIB)
- `EG.ELC.ACCS.ZS` - Acesso à eletricidade (% da população)

## Modelo de dados

Foi utilizada a abordagem ORM com `DeclarativeBase` no `load.py`. A escolha foi feita porque ela facilita a definição explícita das três entidades do enunciado, mantém o mapeamento entre código e banco legível e simplifica o `upsert` com `sqlalchemy.dialects.postgresql.insert`, sem abrir mão do controle transacional exigido.

### Diagrama textual

`countries (1) ----< wdi_facts >---- (1) indicators`

### Tabelas

| Tabela       | Finalidade                               | Chave primária                      | Chaves estrangeiras                                                               |
| ------------ | ---------------------------------------- | ----------------------------------- | --------------------------------------------------------------------------------- |
| `countries`  | Dimensão de países                       | `iso2_code`                         | Não possui                                                                        |
| `indicators` | Dimensão de indicadores                  | `indicator_code`                    | Não possui                                                                        |
| `wdi_facts`  | Fato histórico por país, indicador e ano | `(iso2_code, indicator_code, year)` | `iso2_code -> countries.iso2_code`, `indicator_code -> indicators.indicator_code` |

### Estrutura resumida

| Tabela       | Coluna           | Tipo            | Observação                             |
| ------------ | ---------------- | --------------- | -------------------------------------- |
| `countries`  | `iso2_code`      | `CHAR(2)`       | PK                                     |
| `countries`  | `iso3_code`      | `CHAR(3)`       | ISO alpha-3                            |
| `countries`  | `name`           | `VARCHAR(100)`  | Nome do país                           |
| `countries`  | `region`         | `VARCHAR(80)`   | Região em title-case                   |
| `countries`  | `income_group`   | `VARCHAR(60)`   | Normalizado para `LIC`, `MIC` ou `HIC` |
| `countries`  | `capital`        | `VARCHAR(80)`   | Capital                                |
| `countries`  | `longitude`      | `NUMERIC(9,4)`  | Longitude                              |
| `countries`  | `latitude`       | `NUMERIC(9,4)`  | Latitude                               |
| `indicators` | `indicator_code` | `VARCHAR(40)`   | PK                                     |
| `indicators` | `indicator_name` | `TEXT`          | Nome do indicador                      |
| `indicators` | `unit`           | `VARCHAR(30)`   | Unidade padronizada                    |
| `wdi_facts`  | `iso2_code`      | `CHAR(2)`       | PK/FK                                  |
| `wdi_facts`  | `indicator_code` | `VARCHAR(40)`   | PK/FK                                  |
| `wdi_facts`  | `year`           | `SMALLINT`      | PK                                     |
| `wdi_facts`  | `value`          | `NUMERIC(18,4)` | Nulo permitido                         |

## Regras de transformação

### T1 - Filtro de entidade

O pipeline descarta registros cujo código ISO2 não tenha exatamente 2 caracteres. Essa regra remove agregados regionais e outras entidades que não representam um país individual, preservando apenas países reais na dimensão e na fato.

### T2 - Limpeza de strings

Todos os campos textuais passam por `strip()`, strings vazias são convertidas para `None` e o nome da região é padronizado com `title()`. Isso reduz inconsistências, melhora a leitura dos dados e evita diferenças artificiais causadas por espaços ou capitalização irregular.

### T3 - Conversão de tipos

Os campos `year`, `value`, `latitude` e `longitude` são convertidos com funções seguras. Se houver falha de conversão, o valor final vira `None` em vez de interromper a execução do pipeline.

### T4 - Filtro temporal

Somente observações com ano entre `2010` e o ano corrente são mantidas. Essa regra limita o volume de dados ao escopo solicitado e evita o carregamento de séries históricas fora do intervalo exigido.

### T5 - Deduplicação

Antes da carga, o pipeline elimina duplicidades pela chave `(iso2_code, indicator_code, year)`, mantendo a ocorrência mais recente recebida durante a extração. A contagem de duplicatas removidas é registrada em log para auditoria e rastreabilidade.

## Como executar

### 1. Clonar o repositório

```powershell
git clone <url-do-repositorio>
cd <nome-da-pasta-do-repositorio>
```

### 2. Criar o arquivo de ambiente

Copie o arquivo de exemplo e preencha as variáveis com seus próprios valores:

```powershell
Copy-Item .env.example .env
```

Em seguida, edite o arquivo .env e complete os campos conforme seu ambiente. Se você quiser executar o ETL fora do container, altere `DB_HOST` para `localhost`. Para a execução recomendada com Docker Compose, mantenha `DB_HOST=db`.

### 3. Execução rápida em um único comando

```powershell
docker compose up --build etl
```

Esse comando sobe o PostgreSQL, espera o healthcheck ficar saudável e executa o pipeline na aplicação.

### 4. Fluxo recomendado para validação e reexecução

```powershell
docker compose up -d db
docker compose run --rm etl
```

Use o fluxo acima quando quiser manter o banco ativo para executar as queries de validação e reprocessar o ETL quantas vezes forem necessárias.

### 5. Encerrar os containers

```powershell
docker compose down
```

## Consultas de validação

Os comandos abaixo já estão prontos para execução em PowerShell usando os valores padrão do `.env.example`. Se você alterar `POSTGRES_USER` ou `POSTGRES_DB`, ajuste esses argumentos nos comandos.

### 1. Volume de países carregados

Query:

```sql
SELECT COUNT(*) FROM countries;
```

Comando:

```powershell
docker compose exec db psql -U wb_user -d worldbank -c "SELECT COUNT(*) FROM countries;"
```

Saída real após a primeira execução:

```text
 count
-------
   215
(1 row)
```

### 2. Distribuição por grupo de renda

Query:

```sql
SELECT income_group, COUNT(*) FROM countries GROUP BY income_group ORDER BY 2 DESC;
```

Comando:

```powershell
docker compose exec db psql -U wb_user -d worldbank -c "SELECT income_group, COUNT(*) FROM countries GROUP BY income_group ORDER BY 2 DESC;"
```

Saída real após a primeira execução:

```text
 income_group | count
--------------+-------
 MIC          |   104
 HIC          |    86
 LIC          |    25
(3 rows)
```

### 3. Volume e nulos por indicador

Query:

```sql
SELECT
    indicator_code,
    COUNT(*) AS obs,
    SUM(CASE WHEN value IS NULL THEN 1 ELSE 0 END) AS nulls
FROM wdi_facts
GROUP BY indicator_code;
```

Comando:

```powershell
docker compose exec db psql -U wb_user -d worldbank -c "SELECT indicator_code, COUNT(*) AS obs, SUM(CASE WHEN value IS NULL THEN 1 ELSE 0 END) AS nulls FROM wdi_facts GROUP BY indicator_code;"
```

Saída real após a primeira execução:

```text
  indicator_code   | obs  | nulls
-------------------+------+-------
 SE.XPD.TOTL.GD.ZS | 3440 |  1234
 NY.GDP.PCAP.KD    | 3440 |   356
 SP.POP.TOTL       | 3440 |   215
 SH.XPD.CHEX.GD.ZS | 3440 |   760
 EG.ELC.ACCS.ZS    | 3440 |   458
(5 rows)
```

### 4. PIB per capita para BR, US, CN, DE e NG

Query:

```sql
SELECT c.name, f.year, f.value
FROM wdi_facts f
JOIN countries c ON c.iso2_code = f.iso2_code
WHERE f.indicator_code = 'NY.GDP.PCAP.KD'
  AND c.iso2_code IN ('BR', 'US', 'CN', 'DE', 'NG')
ORDER BY c.name, f.year;
```

Comando:

```powershell
docker compose exec db psql -U wb_user -d worldbank -c "SELECT c.name, f.year, f.value FROM wdi_facts f JOIN countries c ON c.iso2_code = f.iso2_code WHERE f.indicator_code = 'NY.GDP.PCAP.KD' AND c.iso2_code IN ('BR', 'US', 'CN', 'DE', 'NG') ORDER BY c.name, f.year;"
```

Saída real após a primeira execução:

```text
     name      | year |   value
---------------+------+------------
 Brazil        | 2010 |  8792.6333
 Brazil        | 2011 |  9067.9921
 Brazil        | 2012 |  9167.4982
 Brazil        | 2013 |  9366.7382
 Brazil        | 2014 |  9338.3417
 Brazil        | 2015 |  8936.1956
 Brazil        | 2016 |  8577.8428
 Brazil        | 2017 |  8628.2521
 Brazil        | 2018 |  8722.3353
 Brazil        | 2019 |  8771.4395
 Brazil        | 2020 |  8435.0105
 Brazil        | 2021 |  8799.2284
 Brazil        | 2022 |  9032.0838
 Brazil        | 2023 |  9288.0259
 Brazil        | 2024 |  9566.7441
 Brazil        | 2025 |
 China         | 2010 |  5764.8653
 China         | 2011 |  6275.9096
 China         | 2012 |  6723.1944
 China         | 2013 |  7198.0688
 China         | 2014 |  7686.5779
 China         | 2015 |  8175.3329
 China         | 2016 |  8679.3770
 China         | 2017 |  9221.5140
 China         | 2018 |  9798.6529
 China         | 2019 | 10356.4804
 China         | 2020 | 10573.6420
 China         | 2021 | 11469.5707
 China         | 2022 | 11830.5984
 China         | 2023 | 12484.1579
 China         | 2024 | 13121.6770
 China         | 2025 |
 Germany       | 2010 | 38526.7371
 Germany       | 2011 | 40722.4849
 Germany       | 2012 | 40834.5088
 Germany       | 2013 | 40884.8927
 Germany       | 2014 | 41602.4661
 Germany       | 2015 | 41929.7549
 Germany       | 2016 | 42516.9337
 Germany       | 2017 | 43543.4807
 Germany       | 2018 | 43905.8550
 Germany       | 2019 | 44235.2659
 Germany       | 2020 | 42372.8727
 Germany       | 2021 | 44011.0195
 Germany       | 2022 | 44817.1316
 Germany       | 2023 | 44368.9920
 Germany       | 2024 | 44027.7632
 Germany       | 2025 |
 Nigeria       | 2010 |  2315.4668
 Nigeria       | 2011 |  2370.9766
 Nigeria       | 2012 |  2403.6539
 Nigeria       | 2013 |  2495.3411
 Nigeria       | 2014 |  2583.6156
 Nigeria       | 2015 |  2585.7336
 Nigeria       | 2016 |  2481.8149
 Nigeria       | 2017 |  2441.7124
 Nigeria       | 2018 |  2431.7786
 Nigeria       | 2019 |  2431.5353
 Nigeria       | 2020 |  2228.6863
 Nigeria       | 2021 |  2206.6641
 Nigeria       | 2022 |  2254.2908
 Nigeria       | 2023 |  2280.9193
 Nigeria       | 2024 |  2324.6488
 Nigeria       | 2025 |
 United States | 2010 | 52555.7695
 United States | 2011 | 52956.6630
 United States | 2012 | 53738.1477
 United States | 2013 | 54462.6252
 United States | 2014 | 55394.4510
 United States | 2015 | 56572.9189
 United States | 2016 | 57151.4708
 United States | 2017 | 58151.7021
 United States | 2018 | 59526.6657
 United States | 2019 | 60750.9899
 United States | 2020 | 59194.6665
 United States | 2021 | 62680.2504
 United States | 2022 | 63886.1317
 United States | 2023 | 65186.5977
 United States | 2024 | 66356.1707
 United States | 2025 |
(80 rows)
```

### 5. Idempotência da carga

#### 5.1 Contagem base de `wdi_facts`

Query:

```sql
SELECT COUNT(*) FROM wdi_facts;
```

Comando:

```powershell
docker compose exec db psql -U wb_user -d worldbank -c "SELECT COUNT(*) FROM wdi_facts;"
```

Saída real antes da reexecução:

```text
 count
-------
 17200
(1 row)
```

#### 5.2 Reexecutar o pipeline

Comando:

```powershell
docker compose run --rm etl
```

Saída real da segunda execução:

```text
[+] Creating 1/1
 ✔ Container etl_worldbank_db  Running                                                                                                    0.0s
2026-03-31 15:40:46,134 | INFO | __main__ | Starting World Bank ETL for indicators: NY.GDP.PCAP.KD, SP.POP.TOTL, SH.XPD.CHEX.GD.ZS, SE.XPD.TOTL.GD.ZS, EG.ELC.ACCS.ZS.
2026-03-31 15:40:46,416 | INFO | src.extract | Countries endpoint extracted successfully: 1 page(s), 296 record(s).
2026-03-31 15:40:46,876 | INFO | src.extract | Indicator NY.GDP.PCAP.KD extracted successfully: 1 page(s), 17556 record(s).
2026-03-31 15:40:47,274 | INFO | src.extract | Indicator SP.POP.TOTL extracted successfully: 1 page(s), 17556 record(s).
2026-03-31 15:40:47,658 | INFO | src.extract | Indicator SH.XPD.CHEX.GD.ZS extracted successfully: 1 page(s), 17556 record(s).
2026-03-31 15:40:48,016 | INFO | src.extract | Indicator SE.XPD.TOTL.GD.ZS extracted successfully: 1 page(s), 17556 record(s).
2026-03-31 15:40:48,393 | INFO | src.extract | Indicator EG.ELC.ACCS.ZS extracted successfully: 1 page(s), 17556 record(s).
2026-03-31 15:40:48,394 | INFO | src.transform | Country transformation finished: kept=215, dropped_non_country=0, dropped_income_scope=81.
2026-03-31 15:40:48,479 | INFO | src.transform | Indicator transformation finished: indicators=5, facts=17200, duplicates_removed=0.
2026-03-31 15:40:48,669 | INFO | src.load | Countries loaded with upsert: 215 row(s).
2026-03-31 15:40:48,672 | INFO | src.load | Indicators loaded with upsert: 5 row(s).
2026-03-31 15:40:50,946 | INFO | src.load | Facts loaded with upsert: 17200 row(s).
2026-03-31 15:40:50,946 | INFO | __main__ | ETL completed successfully. countries=215 | indicators=5 | facts=17200.
```

#### 5.3 Validar a contagem após a reexecução

Query:

```sql
SELECT COUNT(*) FROM wdi_facts;
```

Comando:

```powershell
docker compose exec db psql -U wb_user -d worldbank -c "SELECT COUNT(*) FROM wdi_facts;"
```

Saída real após a segunda execução:

```text
 count
-------
 17200
(1 row)
```

Observação esperada: a contagem antes e depois da reexecução deve ser idêntica, comprovando a idempotência do `upsert`.

## Decisões técnicas

O pipeline foi dividido em módulos separados para manter a responsabilidade de cada etapa clara: extração, transformação, carga e orquestração. Essa separação facilita testes manuais, leitura do código e manutenção.

A carga foi implementada com SQLAlchemy ORM e `postgresql.insert(...).on_conflict_do_update(...)` porque o enunciado exige `upsert` com SQLAlchemy e também exige rollback automático por transação. O uso de `with session.begin()` garante esse comportamento sem depender de SQL literal no `load.py`.

Na etapa de transformação, a normalização dos grupos de renda foi feita para consolidar `LMC` e `UMC` em `MIC`, atendendo diretamente ao escopo solicitado de `LIC`, `MIC` e `HIC`. Isso evita que o banco final fique com classificações mais detalhadas do que o necessário para a atividade.

As unidades dos indicadores foram padronizadas com base no enunciado, porque a API pode retornar `unit` vazio em várias séries. Dessa forma, a dimensão `indicators` fica consistente e alinhada ao que será consumido nas consultas de validação.

O projeto foi preparado para Docker Compose com `healthcheck`, `depends_on` por condição e volume persistente no PostgreSQL. Essa escolha reduz diferenças entre ambientes e facilita a reexecução do pipeline para demonstrar idempotência sem recriar o banco a cada teste.

Durante a carga da tabela `wdi_facts`, o `upsert` foi implementado em lotes menores em vez de um único comando gigante. Essa decisão evita excesso de parâmetros em uma única instrução SQL no PostgreSQL, mantém a inserção em lote exigida pelo enunciado e preserva a confiabilidade da carga para volumes maiores de observações históricas.
