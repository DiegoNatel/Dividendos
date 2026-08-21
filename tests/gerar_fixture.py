#!/usr/bin/env python3
"""Gera um conjunto de dados SINTETICO para exercitar o pipeline sem internet.

Os numeros aqui sao inventados por um gerador pseudoaleatorio com semente
fixa. NAO SAO COTACOES NEM PROVENTOS REAIS -- servem so para testar coleta,
metricas, graficos e relatorio de ponta a ponta.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dividendos.universo import universo_padrao  # noqa: E402

SEMENTE = 42
ANOS = 11


def gerar(n_tickers: int = 140, destino: Path | None = None) -> Path:
    rng = np.random.default_rng(SEMENTE)
    destino = destino or Path(__file__).resolve().parent.parent / "dados" / "exemplo_sintetico"
    destino.mkdir(parents=True, exist_ok=True)

    tickers = universo_padrao()[:n_tickers]
    hoje = pd.Timestamp.today().normalize()
    ano_atual = hoje.year

    linhas_prov, linhas_prec = [], []

    for ticker in tickers:
        preco_inicial = float(rng.uniform(4, 55))
        deriva = float(rng.normal(0.05, 0.13))       # tendencia anual do preco
        vol = float(rng.uniform(0.04, 0.11))          # volatilidade mensal

        # Perfil de pagamento do papel.
        por_ano = int(rng.choice([1, 2, 4, 12], p=[0.28, 0.30, 0.34, 0.08]))
        dy_base = float(rng.uniform(0.010, 0.11))
        cresc = float(rng.normal(0.06, 0.16))

        # ~18% dos papeis tem historico curto: servem para testar o filtro
        # de "pelo menos 5 anos distribuindo".
        historico_curto = rng.random() < 0.18
        primeiro_ano = ano_atual - (int(rng.integers(2, 5)) if historico_curto
                                    else int(rng.integers(6, ANOS)))

        # ~10% pulam algum ano (empresa que suspendeu o dividendo).
        anos_pulados = set()
        if rng.random() < 0.10:
            anos_pulados = {int(rng.integers(primeiro_ano, ano_atual))}

        # --- cotacoes mensais ---------------------------------------------
        datas = pd.date_range(end=hoje, periods=ANOS * 12, freq="ME")
        choques = rng.normal(deriva / 12, vol, len(datas))
        serie = preco_inicial * np.exp(np.cumsum(choques))
        for d, p in zip(datas, serie):
            linhas_prec.append({"ticker": ticker, "data": d.date(), "fechamento": round(float(p), 2)})
        preco_por_ano = pd.Series(serie, index=datas).groupby(datas.year).mean()

        # --- proventos -------------------------------------------------------
        for ano in range(primeiro_ano, ano_atual + 1):
            if ano in anos_pulados:
                continue
            preco_medio = float(preco_por_ano.get(ano, preco_inicial))
            anos_desde = ano - primeiro_ano
            dy_ano = dy_base * (1 + cresc) ** anos_desde * float(rng.uniform(0.75, 1.25))
            dy_ano = float(np.clip(dy_ano, 0.002, 0.18))
            total_ano = preco_medio * dy_ano

            n_pag = por_ano if ano < ano_atual else max(1, int(por_ano * hoje.month / 12))
            pesos = rng.uniform(0.6, 1.4, n_pag)
            pesos /= pesos.sum()

            for k, peso in enumerate(pesos):
                mes = int(np.clip(round((k + 0.5) * 12 / max(n_pag, 1)), 1, 12))
                if ano == ano_atual and mes > hoje.month:
                    continue
                dia = int(rng.integers(1, 27))
                tipo = "JCP" if rng.random() < 0.35 else "DIVIDENDO"
                linhas_prov.append({
                    "ticker": ticker,
                    "data": pd.Timestamp(year=ano, month=mes, day=dia).date(),
                    "valor": round(float(total_ano * peso), 4),
                    "tipo": tipo,
                })

    pd.DataFrame(linhas_prov).to_csv(destino / "proventos.csv", index=False)
    pd.DataFrame(linhas_prec).to_csv(destino / "precos.csv", index=False)
    (destino / "LEIA-ME.txt").write_text(
        "DADOS SINTETICOS -- gerados por tests/gerar_fixture.py com semente fixa.\n"
        "Nao sao cotacoes nem proventos reais. Existem apenas para testar o\n"
        "pipeline sem acesso a internet.\n",
        encoding="utf-8",
    )
    print(f"fixture: {len(tickers)} tickers, {len(linhas_prov)} proventos, "
          f"{len(linhas_prec)} cotacoes -> {destino}")
    return destino


if __name__ == "__main__":
    gerar()
