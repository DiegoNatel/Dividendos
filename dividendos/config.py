"""Parametros centrais da analise de dividendos."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DIR_DADOS = RAIZ / "dados"
DIR_SAIDA = RAIZ / "saida"
DIR_GRAFICOS = DIR_SAIDA / "graficos"
DIR_FICHAS = DIR_SAIDA / "fichas"

# ---------------------------------------------------------------------------
# Regras da analise
# ---------------------------------------------------------------------------

# Quantos anos-calendario completos entram no estudo (o ano corrente e tratado
# a parte porque ainda esta incompleto e distorceria medias e CAGR).
ANOS_JANELA = 5

# Criterio de elegibilidade pedido: a empresa precisa ter historico de
# distribuicao em, no minimo, 5 anos-calendario distintos.
MIN_ANOS_COM_PAGAMENTO = 5

# Quantos anos de cotacao/proventos baixar (folga para calcular CAGR e medias).
ANOS_DOWNLOAD = 11

# Proventos abaixo disso sao ruido de arredondamento e sao descartados.
VALOR_MINIMO_PROVENTO = 0.0001

# Teto/piso aplicado ao CAGR quando ele e projetado para o futuro no payback
# com crescimento. Sem isso, uma base deprimida gera projecoes irreais.
CAGR_PROJECAO_MIN = -0.10
CAGR_PROJECAO_MAX = 0.20

# Horizonte maximo simulado no payback. Acima disso reportamos ">50".
PAYBACK_MAXIMO_ANOS = 50

# Aliquota de IRRF sobre Juros sobre Capital Proprio (pessoa fisica).
IRRF_JCP = 0.15

# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------

BRAPI_BASE = "https://brapi.dev/api"
BRAPI_TOKEN = os.getenv("BRAPI_TOKEN", "")

# Pausa entre requisicoes para nao levar bloqueio do provedor.
PAUSA_REQUISICAO = float(os.getenv("PAUSA_REQUISICAO", "0.6"))
TENTATIVAS = 3
TIMEOUT = 30


@dataclass
class Config:
    """Configuracao de uma execucao."""

    fonte: str = "brapi"                 # brapi | yfinance | cache
    dir_dados: Path = DIR_DADOS
    dir_saida: Path = DIR_SAIDA
    tickers: list[str] = field(default_factory=list)
    anos_janela: int = ANOS_JANELA
    min_anos: int = MIN_ANOS_COM_PAGAMENTO
    limite: int | None = None            # corta o universo (util para testes)
    fichas_detalhadas: int = 25          # quantas fichas individuais gerar
    rotulo: str = ""                     # aviso exibido no cabecalho do relatorio

    @property
    def dir_graficos(self) -> Path:
        return self.dir_saida / "graficos"

    @property
    def dir_fichas(self) -> Path:
        return self.dir_saida / "fichas"

    def preparar_diretorios(self) -> None:
        for d in (self.dir_dados, self.dir_saida, self.dir_graficos, self.dir_fichas):
            d.mkdir(parents=True, exist_ok=True)
