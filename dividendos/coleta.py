"""Coleta de proventos e cotacoes das acoes da B3.

Duas fontes sao suportadas:

* ``brapi``    - brapi.dev, API brasileira. Entrega o historico de proventos
                 ja separado entre DIVIDENDO e JCP e com a data-com, que e o
                 que interessa para o calculo de yield. Recomendada.
* ``yfinance`` - Yahoo Finance. Nao separa JCP de dividendo, mas serve de
                 plano B e nao exige token.

O resultado de qualquer fonte sao dois DataFrames com o mesmo formato:

``proventos``  ticker | data | valor | tipo
``precos``     ticker | data | fechamento
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from . import config as cfg
from .universo import eh_acao_b3, normalizar, universo_padrao

COLUNAS_PROVENTOS = ["ticker", "data", "valor", "tipo"]
COLUNAS_PRECOS = ["ticker", "data", "fechamento"]


# ---------------------------------------------------------------------------
# Utilidades HTTP
# ---------------------------------------------------------------------------

def _get_json(url: str, params: dict | None = None) -> dict | None:
    """GET com retentativa e backoff. Devolve None quando desiste."""
    import requests

    params = dict(params or {})
    if cfg.BRAPI_TOKEN:
        params.setdefault("token", cfg.BRAPI_TOKEN)

    espera = 1.0
    for tentativa in range(1, cfg.TENTATIVAS + 1):
        try:
            resp = requests.get(url, params=params, timeout=cfg.TIMEOUT)
            if resp.status_code == 200:
                return resp.json()
            # 404 = papel inexistente; nao adianta insistir.
            if resp.status_code == 404:
                return None
            # 401/402 = token ausente ou plano insuficiente: erro de config.
            if resp.status_code in (401, 402):
                raise RuntimeError(
                    f"brapi recusou a requisicao ({resp.status_code}). "
                    "Defina BRAPI_TOKEN com uma chave valida."
                )
        except RuntimeError:
            raise
        except Exception as exc:  # rede instavel
            if tentativa == cfg.TENTATIVAS:
                print(f"    ! falha de rede em {url}: {exc}")
                return None
        time.sleep(espera)
        espera *= 2
    return None


# ---------------------------------------------------------------------------
# brapi.dev
# ---------------------------------------------------------------------------

def listar_universo_brapi() -> list[str]:
    """Todas as acoes/units da B3 segundo a brapi (exclui FII, ETF e BDR)."""
    dados = _get_json(f"{cfg.BRAPI_BASE}/quote/list", {"type": "stock"})
    if not dados or "stocks" not in dados:
        print("  ! nao consegui listar o universo na brapi; usando lista local")
        return universo_padrao()

    tickers = []
    for item in dados["stocks"]:
        t = normalizar(str(item.get("stock", "")))
        tipo = str(item.get("type", "stock")).lower()
        if tipo in ("fund", "bdr", "index"):
            continue
        if eh_acao_b3(t):
            tickers.append(t)
    return sorted(set(tickers)) or universo_padrao()


def _proventos_brapi(ticker: str, bruto: dict) -> pd.DataFrame:
    """Extrai cashDividends do payload da brapi."""
    linhas = []
    dados_div = (bruto.get("dividendsData") or {})
    for ev in dados_div.get("cashDividends") or []:
        # Preferimos a data-com (lastDatePrior): e ela que define quem tem
        # direito ao provento e e a referencia usada pelo mercado no yield.
        data = ev.get("lastDatePrior") or ev.get("paymentDate") or ev.get("approvedOn")
        valor = ev.get("rate")
        if data is None or valor is None:
            continue
        rotulo = str(ev.get("label") or "").upper()
        tipo = "JCP" if ("JRS" in rotulo or "JCP" in rotulo or "JUROS" in rotulo) else "DIVIDENDO"
        linhas.append({"ticker": ticker, "data": data, "valor": valor, "tipo": tipo})
    return pd.DataFrame(linhas, columns=COLUNAS_PROVENTOS)


def _precos_brapi(ticker: str, bruto: dict) -> pd.DataFrame:
    """Extrai a serie historica de fechamento do payload da brapi."""
    linhas = []
    for ponto in bruto.get("historicalDataPrice") or []:
        if ponto.get("close") is None:
            continue
        linhas.append(
            {
                "ticker": ticker,
                "data": pd.to_datetime(ponto["date"], unit="s", errors="coerce"),
                "fechamento": ponto["close"],
            }
        )
    df = pd.DataFrame(linhas, columns=COLUNAS_PRECOS)

    # A cotacao mais recente vem fora da serie historica; garante o ponto de hoje.
    atual = bruto.get("regularMarketPrice")
    if atual:
        hoje = pd.Timestamp.today().normalize()
        df = pd.concat(
            [df, pd.DataFrame([{"ticker": ticker, "data": hoje, "fechamento": atual}])],
            ignore_index=True,
        )
    return df


def baixar_brapi(ticker: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    dados = _get_json(
        f"{cfg.BRAPI_BASE}/quote/{ticker}",
        {
            "range": f"{cfg.ANOS_DOWNLOAD}y",
            "interval": "1mo",
            "dividends": "true",
        },
    )
    if not dados or not dados.get("results"):
        return pd.DataFrame(columns=COLUNAS_PROVENTOS), pd.DataFrame(columns=COLUNAS_PRECOS)
    bruto = dados["results"][0]
    return _proventos_brapi(ticker, bruto), _precos_brapi(ticker, bruto)


# ---------------------------------------------------------------------------
# yfinance
# ---------------------------------------------------------------------------

def baixar_yfinance(ticker: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    import yfinance as yf

    papel = yf.Ticker(f"{ticker}.SA")

    try:
        serie_div = papel.dividends
    except Exception:
        serie_div = pd.Series(dtype=float)

    if serie_div is None or serie_div.empty:
        proventos = pd.DataFrame(columns=COLUNAS_PROVENTOS)
    else:
        proventos = pd.DataFrame(
            {
                "ticker": ticker,
                "data": serie_div.index,
                "valor": serie_div.to_numpy(),
                # O Yahoo joga dividendo e JCP no mesmo balde.
                "tipo": "NAO_CLASSIFICADO",
            }
        )

    try:
        hist = papel.history(period=f"{cfg.ANOS_DOWNLOAD}y", interval="1mo", auto_adjust=False)
    except Exception:
        hist = pd.DataFrame()

    if hist is None or hist.empty:
        precos = pd.DataFrame(columns=COLUNAS_PRECOS)
    else:
        precos = pd.DataFrame(
            {"ticker": ticker, "data": hist.index, "fechamento": hist["Close"].to_numpy()}
        )

    return proventos, precos


# ---------------------------------------------------------------------------
# Normalizacao e persistencia
# ---------------------------------------------------------------------------

def _para_data_b3(coluna: pd.Series) -> pd.Series:
    """Datas de pregao normalizadas, sem timezone.

    O yfinance devolve timestamps com fuso; a brapi e o cache em CSV devolvem
    texto sem fuso. Os dois casos precisam de tratamento diferente: forcar
    ``utc=True`` numa data ja sem fuso a interpretaria como meia-noite em
    Londres e, ao converter para Sao Paulo, jogaria o provento para o dia
    anterior. Entao so convertemos o que realmente tem fuso.
    """
    coluna = pd.Series(coluna).reset_index(drop=True)
    datas = pd.to_datetime(coluna, errors="coerce")

    if isinstance(datas.dtype, pd.DatetimeTZDtype):
        # Caminho rapido: a coluna inteira tem fuso (tipico do yfinance).
        return datas.dt.tz_convert("America/Sao_Paulo").dt.tz_localize(None).dt.normalize()

    # Numa coluna que mistura valores com e sem fuso, o parse vetorizado
    # devolve NaT justamente nos que tem fuso. Recupera esses um a um.
    perdidos = datas.isna() & coluna.notna()
    if perdidos.any():
        def _uma(valor):
            try:
                ts = pd.Timestamp(valor)
            except (ValueError, TypeError):
                return pd.NaT
            if ts.tzinfo is not None:
                ts = ts.tz_convert("America/Sao_Paulo").tz_localize(None)
            return ts

        datas = datas.copy()
        datas.loc[perdidos] = pd.to_datetime(
            coluna[perdidos].map(_uma), errors="coerce"
        )

    return datas.dt.normalize()


def _limpar_proventos(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_PROVENTOS)
    df = df.copy()
    df["data"] = _para_data_b3(df["data"])
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce")
    df = df.dropna(subset=["data", "valor"])
    df = df[df["valor"] > cfg.VALOR_MINIMO_PROVENTO]
    # Mesma data + mesmo valor = evento duplicado no payload.
    df = df.drop_duplicates(subset=["ticker", "data", "valor"])
    return df.sort_values(["ticker", "data"]).reset_index(drop=True)[COLUNAS_PROVENTOS]


def _limpar_precos(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_PRECOS)
    df = df.copy()
    df["data"] = _para_data_b3(df["data"])
    df["fechamento"] = pd.to_numeric(df["fechamento"], errors="coerce")
    df = df.dropna(subset=["data", "fechamento"])
    df = df[df["fechamento"] > 0]
    df = df.drop_duplicates(subset=["ticker", "data"], keep="last")
    return df.sort_values(["ticker", "data"]).reset_index(drop=True)[COLUNAS_PRECOS]


def carregar_cache(dir_dados: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Le proventos.csv e precos.csv de um diretorio ja coletado."""
    arq_prov = Path(dir_dados) / "proventos.csv"
    arq_prec = Path(dir_dados) / "precos.csv"
    if not arq_prov.exists() or not arq_prec.exists():
        raise FileNotFoundError(
            f"cache incompleto em {dir_dados}: esperava proventos.csv e precos.csv"
        )
    return (
        _limpar_proventos(pd.read_csv(arq_prov)),
        _limpar_precos(pd.read_csv(arq_prec)),
    )


