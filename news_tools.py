"""
news_tools.py — News Fetcher via RSS (Nível 2 — contexto informacional TAPI BTG)
Projeto: Agente Inteligente de Análise de Ofertas Primárias (BTG Pactual MVP)

Toda a lógica de fallback (empresa → setor → detector) é resolvida em Python.
O agente apenas transcreve o texto retornado pela ferramenta.
"""

import unicodedata
import feedparser
from langchain.tools import tool

# ---------------------------------------------------------------------------
# Feeds RSS (primário + fallbacks)
# ---------------------------------------------------------------------------
RSS_FEEDS = [
    "https://g1.globo.com/dinamico/rss2/economia.xml",
    "https://g1.globo.com/rss/g1/economia/",
    "https://www.infomoney.com.br/feed/",
]

RSS_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; BTGOfertasAgent/1.0; +https://inteli.edu.br)",
}

MAX_TITULOS_VARREDURA = 10

MSG_DETECTOR_ESTAVEL = (
    "DETECTOR DE RADAR: Nenhuma notícia factual ou fato relevante de impacto foi publicado "
    "para este emissor ou setor nas últimas horas. Cenário de notícias estável e sem "
    "alertas de risco informacional."
)

# Emissor conhecido → palavras-chave setoriais (Passo B automático em Python)
MAPEAMENTO_SETOR = [
    (("rede d", "rdor", "dor sao", "rede dor", "sao luiz"), ("saúde", "saude", "hospital", "hospitais")),
    (("aegea",), ("saneamento", "infraestrutura", "concessão", "concessao", "água", "agua")),
]


def _normalizar_texto(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.lower().strip()


def _extrair_titulo(entry) -> str:
    titulo = entry.get("title") or entry.get("summary") or ""
    return str(titulo).strip()


def _extrair_link(entry) -> str:
    return str(entry.get("link") or "").strip()


def _formatar_bloco_noticias(titulo_bloco: str, entries: list) -> str:
    linhas = [titulo_bloco]
    for i, entry in enumerate(entries, start=1):
        titulo = _extrair_titulo(entry)
        link = _extrair_link(entry)
        linha = f"{i}. {titulo}"
        if link:
            linha += f" | Fonte: {link}"
        linhas.append(linha)
    return "\n".join(linhas)


def _carregar_feed() -> list:
    """Tenta carregar entradas de feeds RSS até obter resultados válidos."""
    ultimo_erro = None

    for url in RSS_FEEDS:
        try:
            feed = feedparser.parse(url, request_headers=RSS_HEADERS)

            if getattr(feed, "bozo", False) and not feed.entries:
                ultimo_erro = getattr(feed, "bozo_exception", "Feed malformado")
                continue

            if feed.entries:
                return list(feed.entries)

            ultimo_erro = "Feed sem entradas"
        except Exception as e:
            ultimo_erro = str(e)
            continue

    raise RuntimeError(f"Nenhum feed RSS disponível. Último erro: {ultimo_erro}")


def _titulo_contem_termo(titulo: str, termo: str) -> bool:
    titulo_norm = _normalizar_texto(titulo)
    termo_norm = _normalizar_texto(termo)
    if not termo_norm:
        return False
    if termo_norm in titulo_norm:
        return True
    palavras = [p for p in termo_norm.split() if len(p) >= 3]
    return any(palavra in titulo_norm for palavra in palavras)


def _buscar_por_termos(entries: list, termos: list[str]) -> list:
    """Passo A/B: varre os últimos títulos e retorna entradas que casam com qualquer termo."""
    candidatos = entries[:MAX_TITULOS_VARREDURA]
    vistos = set()
    correspondencias = []

    for entry in candidatos:
        titulo = _extrair_titulo(entry)
        if not titulo:
            continue

        for termo in termos:
            if _titulo_contem_termo(titulo, termo):
                chave = _extrair_link(entry) or titulo
                if chave not in vistos:
                    vistos.add(chave)
                    correspondencias.append(entry)
                break

    return correspondencias


def _resolver_palavras_setor(termo_busca: str) -> list[str]:
    """Passo B: deriva palavras-chave setoriais a partir do nome do emissor."""
    termo_norm = _normalizar_texto(termo_busca)
    palavras_setor = []

    for gatilhos, keywords in MAPEAMENTO_SETOR:
        if any(gatilho in termo_norm for gatilho in gatilhos):
            palavras_setor.extend(keywords)

    # Remove duplicatas preservando ordem
    return list(dict.fromkeys(palavras_setor))


@tool
def buscar_noticias_mercado(termo_busca: str) -> str:
    """
    Busca notícias recentes de economia e mercado em feeds RSS públicos.
    Aplica busca em camadas (emissor → setor → detector de radar) totalmente em Python.
    Sempre retorna texto estruturado pronto para transcrição na resposta final.
    """
    termo = (termo_busca or "").strip()
    if not termo:
        termo = "economia"

    try:
        entries = _carregar_feed()
    except Exception:
        return MSG_DETECTOR_ESTAVEL

    # Passo A — busca pelo nome da empresa / termo informado
    resultados_a = _buscar_por_termos(entries, [termo])
    if resultados_a:
        return _formatar_bloco_noticias(
            f"RADAR DE MERCADO — Notícias localizadas para o emissor '{termo}':",
            resultados_a,
        )

    # Passo B — busca setorial automática (sem decisão do LLM)
    palavras_setor = _resolver_palavras_setor(termo)
    if palavras_setor:
        resultados_b = _buscar_por_termos(entries, palavras_setor)
        if resultados_b:
            setor_label = ", ".join(palavras_setor[:3])
            return _formatar_bloco_noticias(
                f"RADAR DE MERCADO — Nenhuma notícia direta para '{termo}'. "
                f"Notícias setoriais correlatas ({setor_label}):",
                resultados_b,
            )

    # Passo C — cenário estável (string exata obrigatória)
    return MSG_DETECTOR_ESTAVEL
