"""Montagem do documento final (Markdown + planilhas)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .graficos import _num


# ---------------------------------------------------------------------------
# Formatacao
# ---------------------------------------------------------------------------

# rotulo exibido -> (coluna, casas decimais, sufixo)
COLUNAS_COMPARATIVO = [
    ("Ticker", "ticker", None, ""),
    ("Preco (R$)", "preco", 2, ""),
    ("Proventos TTM/acao (R$)", "proventos_ttm", 3, ""),
    ("DY atual (%)", "dy_atual_pct", 2, ""),
    ("DY medio 5a (%)", "dy_medio_{j}a_pct", 2, ""),
    ("DY min-max 5a (%)", "_faixa_dy", None, ""),
    ("Payback s/ reinvestir (anos)", "payback_ttm_anos", 1, ""),
    ("Payback c/ crescimento (anos)", "payback_c_cresc_anos", 1, ""),
    ("CAGR proventos 5a (%)", "cagr_proventos_pct", 1, ""),
    ("Tendencia (%aa)", "tendencia_pct_aa", 1, ""),
    ("Periodicidade", "periodicidade", None, ""),
    ("Anos pagando", "anos_com_pagamento", 0, ""),
    ("Score", "score", 1, ""),
]


def _fmt(valor, casas: int | None, sufixo: str = "") -> str:
    if valor is None or (isinstance(valor, float) and not np.isfinite(valor)):
        return "-"
    if casas is None:
        return f"{valor}{sufixo}"
    if isinstance(valor, (int, np.integer)) and casas == 0:
        return f"{valor}{sufixo}"
    return f"{_num(float(valor), casas)}{sufixo}"


def tabela_markdown(tabela: pd.DataFrame, anos_janela: int, limite: int | None = None) -> str:
    """Converte a tabela comparativa em Markdown."""
    df = tabela.head(limite) if limite else tabela
    colunas = [
        (rot, col.format(j=anos_janela), casas, suf)
        for rot, col, casas, suf in COLUNAS_COMPARATIVO
    ]

    cabecalho = "| " + " | ".join(r for r, *_ in colunas) + " |"
    separador = "|" + "|".join("---" for _ in colunas) + "|"
    linhas = [cabecalho, separador]

    for _, reg in df.iterrows():
        celulas = []
        for _rot, col, casas, suf in colunas:
            if col == "_faixa_dy":
                celulas.append(
                    f"{_fmt(reg.get('dy_min_pct'), 1)} - {_fmt(reg.get('dy_max_pct'), 1)}"
                )
            else:
                celulas.append(_fmt(reg.get(col), casas, suf))
        linhas.append("| " + " | ".join(celulas) + " |")
    return "\n".join(linhas)


def _ranking(tabela: pd.DataFrame, coluna: str, titulo: str, sufixo: str,
             casas: int = 1, crescente: bool = False, n: int = 10) -> str:
    dados = tabela.dropna(subset=[coluna])
    dados = dados.nsmallest(n, coluna) if crescente else dados.nlargest(n, coluna)
    itens = [
        f"{i}. **{r['ticker']}** - {_fmt(r[coluna], casas)}{sufixo}"
        for i, (_, r) in enumerate(dados.iterrows(), 1)
    ]
    return f"**{titulo}**\n\n" + "\n".join(itens) + "\n"


# ---------------------------------------------------------------------------
# Documento
# ---------------------------------------------------------------------------

def metodologia(anos_janela: int) -> str:
    return f"""## Como os numeros foram calculados

| Metrica | Definicao |
|---|---|
| Ano de referencia | Ano da **data-com** do provento (e ela que define quem recebe) |
| Janela | Os ultimos **{anos_janela} anos-calendario completos**. O ano corrente entra so como informacao "parcial", fora das medias |
| Proventos | Dividendos **+** JCP, valor bruto anunciado, por acao |
| Preco do ano | Media dos fechamentos mensais do ano (nao o preco de 31/12, que dependeria de um pregao so) |
| DY do ano | Proventos do ano / preco medio do ano |
| DY atual (TTM) | Proventos dos ultimos 12 meses / preco de hoje |
| CAGR proventos | Crescimento composto ponta a ponta dentro da janela |
| Tendencia (%aa) | Crescimento anual por regressao log-linear sobre todos os anos - mais estavel que o CAGR quando cai um provento extraordinario na ponta |
| Payback s/ reinvestir | Preco / proventos TTM. Quantos anos os dividendos levam para devolver o preco pago, **sem** recomprar acoes e **sem** crescimento |
| Payback c/ crescimento | Mesma conta, mas o provento cresce pela tendencia historica (limitada a -10%/+20% a.a. para nao projetar absurdos) |
| Periodicidade | Mediana de pagamentos por ano. Marcada como "(irregular)" quando os intervalos entre pagamentos variam demais |
| Score | Ranking-percentil combinando renda (40%), crescimento (25%), consistencia (20%) e estabilidade do DY (15%) |

