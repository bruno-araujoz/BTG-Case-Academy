"""
macro_tools.py — Ferramentas macroeconômicas (API SGS — Banco Central do Brasil)
Projeto: Agente Inteligente de Análise de Ofertas Primárias (BTG Pactual MVP)

Consulta séries oficiais do BCB para contextualizar análises de prêmio, spread e atratividade.
"""

import requests
from langchain.tools import tool

# ---------------------------------------------------------------------------
# Constantes — endpoints e fallbacks de mercado
# ---------------------------------------------------------------------------
BCB_TIMEOUT = 10

URL_SELIC = (
    "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json"
)
URL_IPCA_12M = (
    "https://api.bcb.gov.br/dados/serie/bcdata.sgs.13522/dados/ultimos/1?formato=json"
)

SELIC_FALLBACK = "10.50"
IPCA_FALLBACK = "4.50"


def _consultar_serie_bcb(url: str) -> tuple[str, str] | None:
    """
    Busca o último valor de uma série SGS do BCB.
    Retorna (valor, data) ou None em caso de falha ou resposta inválida.
    """
    response = requests.get(url, timeout=BCB_TIMEOUT)
    response.raise_for_status()

    dados = response.json()
    if not isinstance(dados, list) or len(dados) == 0:
        return None

    registro = dados[0]
    if not isinstance(registro, dict):
        return None

    valor = registro.get("valor")
    data = registro.get("data")
    if valor is None or data is None:
        return None

    return str(valor).strip(), str(data).strip()


@tool
def consultar_taxa_selic_atual() -> str:
    """
    Consulta a Taxa Selic Meta (% a.a.) definida pelo COPOM — série SGS 432 do BCB.
    Use esta ferramenta para obter o cenário de juros básicos do Brasil antes de avaliar
    prêmio, spread real ou atratividade de ofertas de Renda Fixa.
  """
    try:
        resultado = _consultar_serie_bcb(URL_SELIC)
        if resultado is None:
            raise ValueError("Resposta da API do BCB sem dados válidos para a Selic.")

        valor, data = resultado
        return (
            f"A taxa Selic Meta atual definida pelo COPOM é de {valor}% ao ano, "
            f"atualizada em {data}."
        )
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        return (
            f"[AVISO] Não foi possível consultar a API do Banco Central (Selic): {e}. "
            f"Utilize como referência de mercado a taxa Selic Meta padrão de {SELIC_FALLBACK}% ao ano "
            f"para calcular o spread real e o veredito macroeconômico."
        )


@tool
def consultar_inflacao_ipca_acumulado() -> str:
    """
    Consulta o IPCA acumulado nos últimos 12 meses (%) — série SGS 13522 do BCB.
    Use esta ferramenta para contextualizar ofertas indexadas ao IPCA ou avaliar o prêmio
    real acima da inflação corrente no Brasil.
    """
    try:
        resultado = _consultar_serie_bcb(URL_IPCA_12M)
        if resultado is None:
            raise ValueError("Resposta da API do BCB sem dados válidos para o IPCA.")

        valor, data = resultado
        return (
            f"O IPCA acumulado dos últimos 12 meses é de {valor}%, atualizado em {data}."
        )
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        return (
            f"[AVISO] Não foi possível consultar a API do Banco Central (IPCA): {e}. "
            f"Utilize como referência de mercado o IPCA acumulado em 12 meses padrão de "
            f"{IPCA_FALLBACK}% para calcular o spread real e o veredito macroeconômico."
        )
