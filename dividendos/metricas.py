"""Calculo das metricas de dividendos por acao.

Convencoes adotadas (valem para o relatorio inteiro):

* **Ano de referencia**: o ano da *data-com*. E ela que define quem recebe o
  provento, entao e a data que o mercado usa para montar o yield do ano.
* **Janela de analise**: os ultimos ``ANOS_JANELA`` anos-calendario
  *completos*. O ano corrente fica de fora das medias e do CAGR porque ainda
  esta pela metade e puxaria os numeros para baixo.
* **Preco do ano**: media dos fechamentos mensais daquele ano. Usar o preco de
  31/12 deixaria o DY refem de um unico pregao.
* **DY do ano** = proventos do ano / preco medio do ano.
* **DY atual (TTM)** = proventos dos ultimos 12 meses / preco de hoje.
* **Proventos** = dividendos + JCP, sempre no valor bruto anunciado. O JCP
  ainda sofre 15% de IRRF na pessoa fisica; por isso tambem publicamos uma
  estimativa liquida quando a fonte separa os dois tipos.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as cfg


# ---------------------------------------------------------------------------
# Blocos auxiliares
# ---------------------------------------------------------------------------

def _preco_medio_por_ano(precos_ticker: pd.DataFrame) -> pd.Series:
    """Media dos fechamentos de cada ano."""
    if precos_ticker.empty:
        return pd.Series(dtype=float)
    s = precos_ticker.set_index("data")["fechamento"]
    return s.groupby(s.index.year).mean()


def _proventos_por_ano(prov_ticker: pd.DataFrame) -> pd.Series:
    if prov_ticker.empty:
        return pd.Series(dtype=float)
    return prov_ticker.groupby(prov_ticker["data"].dt.year)["valor"].sum()


def _pagamentos_por_ano(prov_ticker: pd.DataFrame) -> pd.Series:
    if prov_ticker.empty:
        return pd.Series(dtype=float)
    return prov_ticker.groupby(prov_ticker["data"].dt.year)["valor"].size()


def classificar_periodicidade(pagamentos_por_ano: pd.Series, datas: pd.Series) -> tuple[str, float, float]:
    """Rotula a frequencia de pagamento.

    Devolve (rotulo, mediana de pagamentos/ano, regularidade 0-1).

    A regularidade sai do coeficiente de variacao dos intervalos entre
    pagamentos: intervalos parecidos => calendario previsivel => perto de 1.
    """
    if pagamentos_por_ano.empty:
        return "sem historico", 0.0, 0.0

    mediana = float(pagamentos_por_ano.median())

    if mediana >= 10:
        rotulo = "mensal"
    elif mediana >= 6:
        rotulo = "bimestral"
    elif mediana >= 3:
        rotulo = "trimestral"
    elif mediana >= 2:
        rotulo = "semestral"
    elif mediana >= 1:
        rotulo = "anual"
    else:
        rotulo = "esporadico"

    regularidade = 0.0
    if len(datas) >= 3:
        intervalos = datas.sort_values().diff().dt.days.dropna()
        intervalos = intervalos[intervalos > 0]
        if len(intervalos) >= 2 and intervalos.mean() > 0:
            cv = float(intervalos.std() / intervalos.mean())
            regularidade = float(max(0.0, min(1.0, 1 - cv)))

    # Pagou em quase todo ano da janela, mas de forma irregular? Avisa.
    if regularidade < 0.35 and rotulo not in ("sem historico", "esporadico"):
        rotulo = f"{rotulo} (irregular)"

    return rotulo, mediana, regularidade


def calcular_cagr(serie: pd.Series) -> float:
    """CAGR ponta a ponta de uma serie anual."""
    serie = serie.dropna()
    if len(serie) < 2:
        return np.nan
    inicio, fim = float(serie.iloc[0]), float(serie.iloc[-1])
    periodos = len(serie) - 1
    if inicio <= 0 or fim <= 0:
        return np.nan
    return (fim / inicio) ** (1 / periodos) - 1


def calcular_cagr_suavizado(serie: pd.Series) -> float:
    """CAGR usando a media de 2 anos em cada ponta.

    Proventos extraordinarios sao comuns na B3 e detonam o CAGR ponta a ponta
    quando calham de cair no primeiro ou no ultimo ano da janela. Suavizar as
    pontas tira boa parte desse ruido.
    """
    serie = serie.dropna()
    if len(serie) < 4:
        return calcular_cagr(serie)
    inicio = float(serie.iloc[:2].mean())
    fim = float(serie.iloc[-2:].mean())
    periodos = len(serie) - 2
    if inicio <= 0 or fim <= 0 or periodos <= 0:
        return np.nan
    return (fim / inicio) ** (1 / periodos) - 1


def calcular_tendencia(serie: pd.Series) -> float:
    """Crescimento anual implicito por regressao log-linear.

    Usa todos os pontos (nao so as pontas), entao e a medida mais estavel de
    "esse dividendo vem crescendo?". Anos zerados sao ignorados.
    """
    serie = serie.dropna()
    serie = serie[serie > 0]
    if len(serie) < 3:
        return np.nan
    x = np.asarray(serie.index, dtype=float)
    y = np.log(np.asarray(serie.to_numpy(), dtype=float))
    coef = np.polyfit(x, y, 1)[0]
    return float(np.exp(coef) - 1)


def payback_com_crescimento(preco: float, provento_base: float, crescimento: float) -> float:
    """Anos ate os proventos acumulados igualarem o preco pago.

    Sem reinvestimento: o dinheiro recebido nao volta para a acao, so vai
    somando. O provento cresce a taxa ``crescimento`` ao ano.
    """
    if not np.isfinite(preco) or preco <= 0:
        return np.nan
    if not np.isfinite(provento_base) or provento_base <= 0:
        return np.nan

    g = 0.0 if not np.isfinite(crescimento) else float(
        np.clip(crescimento, cfg.CAGR_PROJECAO_MIN, cfg.CAGR_PROJECAO_MAX)
    )

    acumulado = 0.0
    provento = provento_base
    for ano in range(1, cfg.PAYBACK_MAXIMO_ANOS + 1):
        anterior = acumulado
        acumulado += provento
        if acumulado >= preco:
            # Interpola dentro do ano em que o acumulado cruza o preco.
            falta = preco - anterior
            return round(ano - 1 + falta / provento, 2)
        provento *= 1 + g
    return np.inf


def serie_acumulada_payback(preco: float, provento_base: float, crescimento: float,
                            anos: int = 30) -> pd.DataFrame:
    """Projecao ano a ano do provento acumulado (base do grafico de payback)."""
    g = 0.0 if not np.isfinite(crescimento) else float(
        np.clip(crescimento, cfg.CAGR_PROJECAO_MIN, cfg.CAGR_PROJECAO_MAX)
    )
    linhas, acumulado, provento = [], 0.0, float(provento_base or 0.0)
    for ano in range(1, anos + 1):
        acumulado += provento
        linhas.append({"ano": ano, "provento": provento, "acumulado": acumulado,
                       "pct_do_preco": 100 * acumulado / preco if preco else np.nan})
        provento *= 1 + g
    return pd.DataFrame(linhas)


# ---------------------------------------------------------------------------
# Metricas de um papel
# ---------------------------------------------------------------------------

def analisar_ticker(ticker: str, prov: pd.DataFrame, prec: pd.DataFrame,
                    ano_corrente: int, anos_janela: int) -> tuple[dict | None, pd.DataFrame]:
    """Metricas de um papel. Devolve (linha da tabela, serie anual)."""
    prov = prov.sort_values("data")
    prec = prec.sort_values("data")

    prov_ano = _proventos_por_ano(prov)
    pag_ano = _pagamentos_por_ano(prov)
    preco_ano = _preco_medio_por_ano(prec)

    # Janela: os N ultimos anos completos.
    ano_fim = ano_corrente - 1
    ano_ini = ano_fim - anos_janela + 1
    anos_janela_idx = list(range(ano_ini, ano_fim + 1))

    prov_janela = prov_ano.reindex(anos_janela_idx).fillna(0.0)
    pag_janela = pag_ano.reindex(anos_janela_idx).fillna(0)
    preco_janela = preco_ano.reindex(anos_janela_idx)

    anos_com_pagamento = int((prov_janela > 0).sum())
    if anos_com_pagamento < cfg.MIN_ANOS_COM_PAGAMENTO:
        return None, pd.DataFrame()

    preco_atual = float(prec["fechamento"].iloc[-1]) if not prec.empty else np.nan
    data_preco = prec["data"].iloc[-1] if not prec.empty else pd.NaT

    # --- proventos dos ultimos 12 meses -----------------------------------
    corte_ttm = (prov["data"].max() if not prov.empty else pd.Timestamp.today())
    corte_ttm = max(pd.Timestamp.today().normalize(), corte_ttm) - pd.DateOffset(months=12)
    proventos_ttm = float(prov.loc[prov["data"] > corte_ttm, "valor"].sum())

    # --- yield -------------------------------------------------------------
    dy_janela = (prov_janela / preco_janela * 100).replace([np.inf, -np.inf], np.nan)
    dy_medio = float(dy_janela.mean(skipna=True))
    dy_mediano = float(dy_janela.median(skipna=True))
    dy_min = float(dy_janela.min(skipna=True))
    dy_max = float(dy_janela.max(skipna=True))
    dy_desvio = float(dy_janela.std(skipna=True))
    dy_atual = 100 * proventos_ttm / preco_atual if preco_atual and preco_atual > 0 else np.nan

    # --- crescimento -------------------------------------------------------
    cagr = calcular_cagr(prov_janela)
    cagr_suave = calcular_cagr_suavizado(prov_janela)
    tendencia = calcular_tendencia(prov_janela)
    variacoes = prov_janela.diff().dropna()
    anos_de_alta = int((variacoes > 0).sum())

    # Sequencia atual de anos sem corte no provento (>= ano anterior).
    streak = 0
    for delta in reversed(variacoes.tolist()):
        if delta >= 0:
            streak += 1
        else:
            break

    # --- periodicidade ------------------------------------------------------
    prov_recente = prov[prov["data"].dt.year.isin(anos_janela_idx)]
    periodicidade, pag_mediana, regularidade = classificar_periodicidade(
        pag_janela[pag_janela > 0], prov_recente["data"]
    )

    # --- payback ------------------------------------------------------------
    media_prov = float(prov_janela.mean())
    base_payback = proventos_ttm if proventos_ttm > 0 else media_prov
    payback_ttm = preco_atual / proventos_ttm if proventos_ttm > 0 else np.nan
    payback_media = preco_atual / media_prov if media_prov > 0 else np.nan
    payback_cresc = payback_com_crescimento(preco_atual, base_payback, tendencia)

    # --- composicao JCP x dividendo ----------------------------------------
    total_recente = float(prov_recente["valor"].sum())
    valor_jcp = float(prov_recente.loc[prov_recente["tipo"] == "JCP", "valor"].sum())
    classificado = bool((prov_recente["tipo"] != "NAO_CLASSIFICADO").any())
    pct_jcp = 100 * valor_jcp / total_recente if total_recente > 0 and classificado else np.nan
    # JCP paga 15% de IRRF na fonte para pessoa fisica; dividendo e isento.
    dy_liquido = (
        dy_atual * (1 - cfg.IRRF_JCP * (pct_jcp / 100)) if np.isfinite(pct_jcp) and np.isfinite(dy_atual)
        else dy_atual
    )

    linha = {
        "ticker": ticker,
        "preco": round(preco_atual, 2) if np.isfinite(preco_atual) else np.nan,
        "data_preco": data_preco.date() if pd.notna(data_preco) else None,
        "proventos_ttm": round(proventos_ttm, 4),
        "dy_atual_pct": round(dy_atual, 2) if np.isfinite(dy_atual) else np.nan,
        "dy_liquido_est_pct": round(dy_liquido, 2) if np.isfinite(dy_liquido) else np.nan,
        f"dy_medio_{anos_janela}a_pct": round(dy_medio, 2) if np.isfinite(dy_medio) else np.nan,
        f"dy_mediano_{anos_janela}a_pct": round(dy_mediano, 2) if np.isfinite(dy_mediano) else np.nan,
        "dy_min_pct": round(dy_min, 2) if np.isfinite(dy_min) else np.nan,
        "dy_max_pct": round(dy_max, 2) if np.isfinite(dy_max) else np.nan,
        "dy_desvio_pp": round(dy_desvio, 2) if np.isfinite(dy_desvio) else np.nan,
        f"proventos_medio_{anos_janela}a": round(media_prov, 4),
        f"proventos_total_{anos_janela}a": round(float(prov_janela.sum()), 4),
        "payback_ttm_anos": round(payback_ttm, 1) if np.isfinite(payback_ttm) else np.nan,
        "payback_media_anos": round(payback_media, 1) if np.isfinite(payback_media) else np.nan,
        "payback_c_cresc_anos": (
            round(payback_cresc, 1) if np.isfinite(payback_cresc) else np.nan
        ),
        "cagr_proventos_pct": round(100 * cagr, 1) if np.isfinite(cagr) else np.nan,
        "cagr_suavizado_pct": round(100 * cagr_suave, 1) if np.isfinite(cagr_suave) else np.nan,
        "tendencia_pct_aa": round(100 * tendencia, 1) if np.isfinite(tendencia) else np.nan,
        "anos_com_pagamento": anos_com_pagamento,
        "anos_de_alta": anos_de_alta,
        "sequencia_sem_corte": streak,
        "periodicidade": periodicidade,
        "pagamentos_por_ano": round(pag_mediana, 1),
        "regularidade": round(regularidade, 2),
        "pct_jcp": round(pct_jcp, 1) if np.isfinite(pct_jcp) else np.nan,
        "primeiro_provento": prov["data"].min().date() if not prov.empty else None,
        "ultimo_provento": prov["data"].max().date() if not prov.empty else None,
        "anos_de_historico": (
            int(prov["data"].dt.year.nunique()) if not prov.empty else 0
        ),
    }

    serie = pd.DataFrame(
        {
            "ticker": ticker,
            "ano": anos_janela_idx,
            "proventos": prov_janela.to_numpy(),
            "preco_medio": preco_janela.to_numpy(),
            "dy_pct": dy_janela.to_numpy(),
            "n_pagamentos": pag_janela.to_numpy(),
        }
    )

    # O ano corrente entra na serie apenas como informacao (marcado como parcial).
    if ano_corrente in prov_ano.index:
        serie = pd.concat(
            [
                serie,
                pd.DataFrame(
                    [{
                        "ticker": ticker,
                        "ano": ano_corrente,
                        "proventos": float(prov_ano.get(ano_corrente, 0.0)),
                        "preco_medio": float(preco_ano.get(ano_corrente, np.nan)),
                        "dy_pct": (
                            100 * float(prov_ano.get(ano_corrente, 0.0))
                            / float(preco_ano.get(ano_corrente, np.nan))
                            if np.isfinite(float(preco_ano.get(ano_corrente, np.nan)))
                            else np.nan
                        ),
                        "n_pagamentos": int(pag_ano.get(ano_corrente, 0)),
                    }]
                ),
            ],
            ignore_index=True,
        )
    serie["parcial"] = serie["ano"] == ano_corrente
    return linha, serie


# ---------------------------------------------------------------------------
# Metricas do universo
# ---------------------------------------------------------------------------

def pontuar(tabela: pd.DataFrame, anos_janela: int) -> pd.DataFrame:
    """Score 0-100 combinando renda, consistencia, crescimento e estabilidade.

    E um ordenador, nao uma recomendacao: pesa quatro coisas que costumam
    importar para quem vive de dividendo, cada uma normalizada pelo ranking
    percentual dentro do proprio universo analisado.
    """
    t = tabela.copy()

    def pct_rank(col: str, invertido: bool = False) -> pd.Series:
        if col not in t.columns:
            return pd.Series(0.5, index=t.index)
        s = pd.to_numeric(t[col], errors="coerce")
        r = s.rank(pct=True, na_option="bottom")
        return 1 - r if invertido else r

    componentes = {
        # Quanto paga (peso maior: e o objetivo declarado da carteira).
        "renda": 0.40 * pct_rank(f"dy_medio_{anos_janela}a_pct"),
        # Paga sempre? Sequencia sem corte + anos pagos.
        "consistencia": 0.20 * (
            pct_rank("sequencia_sem_corte") * 0.5 + pct_rank("regularidade") * 0.5
        ),
        # O provento cresce?
        "crescimento": 0.25 * pct_rank("tendencia_pct_aa"),
        # Yield estavel vale mais que yield que pula (desvio menor = melhor).
        "estabilidade": 0.15 * pct_rank("dy_desvio_pp", invertido=True),
    }
    t["score"] = round(100 * sum(componentes.values()), 1)
    return t


def analisar(proventos: pd.DataFrame, precos: pd.DataFrame, conf) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Roda a analise no universo inteiro.

    Devolve (tabela comparativa, series anuais) apenas com os papeis que
    cumprem o criterio de ``MIN_ANOS_COM_PAGAMENTO`` anos distribuindo.
    """
    ano_corrente = pd.Timestamp.today().year
    tickers = sorted(set(proventos["ticker"]) & set(precos["ticker"]))

    linhas, series = [], []
    descartados = 0
    for ticker in tickers:
        prov = proventos[proventos["ticker"] == ticker]
        prec = precos[precos["ticker"] == ticker]
        if prec.empty:
            descartados += 1
            continue
        linha, serie = analisar_ticker(ticker, prov, prec, ano_corrente, conf.anos_janela)
        if linha is None:
            descartados += 1
            continue
        linhas.append(linha)
        series.append(serie)

    if not linhas:
        return pd.DataFrame(), pd.DataFrame()

    tabela = pd.DataFrame(linhas)
    tabela = pontuar(tabela, conf.anos_janela)
    tabela = tabela.sort_values(
        f"dy_medio_{conf.anos_janela}a_pct", ascending=False
    ).reset_index(drop=True)

    print(
        f"Elegiveis: {len(tabela)} papeis com >= {conf.min_anos} anos de proventos "
        f"| descartados: {descartados}"
    )
    return tabela, pd.concat(series, ignore_index=True)