### O que estes numeros nao dizem

- **Payback e projecao, nao promessa.** A conta assume que a empresa continua
  pagando. Nenhuma delas e obrigada a isso.
- **DY alto costuma ser sintoma.** Yield sobe quando o preco cai. Um DY de 20%
  pode ser um provento extraordinario que nao se repete, ou um mercado
  precificando problema. Cruze sempre com a coluna de tendencia.
- **JCP e tributado.** Pessoa fisica paga 15% de IRRF sobre JCP; dividendo hoje
  e isento. A coluna `dy_liquido_est_pct` no CSV estima o efeito.
- **Nao ha ajuste de inflacao.** Os valores sao nominais.
- Isto e levantamento de dados historicos, nao recomendacao de investimento.
"""


def gerar_markdown(tabela: pd.DataFrame, series: pd.DataFrame, conf,
                   graficos: dict[str, Path]) -> str:
    j = conf.anos_janela
    col_dy = f"dy_medio_{j}a_pct"
    hoje = date.today().strftime("%d/%m/%Y")

    aviso = f"\n> {conf.rotulo}\n" if conf.rotulo else ""

    partes = [
        "# Analise de dividendos - acoes da B3",
        "",
        f"*Gerado em {hoje}*",
        aviso,
        f"""
Levantamento de **todas as acoes da B3 com pelo menos {conf.min_anos} anos-calendario
distribuindo proventos**. Para cada papel: quanto pagou por acao, como esse valor
evoluiu, com que frequencia paga, qual o yield e o historico dele, e em quantos anos
os dividendos devolvem o preco da acao sem reinvestimento.

## Panorama

