"""Universo de acoes da B3 analisadas.

A lista abaixo e apenas o *fallback* usado quando a API nao responde. Na
execucao normal o universo vem do endpoint /quote/list da brapi, que devolve
todos os papeis negociados na B3 no dia.
"""

from __future__ import annotations

import re

# Papeis de renda variavel da B3 (acoes ON/PN e units). FIIs, ETFs e BDRs
# ficam de fora: a logica de proventos deles e outra.
TICKERS_B3: tuple[str, ...] = (
    # --- Bancos e servicos financeiros ---------------------------------
    "ITUB3", "ITUB4", "BBDC3", "BBDC4", "BBAS3", "SANB3", "SANB4", "SANB11",
    "BPAC3", "BPAC5", "BPAC11", "BRSR3", "BRSR5", "BRSR6", "ABCB4", "BMGB4",
    "PINE3", "PINE4", "BPAN4", "BEES3", "BEES4", "BAZA3", "BRBI11", "ITSA3",
    "ITSA4", "B3SA3", "CIEL3", "GETT3", "GETT11", "BOAS3", "CASH3", "MODL11",
    "BSLI3", "BSLI4", "RPAD3", "RPAD5", "RPAD6",
    # --- Seguros e previdencia -----------------------------------------
    "BBSE3", "PSSA3", "CXSE3", "IRBR3", "WIZC3", "APER3",
    # --- Energia eletrica ----------------------------------------------
    "TAEE3", "TAEE4", "TAEE11", "ISAE3", "ISAE4", "TRPL3", "TRPL4",
    "CPLE3", "CPLE5", "CPLE6", "CMIG3", "CMIG4", "ELET3", "ELET5", "ELET6",
    "EGIE3", "ENGI3", "ENGI4", "ENGI11", "EQTL3", "NEOE3", "CPFE3",
    "ALUP3", "ALUP4", "ALUP11", "AURE3", "SRNA3", "ENEV3", "LIGT3",
    "COCE3", "COCE5", "CEBR3", "CEBR5", "CEBR6", "EKTR3", "EKTR4",
    "GEPA3", "GEPA4", "REDE3", "AFLT3", "CLSC3", "CLSC4", "ENMT3", "ENMT4",
    "EMAE4", "RNEW3", "RNEW4", "RNEW11", "MEGA3", "CEED3",
    # --- Saneamento e ambiental ----------------------------------------
    "SBSP3", "SAPR3", "SAPR4", "SAPR11", "CSMG3", "CASN3", "CASN4",
    "ORVR3", "AMBP3",
    # --- Petroleo, gas e combustiveis -----------------------------------
    "PETR3", "PETR4", "PRIO3", "RECV3", "BRAV3", "RRRP3", "ENAT3",
    "VBBR3", "UGPA3", "CSAN3", "RAIZ4", "CGAS3", "CGAS5", "LUPA3",
    # --- Mineracao e siderurgia -----------------------------------------
    "VALE3", "CSNA3", "CSNA5", "GGBR3", "GGBR4", "GOAU3", "GOAU4",
    "USIM3", "USIM5", "USIM6", "BRAP3", "BRAP4", "CMIN3", "FESA3", "FESA4",
    "PMAM3", "MGEL4", "PATI3", "PATI4", "CBAV3",
    # --- Papel, celulose e madeira --------------------------------------
    "SUZB3", "KLBN3", "KLBN4", "KLBN11", "DXCO3", "EUCA3", "EUCA4", "RANI3",
    # --- Alimentos, bebidas e agro --------------------------------------
    "ABEV3", "JBSS3", "MRFG3", "BRFS3", "BEEF3", "SMTO3", "SLCE3", "AGRO3",
    "CAML3", "MDIA3", "JALL3", "TTEN3", "VITT3", "SOJA3", "FRTA3", "NUTR3",
    # --- Varejo e consumo ------------------------------------------------
    "LREN3", "MGLU3", "BHIA3", "PCAR3", "ASAI3", "CRFB3", "GMAT3", "PETZ3",
    "VIVA3", "CEAB3", "GUAR3", "AZZA3", "VULC3", "ALPA3", "ALPA4", "GRND3",
    "CGRA3", "CGRA4", "SBFG3", "TFCO4", "MEAL3", "ZAMP3", "AMAR3", "LJQQ3",
    "WHRL3", "WHRL4", "SEQL3", "PNVL3", "DMVF3", "VSTE3",
    # --- Telecom e midia --------------------------------------------------
    "VIVT3", "TIMS3", "OIBR3", "OIBR4", "DESK3", "FIQE3", "BRST3",
    # --- Saude -------------------------------------------------------------
    "RDOR3", "HAPV3", "FLRY3", "ODPV3", "QUAL3", "DASA3", "ONCO3", "HYPE3",
    "PARD3", "BLAU3", "MATD3", "AALR3", "VVEO3",
    # --- Educacao ----------------------------------------------------------
    "COGN3", "YDUQ3", "SEER3", "ANIM3", "CSED3",
    # --- Construcao e incorporacao -----------------------------------------
    "CYRE3", "EZTC3", "MRVE3", "DIRR3", "TEND3", "EVEN3", "TRIS3", "PLPL3",
    "CURY3", "MDNE3", "HBOR3", "JHSF3", "LAVV3", "GFSA3", "RDNI3", "VIVR3",
    "TCSA3", "LPSB3",
    # --- Shoppings, imoveis e logistica de galpoes -------------------------
    "MULT3", "IGTI3", "IGTI11", "ALOS3", "SYNE3", "LOGG3", "SIMH3", "HBRE3",
    # --- Transporte, concessoes e locacao ----------------------------------
    "RAIL3", "VAMO3", "JSLG3", "TGMA3", "LOGN3", "HBSA3", "STBP3", "AZUL4",
    "GOLL4", "ECOR3", "MOTV3", "CCRO3", "RENT3", "PSVM11", "TPIS3", "PORT3",
    # --- Bens industriais e de capital -------------------------------------
    "WEGE3", "EMBR3", "ROMI3", "KEPL3", "MTSA3", "MTSA4", "TASA3", "TASA4",
    "POMO3", "POMO4", "RAPT3", "RAPT4", "MYPK3", "TUPY3", "LEVE3", "FRAS3",
    "SHUL4", "EALT3", "EALT4", "INEP3", "INEP4", "BDLL4", "ETER3", "PTBL3",
    "AERI3", "ARML3", "PRNR3", "MILS3", "ELMD3", "TKNO4", "HAGA3", "HAGA4",
    "SNSY5", "BOBR4", "RCSL3", "RCSL4", "MWET4",
    # --- Quimica e petroquimica ---------------------------------------------
    "BRKM3", "BRKM5", "UNIP3", "UNIP5", "UNIP6", "DEXP3", "DEXP4",
    "CRPG3", "CRPG5", "CRPG6", "FHER3", "VITT3",
    # --- Textil e calcados ---------------------------------------------------
    "CEDO3", "CEDO4", "PTNT3", "PTNT4", "TXRX3",
    # --- Tecnologia ----------------------------------------------------------
    "TOTS3", "LWSA3", "POSI3", "INTB3", "NGRD3", "IFCM3", "TRAD3", "BMOB3",
    "MLAS3", "ALLD3", "ATOM3",
    # --- Servicos e diversos --------------------------------------------------
    "SMFT3", "VLID3", "PDGR3", "AZEV3", "AZEV4", "OPCT3", "AMBP3", "LAND3",
)