def salvar(dir_dados: Path, proventos: pd.DataFrame, precos: pd.DataFrame) -> None:
    Path(dir_dados).mkdir(parents=True, exist_ok=True)
    proventos.to_csv(Path(dir_dados) / "proventos.csv", index=False)
    precos.to_csv(Path(dir_dados) / "precos.csv", index=False)


def coletar(conf) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Baixa (ou le do cache) proventos e cotacoes de todo o universo."""
    if conf.fonte == "cache":
        print(f"Lendo dados de {conf.dir_dados}")
        return carregar_cache(conf.dir_dados)

    if conf.tickers:
        tickers = [normalizar(t) for t in conf.tickers]
    elif conf.fonte == "brapi":
        print("Listando universo de acoes na brapi...")
        tickers = listar_universo_brapi()
    else:
        tickers = universo_padrao()

    if conf.limite:
        tickers = tickers[: conf.limite]

    def _rodar(baixar, nome_fonte: str) -> tuple[list, list]:
        """Percorre o universo com um baixador. Levanta RuntimeError se a
        fonte estiver mal configurada (token invalido, por exemplo)."""
        print(f"Coletando {len(tickers)} papeis via {nome_fonte}...")
        prov_acc, prec_acc = [], []
        for i, ticker in enumerate(tickers, 1):
            try:
                prov, prec = baixar(ticker)
            except RuntimeError:
                raise
            except Exception as exc:
                print(f"  [{i}/{len(tickers)}] {ticker}: erro ({exc})")
                continue

            n = 0 if prov.empty else len(prov)
            if n:
                prov_acc.append(prov)
            if not prec.empty:
                prec_acc.append(prec)

            if i % 25 == 0 or i == len(tickers):
                print(f"  [{i}/{len(tickers)}] ultimo: {ticker} ({n} proventos)")
            time.sleep(cfg.PAUSA_REQUISICAO)
        return prov_acc, prec_acc

    if conf.fonte == "brapi":
        try:
            todos_prov, todos_prec = _rodar(baixar_brapi, "brapi")
        except RuntimeError as exc:
            # brapi sem token valido: yfinance faz o mesmo trabalho de graca,
            # so nao separa JCP de dividendo. Melhor trocar do que parar.
            print(f"  ! {exc}")
            print("  ! trocando para yfinance e recomecando a coleta do zero")
            todos_prov, todos_prec = _rodar(baixar_yfinance, "yfinance")
    else:
        todos_prov, todos_prec = _rodar(baixar_yfinance, "yfinance")

    proventos = _limpar_proventos(
        pd.concat(todos_prov, ignore_index=True) if todos_prov else pd.DataFrame()
    )
    precos = _limpar_precos(
        pd.concat(todos_prec, ignore_index=True) if todos_prec else pd.DataFrame()
    )

    salvar(conf.dir_dados, proventos, precos)
    print(
        f"Coleta concluida: {proventos['ticker'].nunique()} papeis com proventos, "
        f"{len(proventos)} eventos, {len(precos)} pontos de cotacao."
    )
    return proventos, precos
