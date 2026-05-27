"""
app.py — Interface Streamlit (Fase 3)
Projeto: Agente Inteligente de Análise de Ofertas Primárias (BTG Pactual MVP)

Execução: streamlit run app.py
"""

import streamlit as st
import sqlite3
import os

# Importa a função do agente LangChain
from agent import fazer_pergunta_ao_agente

# ---------------------------------------------------------------------------
# Conexão com o banco (leitura para sidebar)
# ---------------------------------------------------------------------------
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "projeto_btg.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# Configuração da Página
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="BTG Pactual - Inteligência em Ofertas Primárias",
    page_icon="📊",
    layout="wide",
)

# ---------------------------------------------------------------------------
# CSS customizado para visual profissional
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    /* Esconde o menu hamburger e o rodapé padrão do Streamlit */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    /* Cards da sidebar */
    .oferta-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border: 1px solid #0f3460;
        border-radius: 10px;
        padding: 16px;
        margin-bottom: 12px;
        color: #e0e0e0;
    }
    .oferta-card h4 {
        color: #00d4aa;
        margin: 0 0 8px 0;
        font-size: 16px;
    }
    .oferta-card p {
        margin: 2px 0;
        font-size: 13px;
        color: #b0b0b0;
    }
    .oferta-card .volume {
        color: #4fc3f7;
        font-weight: 600;
        font-size: 14px;
    }
    .oferta-card .rating {
        color: #ffd54f;
        font-weight: 600;
    }
    .oferta-card .status-tag {
        display: inline-block;
        background: #0f3460;
        color: #4fc3f7;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 11px;
        margin-top: 6px;
    }

    /* Header principal */
    .main-header {
        text-align: center;
        padding: 10px 0 20px 0;
    }
    .main-header h1 {
        color: #ffffff;
        font-size: 28px;
        margin-bottom: 4px;
    }
    .main-header p {
        color: #888;
        font-size: 14px;
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# SIDEBAR — Resumo das Ofertas Primárias
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 📋 Ofertas Primárias")
    st.markdown("---")

    try:
        conn = get_connection()
        cur = conn.execute("""
            SELECT op.id, op.ticker, op.tipo_ativo, op.emissor, op.volume_total,
                   op.status, op.rating, op.tipo_empresa,
                   ef.alavancagem, ef.tag_credito
            FROM ofertas_primarias op
            LEFT JOIN emissor_financeiro ef ON op.cnpj_emissor = ef.cnpj
            ORDER BY op.id
        """)
        ofertas = cur.fetchall()
        conn.close()

        if ofertas:
            for o in ofertas:
                volume_fmt = f"R$ {o['volume_total']:,.0f}".replace(",", ".")
                alav = f"{o['alavancagem']}x" if o['alavancagem'] else "N/A"
                tag = o['tag_credito'] or ""

                with st.expander(f"📌 {o['ticker']} - {o['emissor']}"):
                    st.markdown(f"**Tipo de Ativo:** {o['tipo_ativo']} ({o['tipo_empresa']})")
                    st.markdown(f"**Volume Total:** 💰 {volume_fmt}")
                    st.markdown(f"**Rating:** ⭐ {o['rating']}")
                    st.markdown(f"**Alavancagem:** 📐 {alav}")
                    if tag:
                        st.markdown(f"**Tag de Crédito:** 🏷️ {tag}")
                    st.info(f"Status: {o['status']}")
        else:
            st.info("Nenhuma oferta cadastrada no banco de dados.")

    except Exception as e:
        st.error(f"Erro ao carregar ofertas: {e}")

    st.markdown("---")
    st.caption("MVP Inteli Academy · Case BTG Pactual")


# ---------------------------------------------------------------------------
# ÁREA PRINCIPAL — Chat com o Agente
# ---------------------------------------------------------------------------
st.markdown("""
<div class="main-header">
    <h1>📊 BTG Pactual — Inteligência em Ofertas Primárias</h1>
    <p>Assistente de análise de renda fixa corporativa · Debêntures, CRI e CRA</p>
</div>
""", unsafe_allow_html=True)

# Inicializa o histórico de mensagens na sessão
if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "Olá! Sou o assistente de análise de ofertas primárias do BTG Pactual. "
                "Posso consultar emissões, analisar riscos de crédito, verificar covenants "
                "e comparar taxas entre corretoras.\n\n"
                "**Experimente perguntar:**\n"
                "- *Quais são as ofertas primárias disponíveis?*\n"
                "- *Qual o risco de crédito da Rede D'Or?*\n"
                "- *O que dizem os covenants da Aegea?*\n"
                "- *Compare as taxas da debênture RDOR11.*"
            ),
        }
    ]

# Exibe todas as mensagens do histórico
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Input do usuário
if prompt := st.chat_input("Digite sua pergunta sobre ofertas primárias..."):
    # Adiciona a mensagem do usuário ao histórico
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Chama o agente e exibe a resposta
    with st.chat_message("assistant"):
        with st.spinner("🔍 Analisando emissão e prospecto..."):
            try:
                historico = st.session_state.messages[:-1]
                resposta = fazer_pergunta_ao_agente(prompt, historico=historico)
            except Exception as e:
                resposta = f"⚠️ Erro ao processar sua pergunta: {e}"

        st.markdown(resposta)

    # Salva a resposta no histórico
    st.session_state.messages.append({"role": "assistant", "content": resposta})
