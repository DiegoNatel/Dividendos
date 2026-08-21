#!/usr/bin/env python3
"""Testes de parsing e limpeza da coleta.

Nao tocam a rede: usam payloads no formato que a brapi devolve.
Roda com pytest ou direto: ``python tests/test_coleta.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dividendos import coleta  # noqa: E402
from dividendos.universo import eh_acao_b3, normalizar  # noqa: E402

PAYLOAD_BRAPI = {
    "symbol": "TESTE3",
    "regularMarketPrice": 20.50,
    "historicalDataPrice": [
        {"date": 1609459200, "close": 11.50, "adjustedClose": 10.20},   # 2021-01-01
        {"date": 1640995200, "close": 13.75, "adjustedClose": 12.90},   # 2022-01-01
        {"date": 1672531200, "close": None, "adjustedClose": None},     # buraco
    ],
    "dividendsData": {
        "cashDividends": [
            {
                "paymentDate": "2025-03-10", "rate": 0.25, "label": "DIVIDENDO",
                "lastDatePrior": "2025-02-20", "relatedTo": "4o trimestre/2024",
            },
            {
                "paymentDate": "2025-06-12", "rate": 0.30,
                "label": "JRS CAP PROPRIO", "lastDatePrior": "2025-05-20",
            },
            {   # sem data util: tem de ser descartado
                "paymentDate": None, "rate": 0.10, "label": "DIVIDENDO",
                "lastDatePrior": None, "approvedOn": None,
            },
        ]
    },
}


def test_brapi_separa_jcp_de_dividendo():
    df = coleta._proventos_brapi("TESTE3", PAYLOAD_BRAPI)
    assert list(df["tipo"]) == ["DIVIDENDO", "JCP"]


def test_brapi_usa_a_data_com_e_nao_a_data_de_pagamento():
    df = coleta._limpar_proventos(coleta._proventos_brapi("TESTE3", PAYLOAD_BRAPI))
    # lastDatePrior (data-com) tem prioridade sobre paymentDate.
    assert list(df["data"].dt.strftime("%Y-%m-%d")) == ["2025-02-20", "2025-05-20"]


def test_brapi_descarta_evento_sem_data():
    df = coleta._proventos_brapi("TESTE3", PAYLOAD_BRAPI)
    assert len(df) == 2                       # o terceiro evento caiu fora


def test_brapi_ignora_fechamento_nulo_e_anexa_o_preco_de_hoje():
    df = coleta._precos_brapi("TESTE3", PAYLOAD_BRAPI)
    assert df["fechamento"].notna().all()
    assert len(df) == 3                       # 2 pontos validos + cotacao atual
    assert df["fechamento"].iloc[-1] == 20.50


def test_payload_vazio_nao_quebra():
    assert coleta._proventos_brapi("X", {}).empty
    assert coleta._precos_brapi("X", {}).empty


def test_limpeza_remove_duplicata_e_valor_irrisorio():
    bruto = pd.DataFrame([
        {"ticker": "A3", "data": "2024-05-10", "valor": 1.0, "tipo": "DIVIDENDO"},
        {"ticker": "A3", "data": "2024-05-10", "valor": 1.0, "tipo": "DIVIDENDO"},  # dup
        {"ticker": "A3", "data": "2024-08-10", "valor": 0.00001, "tipo": "DIVIDENDO"},
        {"ticker": "A3", "data": "data ruim", "valor": 2.0, "tipo": "DIVIDENDO"},
    ])
    df = coleta._limpar_proventos(bruto)
    assert len(df) == 1
    assert df["valor"].iloc[0] == 1.0


def test_limpeza_de_precos_descarta_zero_e_ordena():
    bruto = pd.DataFrame([
        {"ticker": "A3", "data": "2024-03-01", "fechamento": 12.0},
        {"ticker": "A3", "data": "2024-01-01", "fechamento": 10.0},
        {"ticker": "A3", "data": "2024-02-01", "fechamento": 0.0},     # invalido
    ])
    df = coleta._limpar_precos(bruto)
    assert list(df["fechamento"]) == [10.0, 12.0]


def test_cache_ida_e_volta(tmp_path=None):
    destino = Path(tmp_path or "/tmp/claude-0/-home-user-Dividendos/cache_teste")
    destino.mkdir(parents=True, exist_ok=True)
    prov = coleta._limpar_proventos(coleta._proventos_brapi("TESTE3", PAYLOAD_BRAPI))
    prec = coleta._limpar_precos(coleta._precos_brapi("TESTE3", PAYLOAD_BRAPI))
    coleta.salvar(destino, prov, prec)

    prov2, prec2 = coleta.carregar_cache(destino)
    assert len(prov2) == len(prov)
    assert list(prov2["tipo"]) == list(prov["tipo"])
    assert len(prec2) == len(prec)


def test_datas_com_e_sem_fuso_caem_no_mesmo_dia():
    """String sem fuso e timestamp com fuso do mesmo pregao tem de virar a
    mesma data. Tratar a string como UTC jogaria o provento um dia para tras."""
    sem_fuso = coleta._para_data_b3(pd.Series(["2025-02-20"]))
    com_fuso = coleta._para_data_b3(pd.Series(pd.to_datetime(["2025-02-20 00:00:00-03:00"])))
    assert sem_fuso.iloc[0] == pd.Timestamp("2025-02-20")
    assert com_fuso.iloc[0] == pd.Timestamp("2025-02-20")


def test_coluna_misturando_fusos():
    misto = pd.Series(
        [pd.Timestamp("2025-02-20"), pd.Timestamp("2025-02-20 00:00-03:00"), "lixo"],
        dtype=object,
    )
    datas = coleta._para_data_b3(misto)
    assert datas.iloc[0] == pd.Timestamp("2025-02-20")
    assert datas.iloc[1] == pd.Timestamp("2025-02-20")
    assert pd.isna(datas.iloc[2])


def test_normalizacao_de_ticker():
    assert normalizar("petr4.sa") == "PETR4"
    assert normalizar(" TAEE11 ") == "TAEE11"


def test_filtro_de_formato_descarta_bdr_e_opcao():
    assert eh_acao_b3("PETR4") and eh_acao_b3("TAEE11") and eh_acao_b3("CRPG6")
    assert not eh_acao_b3("AAPL34")       # BDR
    assert not eh_acao_b3("PETRF25")      # opcao
    assert not eh_acao_b3("IVVB11X")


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
