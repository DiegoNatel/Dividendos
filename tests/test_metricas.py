#!/usr/bin/env python3
"""Testes das metricas de dividendos.

Roda com pytest ou direto: ``python tests/test_metricas.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dividendos import metricas  # noqa: E402
from dividendos.config import Config  # noqa: E402

ANO_ATUAL = pd.Timestamp.today().year


# ---------------------------------------------------------------------------
# Ajudantes
# ---------------------------------------------------------------------------

def _proventos(ticker: str, por_ano: dict[int, list[float]]) -> pd.DataFrame:
    linhas = []
    for ano, valores in por_ano.items():
        for k, valor in enumerate(valores):
            mes = min(12, 1 + int(k * 12 / max(len(valores), 1)))
            linhas.append({
                "ticker": ticker,
                "data": pd.Timestamp(year=ano, month=mes, day=15),
                "valor": valor,
                "tipo": "DIVIDENDO",
            })
    return pd.DataFrame(linhas)


def _precos(ticker: str, preco: float, anos: range) -> pd.DataFrame:
    datas = pd.date_range(f"{min(anos)}-01-31", f"{max(anos)}-12-31", freq="ME")
    return pd.DataFrame({"ticker": ticker, "data": datas, "fechamento": preco})


# ---------------------------------------------------------------------------
# Payback
# ---------------------------------------------------------------------------

def test_payback_sem_crescimento():
    # R$100 a acao, R$10 por ano: dez anos para devolver o preco.
    assert metricas.payback_com_crescimento(100, 10, 0.0) == 10.0


def test_payback_com_crescimento_e_mais_rapido():
    com = metricas.payback_com_crescimento(100, 10, 0.10)
    assert 7.0 < com < 7.5, com
    assert com < metricas.payback_com_crescimento(100, 10, 0.0)


def test_payback_respeita_o_teto_de_projecao():
    # Crescimento de 500% a.a. e cortado em CAGR_PROJECAO_MAX (20%).
    assert (metricas.payback_com_crescimento(100, 10, 5.0)
            == metricas.payback_com_crescimento(100, 10, 0.20))


def test_payback_sem_provento_e_indefinido():
    assert np.isnan(metricas.payback_com_crescimento(100, 0, 0.05))
    assert np.isnan(metricas.payback_com_crescimento(0, 10, 0.05))


def test_payback_inviavel_e_infinito():
    # R$0,10 por ano contra R$100: nao se paga dentro do horizonte maximo.
    assert metricas.payback_com_crescimento(100, 0.10, 0.0) == np.inf


def test_serie_acumulada_bate_com_o_payback():
    serie = metricas.serie_acumulada_payback(100, 10, 0.0, anos=12)
    assert serie.loc[serie["ano"] == 10, "acumulado"].iloc[0] == 100
    assert serie.loc[serie["ano"] == 10, "pct_do_preco"].iloc[0] == 100


# ---------------------------------------------------------------------------
# Crescimento
# ---------------------------------------------------------------------------

def test_cagr_de_serie_que_cresce_10_por_cento():
    serie = pd.Series([1.0, 1.1, 1.21, 1.331, 1.4641], index=range(2020, 2025))
    assert abs(metricas.calcular_cagr(serie) - 0.10) < 1e-9


def test_cagr_indefinido_quando_a_base_e_zero():
    serie = pd.Series([0.0, 1.0, 2.0], index=range(2022, 2025))
    assert np.isnan(metricas.calcular_cagr(serie))


def test_tendencia_ignora_provento_extraordinario_na_ponta():
    """O CAGR ponta a ponta se deixa enganar por um provento atipico; a
    tendencia log-linear, que usa todos os anos, nao."""
    serie = pd.Series([1.0, 1.05, 1.10, 1.15, 5.0], index=range(2021, 2026))
    assert metricas.calcular_cagr(serie) > 0.40          # distorcido
    assert metricas.calcular_tendencia(serie) < 0.40     # amortecido


def test_cagr_suavizado_usa_media_das_pontas():
    serie = pd.Series([1.0, 1.0, 2.0, 2.0], index=range(2022, 2026))
    # media inicial 1.0 -> media final 2.0 em 2 periodos = ~41,4% a.a.
    assert abs(metricas.calcular_cagr_suavizado(serie) - (2 ** 0.5 - 1)) < 1e-9


# ---------------------------------------------------------------------------
# Periodicidade
# ---------------------------------------------------------------------------

def test_periodicidade_trimestral():
    datas = pd.Series(pd.date_range("2021-01-15", periods=20, freq="QS"))
    pag = pd.Series([4, 4, 4, 4, 4], index=range(2021, 2026))
    rotulo, mediana, regularidade = metricas.classificar_periodicidade(pag, datas)
    assert rotulo == "trimestral"
    assert mediana == 4
    assert regularidade > 0.9


def test_periodicidade_anual():
    datas = pd.Series(pd.date_range("2021-06-15", periods=5, freq="YS"))
    pag = pd.Series([1] * 5, index=range(2021, 2026))
    rotulo, _, _ = metricas.classificar_periodicidade(pag, datas)
    assert rotulo == "anual"


def test_pagamento_baguncado_vira_irregular():
    datas = pd.Series(pd.to_datetime(
        ["2021-01-10", "2021-01-20", "2022-11-05", "2023-02-01", "2025-12-20"]
    ))
    pag = pd.Series([2, 1, 1, 1], index=[2021, 2022, 2023, 2025])
    rotulo, _, regularidade = metricas.classificar_periodicidade(pag, datas)
    assert "irregular" in rotulo
    assert regularidade < 0.35


# ---------------------------------------------------------------------------
# Analise ponta a ponta de um papel
# ---------------------------------------------------------------------------

def test_ticker_com_historico_curto_e_descartado():
    anos = range(ANO_ATUAL - 3, ANO_ATUAL)
    prov = _proventos("CURT3", {a: [1.0] for a in anos})
    prec = _precos("CURT3", 10.0, range(ANO_ATUAL - 6, ANO_ATUAL + 1))
    linha, _ = metricas.analisar_ticker("CURT3", prov, prec, ANO_ATUAL, 5)
    assert linha is None


def test_metricas_de_um_pagador_regular():
    """Preco fixo em R$10 e R$1,00/ano => DY de 10% e payback de 10 anos."""
    anos = range(ANO_ATUAL - 5, ANO_ATUAL)
    prov = _proventos("BOAS3", {a: [0.25] * 4 for a in anos})
    prec = _precos("BOAS3", 10.0, range(ANO_ATUAL - 8, ANO_ATUAL + 1))
    linha, serie = metricas.analisar_ticker("BOAS3", prov, prec, ANO_ATUAL, 5)

    assert linha is not None
    assert linha["anos_com_pagamento"] == 5
    assert linha["preco"] == 10.0
    assert abs(linha["dy_medio_5a_pct"] - 10.0) < 1e-6
    assert linha["periodicidade"] == "trimestral"
    assert linha["payback_media_anos"] == 10.0
    assert abs(linha["proventos_medio_5a"] - 1.0) < 1e-9
    # Cinco anos completos na serie, nenhum marcado como parcial.
    assert len(serie) == 5
    assert not serie["parcial"].any()


def test_ano_corrente_entra_como_parcial_e_fica_fora_das_medias():
    anos = range(ANO_ATUAL - 5, ANO_ATUAL)
    por_ano = {a: [1.0] for a in anos}
    por_ano[ANO_ATUAL] = [0.10]          # ano em curso, valor baixo
    prov = _proventos("PARC3", por_ano)
    prec = _precos("PARC3", 10.0, range(ANO_ATUAL - 8, ANO_ATUAL + 1))
    linha, serie = metricas.analisar_ticker("PARC3", prov, prec, ANO_ATUAL, 5)

    assert serie["parcial"].sum() == 1
    assert serie.loc[serie["parcial"], "ano"].iloc[0] == ANO_ATUAL
    # A media de 5 anos ignora o ano parcial: continua 10%, nao ~8,3%.
    assert abs(linha["dy_medio_5a_pct"] - 10.0) < 1e-6


def test_jcp_reduz_o_yield_liquido_estimado():
    anos = range(ANO_ATUAL - 5, ANO_ATUAL)
    prov = _proventos("JCPX3", {a: [1.0] for a in anos})
    prov["tipo"] = "JCP"                                  # 100% JCP
    prec = _precos("JCPX3", 10.0, range(ANO_ATUAL - 8, ANO_ATUAL + 1))
    linha, _ = metricas.analisar_ticker("JCPX3", prov, prec, ANO_ATUAL, 5)

    assert linha["pct_jcp"] == 100.0
    # 15% de IRRF sobre a totalidade do provento.
    assert abs(linha["dy_liquido_est_pct"] - linha["dy_atual_pct"] * 0.85) < 0.02


def test_analise_do_universo_filtra_e_ordena():
    anos = range(ANO_ATUAL - 5, ANO_ATUAL)
    prov = pd.concat([
        _proventos("ALTO3", {a: [2.0] for a in anos}),     # DY 20%
        _proventos("BAIX3", {a: [0.5] for a in anos}),     # DY 5%
        _proventos("CURT3", {a: [1.0] for a in list(anos)[-2:]}),  # so 2 anos
    ], ignore_index=True)
    prec = pd.concat([
        _precos(t, 10.0, range(ANO_ATUAL - 8, ANO_ATUAL + 1))
        for t in ("ALTO3", "BAIX3", "CURT3")
    ], ignore_index=True)

    tabela, series = metricas.analisar(prov, prec, Config(anos_janela=5))

    assert list(tabela["ticker"]) == ["ALTO3", "BAIX3"]   # CURT3 filtrado
    assert tabela["score"].between(0, 100).all()
    assert set(series["ticker"]) == {"ALTO3", "BAIX3"}


if __name__ == "__main__":
    testes = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    falhas = 0
    for teste in testes:
        try:
            teste()
            print(f"  ok    {teste.__name__}")
        except AssertionError as exc:
            falhas += 1
            print(f"  FALHA {teste.__name__}: {exc}")
    print(f"\n{len(testes) - falhas}/{len(testes)} testes passaram")
    sys.exit(1 if falhas else 0)