| | |
|---|---|
| Papeis elegiveis | **{len(tabela)}** |
| Criterio | ao menos {conf.min_anos} dos ultimos {j} anos-calendario com provento |
| DY medio {j}a - mediana do grupo | {_fmt(tabela[col_dy].median(), 2)}% |
| DY medio {j}a - maior | {_fmt(tabela[col_dy].max(), 2)}% ({tabela.loc[tabela[col_dy].idxmax(), 'ticker']}) |
| Payback mediano (c/ crescimento) | {_fmt(tabela['payback_c_cresc_anos'].median(), 1)} anos |
| Pagam trimestralmente ou mais | {int(tabela['pagamentos_por_ano'].ge(3).sum())} papeis |
| Proventos em alta (tendencia > 0) | {int(tabela['tendencia_pct_aa'].gt(0).sum())} papeis |
""",
        f"![Distribuicao do DY](graficos/{graficos['distribuicao'].name})",
        "",
        "## Rankings",
        "",
        _ranking(tabela, col_dy, f"Maior DY medio de {j} anos", "%", 2),
        _ranking(tabela, "payback_c_cresc_anos",
                 "Menor payback - o dividendo devolve o preco mais rapido",
                 " anos", 1, crescente=True),
        _ranking(tabela, "tendencia_pct_aa",
                 "Proventos que mais crescem (tendencia anual)", "% a.a.", 1),
        _ranking(tabela, "score", "Melhor combinacao renda + crescimento + consistencia", "", 1),
        "",
        f"![Top DY medio](graficos/{graficos['top_dy'].name})",
        "",
        f"![Menor payback](graficos/{graficos['top_payback'].name})",
        "",
        "### Paga bem hoje x vem crescendo",
        "",
        "O quadrante superior direito - yield acima da mediana **e** provento em alta -",
        "e onde costuma estar o dividendo sustentavel. Yield alto com tendencia",
        "negativa (pontos vermelhos no alto) e o classico caso de armadilha.",
        "",
        f"![DY x crescimento](graficos/{graficos['dispersao'].name})",
        "",
        "### Consistencia ano a ano",
        "",
        f"![Mapa de DY](graficos/{graficos['mapa_dy'].name})",
        "",
        "### Periodicidade",
        "",
        f"![Periodicidade](graficos/{graficos['periodicidade'].name})",
        "",
    ]

    # --- alerta de armadilha ------------------------------------------------
    armadilhas = tabela[
        (tabela[col_dy] >= tabela[col_dy].quantile(0.75))
        & (tabela["tendencia_pct_aa"] < -5)
    ].nlargest(10, col_dy)
    if not armadilhas.empty:
        partes += [
            "## Atencao: yield alto com provento encolhendo",
            "",
            "Estes papeis aparecem bem no ranking de DY, mas o provento vem caindo.",
            "O yield alto pode ser reflexo de preco em queda ou de um provento",
            "extraordinario que ja passou.",
            "",
            "| Ticker | DY medio (%) | Tendencia (% a.a.) | Ultimo provento |",
            "|---|---|---|---|",
        ]
        for _, r in armadilhas.iterrows():
            partes.append(
                f"| {r['ticker']} | {_fmt(r[col_dy], 2)} | {_fmt(r['tendencia_pct_aa'], 1)} "
                f"| {r['ultimo_provento']} |"
            )
        partes.append("")

    # --- tabela comparativa --------------------------------------------------
    partes += [
        "## Tabela comparativa",
        "",
        f"Os {min(60, len(tabela))} primeiros por DY medio. A tabela completa"
        " ({} papeis) esta em `comparativo_dividendos.csv` e `.xlsx`.".format(len(tabela)),
        "",
        tabela_markdown(tabela, j, limite=60),
        "",
    ]

    # --- fichas individuais ---------------------------------------------------
    destaques = tabela.nlargest(conf.fichas_detalhadas, "score")
    partes += [
        "## Fichas individuais",
        "",
        f"Os {len(destaques)} papeis de maior score, um por um.",
        "",
    ]
    for _, reg in destaques.iterrows():
        ticker = reg["ticker"]
        chave = f"ficha_{ticker}"
        if chave not in graficos:
            continue
        serie = series[(series["ticker"] == ticker) & (~series["parcial"])].sort_values("ano")

        partes += [
            f"### {ticker}",
            "",
            f"- **Preco**: R$ {_fmt(reg['preco'], 2)} (em {reg['data_preco']})",
            f"- **Proventos nos ultimos 12 meses**: R$ {_fmt(reg['proventos_ttm'], 3)} por acao"
            f" - DY de {_fmt(reg['dy_atual_pct'], 2)}%",
            f"- **DY medio de {j} anos**: {_fmt(reg[col_dy], 2)}%"
            f" (variou entre {_fmt(reg['dy_min_pct'], 1)}% e {_fmt(reg['dy_max_pct'], 1)}%)",
            f"- **Periodicidade**: {reg['periodicidade']}"
            f" (~{_fmt(reg['pagamentos_por_ano'], 1)} pagamentos/ano)",
            f"- **Crescimento do provento**: CAGR {_fmt(reg['cagr_proventos_pct'], 1)}%"
            f" | tendencia {_fmt(reg['tendencia_pct_aa'], 1)}% a.a."
            f" | subiu em {int(reg['anos_de_alta'])} dos ultimos {j - 1} anos",
            f"- **Payback sem reinvestir**: {_fmt(reg['payback_ttm_anos'], 1)} anos no ritmo atual;"
            f" {_fmt(reg['payback_c_cresc_anos'], 1)} anos se mantiver o crescimento historico",
            f"- **Historico**: paga desde {reg['primeiro_provento']}"
            f" ({int(reg['anos_de_historico'])} anos com distribuicao)",
            "",
            "| Ano | Proventos/acao (R$) | Preco medio (R$) | DY (%) | Pagamentos |",
            "|---|---|---|---|---|",
        ]
        for _, a in serie.iterrows():
            partes.append(
                f"| {int(a['ano'])} | {_fmt(a['proventos'], 3)} | {_fmt(a['preco_medio'], 2)} "
                f"| {_fmt(a['dy_pct'], 2)} | {int(a['n_pagamentos'])} |"
            )
        partes += ["", f"![{ticker}](fichas/{graficos[chave].name})", ""]

    partes += ["", metodologia(j)]
    return "\n".join(partes)


def salvar(tabela: pd.DataFrame, series: pd.DataFrame, conf, graficos: dict[str, Path]) -> Path:
    """Escreve CSV, XLSX e o Markdown do relatorio."""
    conf.dir_saida.mkdir(parents=True, exist_ok=True)

    tabela.to_csv(conf.dir_saida / "comparativo_dividendos.csv", index=False)
    series.to_csv(conf.dir_saida / "series_anuais.csv", index=False)
    try:
        with pd.ExcelWriter(conf.dir_saida / "comparativo_dividendos.xlsx") as xls:
            tabela.to_excel(xls, sheet_name="comparativo", index=False)
            series.to_excel(xls, sheet_name="series_anuais", index=False)
    except Exception as exc:
        print(f"  ! xlsx nao gerado ({exc}); csv esta disponivel")

    caminho = conf.dir_saida / "relatorio.md"
    caminho.write_text(gerar_markdown(tabela, series, conf, graficos), encoding="utf-8")
    print(f"Relatorio escrito em {caminho}")
    return caminho