# Sufixos validos de acao/unit na B3: 3 e 4 (ON/PN), 5/6/7/8 (classes de PN),
# 11 (units). Atencao: o sufixo 11 tambem e usado por FIIs e ETFs, entao esta
# checagem sozinha nao separa unit de fundo -- quem faz isso e o campo "type"
# devolvido pela API (ver coleta.listar_universo_brapi). Aqui ela serve para
# descartar BDR (34/35/39), opcoes e fracionarios.
_PADRAO_ACAO = re.compile(r"^[A-Z]{4}(3|4|5|6|7|8|11)$")


def eh_acao_b3(ticker: str) -> bool:
    """True quando o codigo tem formato de acao ou unit da B3.

    Nao distingue unit (ex.: TAEE11) de FII/ETF (ex.: HGLG11); use junto com o
    campo "type" da API quando ele estiver disponivel.
    """
    return bool(_PADRAO_ACAO.match(ticker.strip().upper()))


def normalizar(ticker: str) -> str:
    """Deixa o ticker no formato B3 (maiusculo, sem sufixo .SA)."""
    t = ticker.strip().upper()
    return t[:-3] if t.endswith(".SA") else t


def universo_padrao() -> list[str]:
    """Lista de fallback, ordenada e sem duplicatas."""
    return sorted({t for t in TICKERS_B3 if eh_acao_b3(t)})
