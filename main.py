#!/usr/bin/env python3
"""Analise de dividendos das acoes da B3.

Uso tipico (precisa de internet):

    python main.py                       # universo inteiro, via brapi
    python main.py --fonte yfinance      # plano B, sem token
    python main.py --tickers BRSR6 CXSE3 # so alguns papeis
    python main.py --fonte cache         # reaproveita o ultimo download

Saidas em ./saida: relatorio.md, comparativo_dividendos.csv/.xlsx,
series_anuais.csv e os graficos em ./saida/graficos e ./saida/fichas.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dividendos import coleta, config, graficos, metricas, relatorio


def montar_argumentos() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Analise de dividendos das acoes da B3",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--fonte", choices=["brapi", "yfinance", "cache"], default="brapi",
                   help="de onde vem o dado (padrao: brapi)")
    p.add_argument("--tickers", nargs="+", metavar="TICKER",
                   help="analisa so estes papeis (padrao: universo inteiro)")
    p.add_argument("--dados", type=Path, default=config.DIR_DADOS,
                   help="diretorio de cache dos dados brutos")
    p.add_argument("--saida", type=Path, default=config.DIR_SAIDA,
                   help="diretorio das saidas")
    p.add_argument("--anos", type=int, default=config.ANOS_JANELA,
                   help=f"tamanho da janela em anos (padrao: {config.ANOS_JANELA})")
    p.add_argument("--min-anos", type=int, default=config.MIN_ANOS_COM_PAGAMENTO,
                   help="minimo de anos com distribuicao para o papel entrar")
    p.add_argument("--limite", type=int, default=None,
                   help="corta o universo nos N primeiros papeis (testes)")
    p.add_argument("--fichas", type=int, default=25,
                   help="quantas fichas individuais gerar (padrao: 25)")
    p.add_argument("--rotulo", default="",
                   help="aviso exibido no topo do relatorio")
    return p


def main(argv: list[str] | None = None) -> int:
    args = montar_argumentos().parse_args(argv)

    conf = config.Config(
        fonte=args.fonte,
        dir_dados=args.dados,
        dir_saida=args.saida,
        tickers=args.tickers or [],
        anos_janela=args.anos,
        min_anos=args.min_anos,
        limite=args.limite,
        fichas_detalhadas=args.fichas,
        rotulo=args.rotulo,
    )
    conf.preparar_diretorios()
    config.MIN_ANOS_COM_PAGAMENTO = args.min_anos  # usado dentro de metricas

    print("=" * 66)
    print("  Analise de dividendos - B3")
    print("=" * 66)

    proventos, precos = coleta.coletar(conf)
    if proventos.empty:
        print("Nenhum provento coletado. Verifique a fonte de dados.")
        return 1

    tabela, series = metricas.analisar(proventos, precos, conf)
    if tabela.empty:
        print(
            f"Nenhum papel atingiu o criterio de {conf.min_anos} anos distribuindo."
        )
        return 1

    figuras = graficos.gerar_todos(tabela, series, conf)
    relatorio.salvar(tabela, series, conf, figuras)

    col_dy = f"dy_medio_{conf.anos_janela}a_pct"
    print("-" * 66)
    print(f"{len(tabela)} papeis analisados. Melhores por DY medio:")
    print(
        tabela.head(10)[
            ["ticker", "preco", "dy_atual_pct", col_dy, "payback_c_cresc_anos",
             "tendencia_pct_aa", "periodicidade"]
        ].to_string(index=False)
    )
    print("-" * 66)
    print(f"Documento: {conf.dir_saida / 'relatorio.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
