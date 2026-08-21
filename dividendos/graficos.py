"""Graficos da analise de dividendos (matplotlib, sem dependencia extra).

Paleta e regras de marca seguem um sistema unico para todos os graficos:
uma serie = azul; polaridade (cresceu / encolheu) = azul x vermelho com
cinza no meio; magnitude continua = rampa de azul. Grade em fio de cabelo,
rotulos diretos so onde eles contam.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

# --- paleta -----------------------------------------------------------------
SUPERFICIE = "#fcfcfb"
TINTA = "#0b0b0b"
TINTA_2 = "#52514e"
TINTA_3 = "#8a8a85"
GRADE = "#e8e7e3"

AZUL = "#2a78d6"
AZUL_CLARO = "#9ec5f4"
LARANJA = "#eb6834"
VERMELHO = "#e34948"
CINZA_NEUTRO = "#b9b8b3"

RAMPA_AZUL = LinearSegmentedColormap.from_list(
    "azul_seq",
    ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"],
)

plt.rcParams.update({
    "figure.facecolor": SUPERFICIE,
    "axes.facecolor": SUPERFICIE,
    "savefig.facecolor": SUPERFICIE,
    "font.family": "sans-serif",
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.titleweight": "bold",
    "axes.titlecolor": TINTA,
    "axes.labelcolor": TINTA_2,
    "axes.edgecolor": GRADE,
    "axes.linewidth": 0.8,
    "xtick.color": TINTA_2,
    "ytick.color": TINTA_2,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.frameon": False,
    "legend.fontsize": 8,
    "figure.dpi": 130,
})


def _num(valor: float, casas: int = 2) -> str:
    """Formata numero no padrao brasileiro (1.234,56)."""
    if valor is None or not np.isfinite(valor):
        return "-"
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _limpar(ax, eixo_y: bool = True) -> None:
    """Grade discreta, sem molduras."""
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color(GRADE)
    if eixo_y:
        ax.grid(axis="y", color=GRADE, linewidth=0.8, linestyle="-")
    else:
        ax.grid(axis="x", color=GRADE, linewidth=0.8, linestyle="-")
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


# ---------------------------------------------------------------------------
# Ficha individual
# ---------------------------------------------------------------------------

def ficha_ticker(ticker: str, serie: pd.DataFrame, linha: dict, destino: Path) -> Path:
    """Tres paineis: proventos por ano, DY por ano e curva de payback."""
    serie = serie.sort_values("ano")
    anos = serie["ano"].astype(int).to_numpy()
    proventos = serie["proventos"].to_numpy(dtype=float)
    dy = serie["dy_pct"].to_numpy(dtype=float)
    parcial = serie["parcial"].to_numpy(dtype=bool)

    fig, eixos = plt.subplots(1, 3, figsize=(13, 3.6))

    # --- 1. proventos por ano ---------------------------------------------
    ax = eixos[0]
    cores = [AZUL_CLARO if p else AZUL for p in parcial]
    ax.bar(anos, proventos, width=0.62, color=cores, linewidth=0)
    _limpar(ax)
    ax.set_title("Proventos por acao (R$)", loc="left")
    ax.set_xticks(anos)

    # Rotula so as pontas da serie completa: primeiro e ultimo ano fechado.
    # O ano parcial ganha um rotulo proprio, para ninguem ler queda onde so
    # falta o resto do ano acontecer.
    topo = float(np.nanmax(proventos)) if len(proventos) else 0
    indices_completos = [i for i, p in enumerate(parcial) if not p]
    for i in dict.fromkeys([indices_completos[0], indices_completos[-1]]) if indices_completos else []:
        ax.text(anos[i], proventos[i] + topo * 0.04, _num(proventos[i], 2),
                ha="center", va="bottom", fontsize=8, color=TINTA_2)
    if parcial.any():
        i_parcial = int(np.flatnonzero(parcial)[0])
        ax.text(anos[i_parcial], proventos[i_parcial] + topo * 0.04, "parcial",
                ha="center", va="bottom", fontsize=7.5, color=TINTA_3)
    ax.set_ylim(0, topo * 1.28 if topo > 0 else 1)

    # --- 2. dividend yield por ano ----------------------------------------
    ax = eixos[1]
    ax.bar(anos, dy, width=0.62, color=cores, linewidth=0)
    _limpar(ax)
    ax.set_title("Dividend yield do ano (%)", loc="left")
    ax.set_xticks(anos)

    dy_medio = linha.get("dy_medio_5a_pct", np.nan)
    if np.isfinite(dy_medio):
        ax.axhline(dy_medio, color=TINTA_3, linewidth=1.2)
        ax.text(anos[-1] + 0.45, dy_medio, f"media {_num(dy_medio, 1)}%",
                va="center", ha="left", fontsize=7.5, color=TINTA_2)
    topo_dy = float(np.nanmax(dy)) if np.isfinite(dy).any() else 1
    ax.set_ylim(0, topo_dy * 1.3)

    # --- 3. payback --------------------------------------------------------
    ax = eixos[2]
    from .metricas import serie_acumulada_payback

    preco = float(linha.get("preco") or np.nan)
    base = float(linha.get("proventos_ttm") or 0) or float(linha.get("proventos_medio_5a") or 0)
    cresc = (linha.get("tendencia_pct_aa") or 0) / 100
    payback = linha.get("payback_c_cresc_anos")
    tem_payback = payback is not None and np.isfinite(payback)

    # O horizonte acompanha o payback do papel. Plotar 30 anos fixos faria a
    # curva explodir na vertical e esmagaria justamente o cruzamento com o
    # preco, que e o ponto que o grafico existe para mostrar.
    horizonte = int(min(40, max(6, np.ceil(payback * 1.6)))) if tem_payback else 30
    proj = serie_acumulada_payback(preco, base, cresc, anos=horizonte)

    # Ancora a curva em (0, 0): no instante da compra nada foi recebido ainda.
    x = np.concatenate([[0], proj["ano"].to_numpy()])
    y = np.concatenate([[0], proj["acumulado"].to_numpy()])
    ax.fill_between(x, 0, y, color=AZUL, alpha=0.12, linewidth=0)
    ax.plot(x, y, color=AZUL, linewidth=2)
    ax.axhline(preco, color=CINZA_NEUTRO, linewidth=1.2)
    ax.text(horizonte * 0.02, preco, f"preco {_num(preco)}", va="bottom", ha="left",
            fontsize=7.5, color=TINTA_2)

    if tem_payback and payback <= horizonte:
        ax.plot([payback], [preco], "o", markersize=7, color=LARANJA,
                markeredgecolor=SUPERFICIE, markeredgewidth=2, zorder=5)
        ax.annotate(f"{_num(payback, 1)} anos", xy=(payback, preco),
                    xytext=(8, 12), textcoords="offset points",
                    fontsize=8.5, color=TINTA, fontweight="bold")
    else:
        ax.text(horizonte * 0.5, preco * 1.05, "nao se paga em 30 anos",
                ha="center", fontsize=8, color=TINTA_2)

    _limpar(ax)
    ax.set_title("Proventos acumulados x preco (R$)", loc="left")
    ax.set_xlabel("anos a partir de hoje")
    ax.set_xlim(0, horizonte)
    ax.set_ylim(0, max(preco * 1.45, float(proj["acumulado"].iloc[-1]) * 1.05))

    fig.suptitle(
        f"{ticker}  ·  DY medio {_num(linha.get('dy_medio_5a_pct'), 1)}%  ·  "
        f"payback {_num(linha.get('payback_c_cresc_anos'), 1)} anos  ·  "
        f"{linha.get('periodicidade', '-')}",
        x=0.01, ha="left", fontsize=11, fontweight="bold", color=TINTA,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))

    caminho = Path(destino) / f"ficha_{ticker}.png"
    fig.savefig(caminho, bbox_inches="tight")
    plt.close(fig)
    return caminho


# ---------------------------------------------------------------------------
# Graficos comparativos
# ---------------------------------------------------------------------------

def _barras_horizontais(dados: pd.Series, titulo: str, sufixo: str, caminho: Path,
                        casas: int = 1, cor=AZUL, menor_e_melhor: bool = False) -> Path:
    # barh empilha de baixo para cima, entao o primeiro colocado tem de ser o
    # ultimo da ordenacao. Em "menor e melhor" (payback) a ordem se inverte.
    dados = dados.dropna().sort_values(ascending=not menor_e_melhor)
    altura = max(3.0, 0.28 * len(dados) + 1.2)
    fig, ax = plt.subplots(figsize=(7.5, altura))

    posicoes = np.arange(len(dados))
    ax.barh(posicoes, dados.to_numpy(), height=0.62, color=cor, linewidth=0)
    ax.set_yticks(posicoes)
    ax.set_yticklabels(dados.index)
    _limpar(ax, eixo_y=False)
    ax.set_title(titulo, loc="left")

    largura = float(dados.max()) if len(dados) else 1
    for y, valor in zip(posicoes, dados.to_numpy()):
        ax.text(valor + largura * 0.015, y, f"{_num(valor, casas)}{sufixo}",
                va="center", fontsize=7.5, color=TINTA_2)
    ax.set_xlim(0, largura * 1.14)

    fig.tight_layout()
    fig.savefig(caminho, bbox_inches="tight")
    plt.close(fig)
    return caminho


def top_dy(tabela: pd.DataFrame, coluna: str, destino: Path, n: int = 20) -> Path:
    dados = tabela.nlargest(n, coluna).set_index("ticker")[coluna]
    return _barras_horizontais(
        dados, f"Maiores DY medios de 5 anos - top {n}", "%",
        Path(destino) / "top_dy_medio.png",
    )


def top_payback(tabela: pd.DataFrame, destino: Path, n: int = 20) -> Path:
    dados = (
        tabela.dropna(subset=["payback_c_cresc_anos"])
        .nsmallest(n, "payback_c_cresc_anos")
        .set_index("ticker")["payback_c_cresc_anos"]
    )
    return _barras_horizontais(
        dados, f"Menor payback - anos para o provento pagar a acao (top {n})",
        " anos", Path(destino) / "top_payback.png", menor_e_melhor=True,
    )


def dispersao_dy_crescimento(tabela: pd.DataFrame, coluna_dy: str, destino: Path) -> Path:
    """DY medio x crescimento do provento. Cor marca a polaridade do crescimento."""
    dados = tabela.dropna(subset=[coluna_dy, "tendencia_pct_aa"]).copy()
    fig, ax = plt.subplots(figsize=(8, 5.6))

    cresce = dados["tendencia_pct_aa"] >= 0
    ax.scatter(dados.loc[cresce, "tendencia_pct_aa"], dados.loc[cresce, coluna_dy],
               s=34, color=AZUL, alpha=0.75, linewidths=0, label="provento em alta")
    ax.scatter(dados.loc[~cresce, "tendencia_pct_aa"], dados.loc[~cresce, coluna_dy],
               s=34, color=VERMELHO, alpha=0.75, linewidths=0, label="provento em queda")

    mediana_dy = float(dados[coluna_dy].median())
    ax.axhline(mediana_dy, color=CINZA_NEUTRO, linewidth=1)
    ax.axvline(0, color=CINZA_NEUTRO, linewidth=1)

    # Rotula so o quadrante que interessa: paga bem E cresce. Pontos muito
    # proximos ficam sem rotulo -- nome empilhado em cima de nome nao se le.
    destaque = dados[(dados[coluna_dy] >= mediana_dy) & (dados["tendencia_pct_aa"] > 0)]
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    colocados: list[tuple[float, float]] = []
    for _, r in destaque.nlargest(40, coluna_dy).iterrows():
        xn = (r["tendencia_pct_aa"] - x0) / (x1 - x0)
        yn = (r[coluna_dy] - y0) / (y1 - y0)
        if any(abs(xn - px) < 0.07 and abs(yn - py) < 0.035 for px, py in colocados):
            continue
        colocados.append((xn, yn))
        ax.annotate(r["ticker"], (r["tendencia_pct_aa"], r[coluna_dy]),
                    xytext=(6, 3), textcoords="offset points",
                    fontsize=7.5, color=TINTA)
        if len(colocados) >= 14:
            break

    ax.text(x1, mediana_dy, f"mediana {_num(mediana_dy, 1)}%  ", ha="right", va="bottom",
            fontsize=7.5, color=TINTA_2)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)

    _limpar(ax)
    ax.set_title("Paga bem hoje x vem crescendo", loc="left")
    ax.set_xlabel("crescimento anual do provento (%, tendencia de 5 anos)")
    ax.set_ylabel("DY medio de 5 anos (%)")
    ax.legend(loc="upper left")
    fig.tight_layout()

    caminho = Path(destino) / "dy_vs_crescimento.png"
    fig.savefig(caminho, bbox_inches="tight")
    plt.close(fig)
    return caminho


def distribuicao_dy(tabela: pd.DataFrame, coluna_dy: str, destino: Path) -> Path:
    dados = tabela[coluna_dy].dropna()
    fig, ax = plt.subplots(figsize=(7.5, 4))
    ax.hist(dados, bins=24, color=AZUL, linewidth=0)
    mediana = float(dados.median())
    ax.axvline(mediana, color=TINTA_3, linewidth=1.2)
    ax.text(mediana, ax.get_ylim()[1] * 0.94, f" mediana {_num(mediana, 1)}%",
            fontsize=8, color=TINTA_2)
    _limpar(ax)
    ax.set_title(f"Como o DY medio se distribui ({len(dados)} papeis)", loc="left")
    ax.set_xlabel("DY medio de 5 anos (%)")
    ax.set_ylabel("papeis")
    fig.tight_layout()

    caminho = Path(destino) / "distribuicao_dy.png"
    fig.savefig(caminho, bbox_inches="tight")
    plt.close(fig)
    return caminho


def periodicidade(tabela: pd.DataFrame, destino: Path) -> Path:
    contagem = tabela["periodicidade"].value_counts()
    return _barras_horizontais(
        contagem, "Com que frequencia esses papeis pagam", " papeis",
        Path(destino) / "periodicidade.png", casas=0,
    )


def mapa_dy_por_ano(tabela: pd.DataFrame, series: pd.DataFrame, coluna_dy: str,
                    destino: Path, n: int = 25) -> Path:
    """Mapa de calor do DY ano a ano: mostra consistencia de relance."""
    top = tabela.nlargest(n, coluna_dy)["ticker"].tolist()
    recorte = series[(series["ticker"].isin(top)) & (~series["parcial"])]
    matriz = recorte.pivot(index="ticker", columns="ano", values="dy_pct").reindex(top)

    fig, ax = plt.subplots(figsize=(1.05 * len(matriz.columns) + 3.2, 0.32 * len(matriz) + 1.6))
    imagem = ax.imshow(matriz.to_numpy(dtype=float), aspect="auto", cmap=RAMPA_AZUL)

    ax.set_xticks(range(len(matriz.columns)))
    ax.set_xticklabels(matriz.columns)
    ax.set_yticks(range(len(matriz.index)))
    ax.set_yticklabels(matriz.index)
    ax.tick_params(length=0)
    for lado in ("top", "right", "left", "bottom"):
        ax.spines[lado].set_visible(False)

    # Valor em cada celula: a rampa da a leitura rapida, o numero da a exata.
    # A cor do texto sai da luminancia real da celula, nao de um corte fixo --
    # so assim o numero continua legivel nos dois extremos da rampa.
    for i in range(matriz.shape[0]):
        for j in range(matriz.shape[1]):
            valor = matriz.iat[i, j]
            if not np.isfinite(valor):
                continue
            r, g, b, _ = imagem.cmap(imagem.norm(valor))
            luminancia = 0.2126 * r + 0.7152 * g + 0.0722 * b
            ax.text(j, i, _num(valor, 1), ha="center", va="center", fontsize=7,
                    color="#ffffff" if luminancia < 0.55 else TINTA)

    # Gap de 2px entre celulas, feito com linhas na cor da superficie.
    ax.set_xticks(np.arange(-0.5, len(matriz.columns), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(matriz.index), 1), minor=True)
    ax.grid(which="minor", color=SUPERFICIE, linewidth=2)
    ax.tick_params(which="minor", length=0)

    ax.set_title(f"DY ano a ano - top {n} por DY medio (%)", loc="left")
    fig.colorbar(imagem, ax=ax, shrink=0.7, pad=0.02).outline.set_visible(False)
    fig.tight_layout()

    caminho = Path(destino) / "mapa_dy_por_ano.png"
    fig.savefig(caminho, bbox_inches="tight")
    plt.close(fig)
    return caminho


def gerar_todos(tabela: pd.DataFrame, series: pd.DataFrame, conf) -> dict[str, Path]:
    """Gera os graficos do panorama e as fichas dos melhores colocados."""
    coluna_dy = f"dy_medio_{conf.anos_janela}a_pct"
    destino = conf.dir_graficos
    destino.mkdir(parents=True, exist_ok=True)

    saidas = {
        "top_dy": top_dy(tabela, coluna_dy, destino),
        "top_payback": top_payback(tabela, destino),
        "dispersao": dispersao_dy_crescimento(tabela, coluna_dy, destino),
        "distribuicao": distribuicao_dy(tabela, coluna_dy, destino),
        "periodicidade": periodicidade(tabela, destino),
        "mapa_dy": mapa_dy_por_ano(tabela, series, coluna_dy, destino),
    }

    conf.dir_fichas.mkdir(parents=True, exist_ok=True)
    destaques = tabela.nlargest(conf.fichas_detalhadas, "score")
    for _, linha in destaques.iterrows():
        ticker = linha["ticker"]
        serie = series[series["ticker"] == ticker]
        if serie.empty:
            continue
        saidas[f"ficha_{ticker}"] = ficha_ticker(
            ticker, serie, linha.to_dict(), conf.dir_fichas
        )

    print(f"Graficos gerados: {len(saidas)} arquivos em {destino.parent}")
    return saidas
