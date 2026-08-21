# Análise de dividendos — ações da B3

Levanta **todas as ações da bolsa brasileira com pelo menos 5 anos-calendário
distribuindo proventos** e monta um documento comparativo com gráficos.

Para cada papel o estudo responde:

- quanto foi **distribuído por ação**, ano a ano;
- se esse valor **vem crescendo** (CAGR, tendência log-linear, anos de alta,
  sequência sem corte);
- com que **periodicidade** paga (mensal, trimestral, semestral, anual — e se o
  calendário é regular);
- qual o **dividend yield** atual e o **histórico de yield** ano a ano;
- em **quantos anos os dividendos pagam a própria ação**, sem reinvestir o
  provento.

## Instalação

```bash
pip install -r requirements.txt
```

## Uso

```bash
# universo inteiro da B3 (o caminho normal)
python main.py

# sem cadastrar token em lugar nenhum
python main.py --fonte yfinance

# só alguns papéis
python main.py --tickers BRSR6 CXSE3 BRAP4 CMIN3 AURE3

# reprocessa o último download sem bater na rede de novo
python main.py --fonte cache
```

A coleta do universo completo leva alguns minutos — são centenas de papéis, com
pausa entre requisições para não tomar bloqueio do provedor.

### Fontes de dados

| Fonte | Token | Observação |
|---|---|---|
| `brapi` (padrão) | `BRAPI_TOKEN` opcional | Melhor qualidade: separa **JCP de dividendo** e usa a **data-com** |
| `yfinance` | não precisa | Funciona sem cadastro, mas joga JCP e dividendo no mesmo balde |
| `cache` | — | Relê os CSVs já baixados em `dados/` |

Se a brapi recusar a requisição por falta de token, o script **troca sozinho
para o yfinance** e recomeça a coleta.

```bash
export BRAPI_TOKEN=seu_token   # opcional, melhora os dados
```

## Saídas

```
saida/
├── relatorio.md                    # o documento
├── comparativo_dividendos.csv      # tabela completa, 30 colunas
├── comparativo_dividendos.xlsx     # a mesma coisa em planilha
├── series_anuais.csv               # provento, preço, DY e nº de pagamentos por ano
├── graficos/
│   ├── top_dy_medio.png
│   ├── top_payback.png
│   ├── dy_vs_crescimento.png       # quadrantes: paga bem x vem crescendo
│   ├── distribuicao_dy.png
│   ├── periodicidade.png
│   └── mapa_dy_por_ano.png         # consistência do yield, ano a ano
└── fichas/
    └── ficha_TICKER.png            # proventos, DY e curva de payback do papel
```

## Como os números são calculados

| Métrica | Definição |
|---|---|
| Ano de referência | Ano da **data-com** (é ela que define quem recebe o provento) |
| Janela | Os últimos **5 anos-calendário completos**. O ano corrente entra na série marcado como "parcial" e fica **fora** das médias e do CAGR |
| Proventos | Dividendos **+** JCP, valor bruto anunciado, por ação |
| Preço do ano | Média dos fechamentos mensais (não o preço de 31/12, que dependeria de um pregão só) |
| DY do ano | Proventos do ano ÷ preço médio do ano |
| DY atual (TTM) | Proventos dos últimos 12 meses ÷ preço de hoje |
| CAGR proventos | Crescimento composto ponta a ponta dentro da janela |
| Tendência (% a.a.) | Crescimento anual por regressão log-linear sobre **todos** os anos — mais estável que o CAGR quando cai um provento extraordinário na ponta |
| **Payback s/ reinvestir** | Preço ÷ proventos TTM. Anos para o dividendo devolver o preço pago, **sem** recomprar ações |
| **Payback c/ crescimento** | Mesma conta com o provento crescendo pela tendência histórica (limitada a −10%/+20% a.a. para não projetar absurdos) |
| Periodicidade | Mediana de pagamentos por ano; marcada `(irregular)` quando os intervalos variam demais |
| Score | Ranking-percentil combinando renda (40%), crescimento (25%), consistência (20%) e estabilidade do DY (15%) |

### Ressalvas

- **Payback é projeção, não promessa.** A conta assume que a empresa continua
  pagando. Nenhuma delas é obrigada a isso.
- **DY alto costuma ser sintoma.** Yield sobe quando o preço cai. Um DY de 20%
  pode ser provento extraordinário que não se repete, ou o mercado precificando
  problema. O relatório tem uma seção dedicada a esses casos.
- **JCP é tributado.** Pessoa física paga 15% de IRRF sobre JCP; dividendo hoje
  é isento. A coluna `dy_liquido_est_pct` estima o efeito quando a fonte
  distingue os dois.
- **Valores nominais**, sem ajuste de inflação.
- Isto é levantamento de dados históricos, **não recomendação de investimento**.

## Estrutura

```
dividendos/
├── config.py      # parâmetros da análise
├── universo.py    # tickers da B3 (fallback quando a API não responde)
├── coleta.py      # brapi / yfinance / cache -> proventos + preços
├── metricas.py    # todo o cálculo
├── graficos.py    # matplotlib
└── relatorio.py   # monta o Markdown e as planilhas
```

## Testes

```bash
python tests/test_metricas.py    # 18 testes da matemática
python tests/test_coleta.py      # 12 testes de parsing e limpeza
```

Para exercitar o pipeline inteiro sem internet:

```bash
python tests/gerar_fixture.py                                   # dados SINTÉTICOS
python main.py --fonte cache --dados dados/exemplo_sintetico \
               --saida saida_demo --rotulo "DADOS SINTÉTICOS"
```

> Os dados gerados por `tests/gerar_fixture.py` são **inventados** por um
> gerador pseudoaleatório com semente fixa. Servem só para testar o código —
> não são cotações nem proventos reais.
