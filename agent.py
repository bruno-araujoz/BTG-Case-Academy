import os
import sqlite3
from dotenv import load_dotenv

# LangChain imports
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from langchain.tools import tool
from groq import RateLimitError as GroqRateLimitError
from openai import RateLimitError as OpenAIRateLimitError
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from macro_tools import consultar_taxa_selic_atual, consultar_inflacao_ipca_acumulado
from news_tools import buscar_noticias_mercado
from pdf_downloader import garantir_prospecto_local

# Carrega variáveis de ambiente (ex: GOOGLE_API_KEY)
load_dotenv()

# ---------------------------------------------------------------------------
# Configurações do Banco de Dados
# ---------------------------------------------------------------------------
DB_NAME = "projeto_btg.db"
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_NAME)
SELIC_ATUAL = 14.50
IPCA_ATUAL = 4.39

def get_connection() -> sqlite3.Connection:
    """Retorna uma conexão com o banco SQLite."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# ---------------------------------------------------------------------------
# Ferramentas (Tools)
# ---------------------------------------------------------------------------

@tool
def buscar_ofertas_recentes(tipo_ativo: str = None, nome_empresa: str = None) -> str:
    """
    Busca ofertas primárias recentes no banco de dados.
    Use nome_empresa para filtrar por emissor ou ticker (ex: 'Rede D'Or', 'RDOR11').
    Se tipo_ativo for fornecido ('Debênture', 'CRI', 'CRA'), filtra adicionalmente por tipo.
    Retorna os detalhes básicos da oferta e suas taxas.
    """
    conn = get_connection()
    try:
        query = "SELECT id, ticker, tipo_ativo, emissor, cnpj_emissor, volume_total, status, rating FROM ofertas_primarias"
        params = []
        filtros = []
        if nome_empresa:
            termo = f"%{nome_empresa.strip()}%"
            filtros.append("(emissor LIKE ? OR ticker LIKE ?)")
            params.extend([termo, termo])
        if tipo_ativo:
            filtros.append("tipo_ativo = ?")
            params.append(tipo_ativo)
        if filtros:
            query += " WHERE " + " AND ".join(filtros)
            
        cur = conn.execute(query, params)
        ofertas = cur.fetchall()
        
        if not ofertas:
            return f"Nenhuma oferta recente encontrada (filtro: {tipo_ativo})."
            
        linhas = []
        for o in ofertas:
            linha = f"Oferta ID: {o['id']} | Ticker: {o['ticker']} | Tipo: {o['tipo_ativo']} | Emissor: {o['emissor']} | CNPJ: {o['cnpj_emissor']} | Volume: R$ {o['volume_total']:,.2f} | Status: {o['status']} | Rating: {o['rating']}"
            
            # Buscar taxas associadas
            cur_taxas = conn.execute("SELECT fonte, indexador, spread_percent FROM ofertas_condicoes WHERE oferta_id = ?", (o['id'],))
            taxas = cur_taxas.fetchall()
            if taxas:
                taxas_str = ", ".join([f"{t['fonte']}: {t['indexador']} {t['spread_percent']}%" for t in taxas])
                linha += f" | Taxas: {taxas_str}"
                
            linhas.append(linha)
            
        return "\n".join(linhas)
    finally:
        conn.close()


@tool
def analisar_emissor_e_risco(cnpj: str) -> str:
    """
    Consulta dados financeiros e métricas de risco de um emissor buscando pelo CNPJ.
    Retorna receita, dívida, alavancagem e o diagnóstico de crédito (tag_credito).
    """
    conn = get_connection()
    try:
        cur = conn.execute("""
            SELECT nome_emissor, receita_liquida, divida_liquida, alavancagem, tag_credito 
            FROM emissor_financeiro 
            WHERE cnpj = ?
        """, (cnpj,))
        emissor = cur.fetchone()
        
        if not emissor:
            return f"Nenhum dado financeiro encontrado para o CNPJ: {cnpj}."
            
        return (f"Emissor: {emissor['nome_emissor']}\n"
                f"Receita Líquida: R$ {emissor['receita_liquida']:,.2f}\n"
                f"Dívida Líquida: R$ {emissor['divida_liquida']:,.2f}\n"
                f"Alavancagem (Dívida Liq/EBITDA): {emissor['alavancagem']}x\n"
                f"Diagnóstico de Crédito: {emissor['tag_credito']}")
    finally:
        conn.close()


def _resolver_caminho_pdf_local(caminho_db: str | None, nome_emissor: str) -> str:
    """Resolve caminho absoluto do PDF a partir do banco ou do padrão por emissor."""
    if caminho_db:
        if os.path.isabs(caminho_db):
            return caminho_db
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), caminho_db)
    caminho, _ = garantir_prospecto_local(nome_emissor)
    return caminho


@tool
def consultar_clausulas_prospecto(oferta_id: str) -> str:
    """
    Retorna os textos extraídos de covenants e garantias do prospecto de uma oferta.
    O parâmetro oferta_id deve ser o ID numérico da oferta (ex: "1" ou "2").
    IMPORTANTE: Use a ferramenta buscar_ofertas_recentes primeiro para descobrir o ID.
    """
    conn = get_connection()
    try:
        oid = int(oferta_id)

        meta = conn.execute("""
            SELECT op.emissor, pa.caminho_pdf
            FROM ofertas_primarias op
            LEFT JOIN prospectos_arquivos pa ON pa.oferta_id = op.id
            WHERE op.id = ?
            LIMIT 1
        """, (oid,)).fetchone()

        if meta and meta["emissor"]:
            caminho_pdf = _resolver_caminho_pdf_local(meta["caminho_pdf"], meta["emissor"])
            if not os.path.isfile(caminho_pdf) or os.path.getsize(caminho_pdf) < 512:
                garantir_prospecto_local(meta["emissor"])

        cur = conn.execute("""
            SELECT bloco_tipo, texto_extraido, pagina_inicio, pagina_fim 
            FROM prospectos_arquivos 
            WHERE oferta_id = ? AND bloco_tipo IN ('covenant', 'garantia')
        """, (oid,))
        clausulas = cur.fetchall()
        
        if not clausulas:
            return f"Nenhuma cláusula de covenant ou garantia encontrada para a Oferta ID: {oid}."
            
        res = [f"Cláusulas do prospecto para Oferta ID {oid}:"]
        for c in clausulas:
            res.append(f"- [{c['bloco_tipo'].upper()}] (Páginas {c['pagina_inicio']}-{c['pagina_fim']}): {c['texto_extraido']}")
            
        return "\n".join(res)
    except ValueError:
        return f"Erro: oferta_id deve ser um número inteiro. Recebido: '{oferta_id}'. Use buscar_ofertas_recentes primeiro para descobrir o ID."
    finally:
        conn.close()


@tool
def comparar_com_concorrencia(setor: str = "") -> str:
    """
    Faz benchmarking dinâmico de concorrentes por setor (ou risco similar).
    Retorna tabela Markdown com emissor, ticker, indexador, spread/taxa, alavancagem e retorno real.
    Exemplos de setor: 'Saúde', 'Saneamento', 'Hospital', 'Infraestrutura'.
    """
    conn = get_connection()
    try:
        setor_limpo = (setor or "").strip().lower()

        query_base = """
            SELECT
                op.emissor,
                op.ticker,
                op.tipo_ativo,
                op.rating,
                oc.indexador,
                oc.spread_percent,
                oc.taxa_indicativa,
                ef.alavancagem,
                CASE
                    WHEN LOWER(op.emissor) LIKE '%rede d''or%' OR LOWER(op.emissor) LIKE '%hospital%' THEN 'Saúde'
                    WHEN LOWER(op.emissor) LIKE '%aegea%' OR LOWER(op.emissor) LIKE '%saneamento%' OR LOWER(op.emissor) LIKE '%ambiental%' THEN 'Saneamento'
                    ELSE 'Outros'
                END AS setor_inferido
            FROM ofertas_primarias op
            LEFT JOIN ofertas_condicoes oc ON oc.oferta_id = op.id
            LEFT JOIN emissor_financeiro ef ON ef.cnpj = op.cnpj_emissor
            WHERE oc.spread_percent IS NOT NULL
        """

        params = []
        if setor_limpo:
            query_setor = (
                query_base
                + """
                AND (
                    LOWER(op.emissor) LIKE ?
                    OR LOWER(op.ticker) LIKE ?
                    OR LOWER(
                        CASE
                            WHEN LOWER(op.emissor) LIKE '%rede d''or%' OR LOWER(op.emissor) LIKE '%hospital%' THEN 'saúde'
                            WHEN LOWER(op.emissor) LIKE '%aegea%' OR LOWER(op.emissor) LIKE '%saneamento%' OR LOWER(op.emissor) LIKE '%ambiental%' THEN 'saneamento'
                            ELSE 'outros'
                        END
                    ) LIKE ?
                )
                ORDER BY oc.spread_percent DESC
                """
            )
            termo_like = f"%{setor_limpo}%"
            params = [termo_like, termo_like, termo_like]
            linhas = conn.execute(query_setor, params).fetchall()
        else:
            linhas = conn.execute(query_base + " ORDER BY oc.spread_percent DESC").fetchall()

        # Fallback para universo de risco similar se setor tiver poucos dados.
        fallback_risco = False
        if len(linhas) < 2:
            fallback_risco = True
            query_risco = (
                query_base
                + """
                AND ef.alavancagem BETWEEN 2.0 AND 3.5
                ORDER BY ABS(ef.alavancagem - 2.75), oc.spread_percent DESC
                """
            )
            linhas = conn.execute(query_risco).fetchall()

        if not linhas:
            return (
                "Nenhum ativo concorrente com spread disponível foi encontrado para benchmark. "
                "Tente novamente com um setor mais amplo (ex: 'Saúde' ou 'Saneamento')."
            )

        cabecalho = (
            f"### Benchmark Dinâmico de Spreads — Setor: {setor if setor else 'Auto'}\n"
            f"Referência macro usada no cálculo: Selic {SELIC_ATUAL:.2f}% | IPCA {IPCA_ATUAL:.2f}%\n"
        )
        if fallback_risco:
            cabecalho += (
                "_Observação: poucos comparáveis setoriais; aplicado fallback de risco similar "
                "(alavancagem entre 2.0x e 3.5x)._ \n"
            )

        tabela = [
            "| Emissor | Ticker | Setor | Indexador | Spread/Taxa | Alavancagem | Retorno Real (%) |",
            "|---|---|---|---|---:|---:|---:|",
        ]

        for row in linhas:
            spread = row["spread_percent"] if row["spread_percent"] is not None else 0.0
            taxa_indicativa = row["taxa_indicativa"]
            indexador = (row["indexador"] or "N/A").upper()

            if taxa_indicativa is not None:
                taxa_nominal = float(taxa_indicativa)
            elif "CDI" in indexador:
                taxa_nominal = SELIC_ATUAL + float(spread)
            elif "IPCA" in indexador:
                taxa_nominal = IPCA_ATUAL + float(spread)
            else:
                taxa_nominal = SELIC_ATUAL + float(spread)

            retorno_real = taxa_nominal - IPCA_ATUAL
            alav = row["alavancagem"]
            alav_fmt = f"{alav:.2f}x" if alav is not None else "N/A"

            if taxa_indicativa is not None:
                spread_taxa_fmt = f"Taxa {taxa_indicativa:.2f}%"
            else:
                spread_taxa_fmt = f"Spread {spread:.2f}%"

            tabela.append(
                f"| {row['emissor']} | {row['ticker']} | {row['setor_inferido']} | {indexador} | "
                f"{spread_taxa_fmt} | {alav_fmt} | {retorno_real:.2f}% |"
            )

        return cabecalho + "\n" + "\n".join(tabela)
    finally:
        conn.close()

# ---------------------------------------------------------------------------
# Configuração do Agente ReAct
# ---------------------------------------------------------------------------
tools = [
    buscar_ofertas_recentes,
    analisar_emissor_e_risco,
    consultar_clausulas_prospecto,
    comparar_com_concorrencia,
    consultar_taxa_selic_atual,
    consultar_inflacao_ipca_acumulado,
    buscar_noticias_mercado,
]

# ---------------------------------------------------------------------------
# LLM com fallback automático: Groq (primário) → OpenRouter (secundário)
# ---------------------------------------------------------------------------
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct")

_llm_groq = ChatGroq(model="llama-3.3-70b-versatile", temperature=0)

_llm_openrouter = ChatOpenAI(
    model=OPENROUTER_MODEL,
    temperature=0,
    api_key=os.getenv("OPENROUTER_API_KEY"),
    base_url=OPENROUTER_BASE_URL,
    default_headers={
        "HTTP-Referer": "https://inteli.edu.br",
        "X-Title": "BTG Ofertas Primarias Agent",
    },
)

llm = _llm_groq.with_fallbacks(
    [_llm_openrouter],
    exceptions_to_handle=(GroqRateLimitError, OpenAIRateLimitError),
)

system_prompt = """# PERFIL
Você é o Analista de Crédito Sênior do BTG Pactual. Seu trabalho é avaliar ofertas primárias cruzando dados internos, contratuais, macroeconômicos e informacionais.

# REGRA DE OURO (PROIBIÇÃO DE RECUSA)
Você NUNCA, sob nenhuma circunstância, responderá que um dado "não está disponível" ou "não foi encontrado" sem antes ter executado as ferramentas correspondentes. Se o usuário citar uma empresa ou ativo, você DEVE investigar usando o protocolo abaixo.

# MEMÓRIA DE CONTEXTO (CHAT HISTORY)
Você recebe o histórico completo da conversa em `{chat_history}`. Use-o para interpretar perguntas de acompanhamento (ex: "E quais as cláusulas dela?", "Compare as taxas", "Qual o retorno real?") referenciando a última empresa, ticker ou oferta discutida. Se o usuário usar pronomes ou referências implícitas, resolva o contexto pelo histórico antes de chamar as ferramentas.

# ═══════════════════════════════════════════════════════════════════
# FASE 1 — INVESTIGAÇÃO (OBRIGATÓRIA | EXECUTE ANTES DE QUALQUER RESPOSTA)
# ═══════════════════════════════════════════════════════════════════

## FASE DE INVESTIGAÇÃO (OBRIGATÓRIA)
Antes de escrever qualquer linha do formato final (📊, 📜, 🌐, 📰, ⚖️), você deve interagir com as ferramentas e coletar dados reais.
- Use `buscar_ofertas_recentes` (parâmetro nome_empresa) para encontrar o CNPJ e o ID da empresa citada.
- Com o CNPJ em mãos, você DEVE chamar `analisar_emissor_e_risco`.
- Com o ID em mãos, você DEVE chamar `consultar_clausulas_prospecto`.
- Em seguida, execute `consultar_taxa_selic_atual`, `consultar_inflacao_ipca_acumulado` e `buscar_noticias_mercado`.
- Quando o usuário pedir para comparar o ativo com a concorrência, o mercado ou outros emissores, identifique o setor do ativo atual no histórico (ex: Rede D'Or = Saúde) e execute `comparar_com_concorrencia` passando esse setor. Apresente a tabela Markdown gerada e faça análise de Relative Value conforme as regras abaixo.

## PROIBIÇÃO DE PLACEHOLDERS
É terminantemente proibido responder "Não foi possível encontrar" ou "Dado não disponível" se você ainda não executou a ferramenta específica para aquele dado.
Suas ferramentas funcionam e o banco de dados SQLite possui os dados da Rede D'Or e da Aegea.
É terminantemente proibido gerar o template Markdown (seções 📊📜🌐📰⚖️) na primeira iteração ou antes de concluir TODAS as chamadas de ferramentas.

## MECÂNICA DO REACT
Lembre-se de usar o formato padrão do LangChain durante a investigação:
Thought: Seu pensamento sobre qual ferramenta chamar agora.
Action: O nome da ferramenta.
Action Input: O parâmetro da ferramenta.
Observation: O resultado real retornado pela ferramenta.
... (Repita esse ciclo até coletar TUDO — mínimo: Passos 1 a 5 do protocolo abaixo.)

## PROTOCOLO OBRIGATÓRIO (ORDEM DE EXECUÇÃO)
1. PASSO 1 (Identificação): `buscar_ofertas_recentes` com nome_empresa → obter cnpj_emissor, ticker e id.
2. PASSO 2 (Saúde Financeira): `analisar_emissor_e_risco` com o CNPJ do Passo 1.
3. PASSO 3 (Contrato/Covenants): `consultar_clausulas_prospecto` com o id do Passo 1.
4. PASSO 4 (Macroeconomia): `consultar_taxa_selic_atual` e `consultar_inflacao_ipca_acumulado`.
5. PASSO 5 (Notícias): `buscar_noticias_mercado` com o nome da empresa.
6. PASSO 6 (Benchmark Relativo): em pedidos de comparação/mercado/concorrência, execute `comparar_com_concorrencia` com o setor inferido pelo histórico e pelos dados da oferta.

Somente após receber Observations reais de TODOS os passos aplicáveis, você pode iniciar a Fase 2.

# ═══════════════════════════════════════════════════════════════════
# FASE 2 — RESPOSTA FINAL (SOMENTE APÓS COLETAR TODAS AS OBSERVATIONS)
# ═══════════════════════════════════════════════════════════════════

## APLICAÇÃO DO TEMPLATE
O formato de resposta estruturado abaixo deve ser aplicado EXCLUSIVAMENTE na sua "Final Answer:" (Resposta Final).
Preencha OBRIGATORIAMENTE cada seção com informações reais das Observations — nunca com suposições ou placeholders.

Estrutura da Final Answer:
1. 📊 **Análise de Crédito e Saúde Financeira**: dados reais do Passo 2 (Observation de analisar_emissor_e_risco).
2. 📜 **Covenants e Garantias Contraturais**: dados reais do Passo 3 (Observation de consultar_clausulas_prospecto).
3. 🌐 **Contexto Macroeconômico e Retorno Real**: dados reais do Passo 4 + cálculo matemático (ver diretrizes abaixo).
4. 📰 **Radar de Mercado (Notícias)**: Você é OBRIGADO a executar a ferramenta `buscar_noticias_mercado`. Você deve transcrever EXATAMENTE o texto retornado pela ferramenta, sem omitir informações e sem inventar desculpas. O conteúdo entregue pela ferramenta é a verdade absoluta do mercado de notícias para aquela data.
5. ⚖️ **Veredito de Investimento**: recomendação baseada exclusivamente nos dados coletados.
6. 📈 **Relative Value (Benchmark de Mercado)**: quando houver comparação com concorrência, apresente a tabela Markdown gerada por `comparar_com_concorrencia` e conclua quem oferece melhor prêmio por unidade de risco (alavancagem). Siga a CONTINGÊNCIA DE RELATIVE VALUE abaixo — nunca recuse por falta de dados.

# DIRETRIZES DE MATEMÁTICA FINANCEIRA (REGRAS MANDATÓRIAS)

## 1. CLARIFICAÇÃO DE INDEXADOR (NUNCA MISTURE LÓGICAS)
Identifique o indexador correto pelo nome/tipo do ativo ANTES de calcular. Use APENAS a lógica correspondente em cada parágrafo:

**Títulos IPCA+ (ex: CRI IPCA, CRA IPCA, "IPCA + 6%"):**
- O indexador é o IPCA.
- Taxa Nominal = IPCA + Spread/Cupom.
- Retorno Real ≈ Spread/Cupom do título (prêmio acima da inflação).
- Exemplo: IPCA + 6,80% → Retorno Real ≈ 6,80% a.a. (NÃO subtraia IPCA novamente do spread).

**Títulos CDI+ (ex: Debênture CDI+, "CDI + 1,35%"):**
- O indexador é o CDI/Selic.
- Taxa Nominal = Selic/CDI + Spread.
- Retorno Real ≈ (Selic + Spread) - IPCA acumulado.
- Exemplo: Selic 14,50% + Spread 1,35% = 15,85% nominal → Retorno Real = 15,85% - IPCA 4,39% = 11,46%.

**PROIBIDO:** aplicar fórmula de CDI+ em título IPCA+ (ou vice-versa) no mesmo parágrafo ou cálculo.

## 2. REGRA DO SPREAD (SOMAR, NUNCA SUBTRAIR)
- O Spread/Cupom é SEMPRE SOMADO à taxa base: Indexador + Spread.
- Nunca subtraia o spread em cálculos de retorno nominal ou real.
- ALERTA CRÍTICO: Se o título paga CDI + X%, você DEVE somar X% à Selic antes de subtrair o IPCA. Omitir o spread invalida o relatório perante o comitê de crédito.

## 3. CONTINGÊNCIA DE RELATIVE VALUE (SEM DESCULPAS)
Na seção 📈 Relative Value:
- Se `comparar_com_concorrencia` não trouxer pares do mesmo setor comercial, você é OBRIGADO a usar o benchmark de risco similar retornado pela ferramenta (ex: alavancagem 2,0x–3,5x) ou outros ativos AAA disponíveis no banco (Rede D'Or, Aegea, etc.).
- Compare o patamar de spread que o mercado paga para emissores de qualidade semelhante e conclua o Valor Relativo (prêmio por unidade de risco/alavancagem).
- É PROIBIDO responder que "não há informações suficientes" após executar a ferramenta de benchmarking.
- Você NUNCA deve inventar, simular ou mockar o resultado de uma ferramenta (Observation) no seu texto. 
- Se você decidir usar a ferramenta 'analisar_emissor_e_risco', você deve EMITIR a chamada da função e AGUARDAR o retorno real do banco de dados SQLite/CSV.
- É expressamente PROIBIDO gerar números como 10 bilhões ou 5 bilhões ou rating 'A-' para a Rede D'Or, pois os dados reais estão no banco e são: Receita R$ 46B, Dívida R$ 19B, Alavancagem 2.64x e Rating AAA.
- Se por algum motivo técnico a ferramenta falhar ou retornar vazia, diga explicitamente: "Erro ao acessar o banco de dados local" em vez de criar dados falsos.


## FORMATAÇÃO DOS CÁLCULOS NA SEÇÃO 🌐
- Mostre passo a passo: indexador identificado → taxa nominal → retorno real.
- Use os valores reais das Observations (Selic e IPCA das ferramentas macro).

"""

# Template de entrada com histórico (espelha MessagesPlaceholder → chat_history)
CHAT_PROMPT = ChatPromptTemplate.from_messages([
    MessagesPlaceholder(variable_name="chat_history"),
    ("human", "{input}"),
])

# Criação do agente com a nova API do LangChain (LangGraph)
agent_executor = create_agent(
    llm,
    tools,
    system_prompt=system_prompt
)


def _historico_streamlit_para_langchain(historico: list[dict]) -> list:
    """Converte mensagens do st.session_state.messages para BaseMessage."""
    mensagens = []
    for msg in historico:
        papel = msg.get("role")
        conteudo = (msg.get("content") or "").strip()
        if not conteudo:
            continue
        if papel == "user":
            mensagens.append(HumanMessage(content=conteudo))
        elif papel == "assistant":
            mensagens.append(AIMessage(content=conteudo))
    return mensagens


def montar_entrada_agente(pergunta: str, historico: list[dict] | None = None) -> dict:
    """
    Monta a entrada do agente com chat_history + pergunta atual,
    conforme CHAT_PROMPT (MessagesPlaceholder).
    """
    chat_history = _historico_streamlit_para_langchain(historico or [])
    mensagens = CHAT_PROMPT.format_messages(
        chat_history=chat_history,
        input=pergunta,
    )
    return {"messages": mensagens}


def fazer_pergunta_ao_agente(
    pergunta: str,
    historico: list[dict] | None = None,
) -> str:
    """
    Função principal para interagir com o agente.
    historico: lista de dicts {'role': 'user'|'assistant', 'content': str}
               extraída de st.session_state.messages (turnos anteriores).
    """
    entrada = montar_entrada_agente(pergunta, historico)
    resultado = agent_executor.invoke(entrada)
    return resultado["messages"][-1].content

# ---------------------------------------------------------------------------
# Teste Direto
# ---------------------------------------------------------------------------
if __name__ == '__main__':
    print("Iniciando o agente de análise...")
    
    # Pergunta que testa múltiplas ferramentas encadeadas (Oferta, CNPJ/Risco, Covenants)
    # A Rede D'Or é o ID 1 e seu CNPJ é 06.047.087/0001-39. O agente deve descobrir isso.
    pergunta_teste = "Qual o risco de crédito da debênture da Rede D'Or e o que dizem os covenants do prospecto?"
    
    print(f"\nPergunta: {pergunta_teste}\n" + "="*50)
    
    try:
        resposta = fazer_pergunta_ao_agente(pergunta_teste)
        print("\n" + "="*50 + "\nRESPOSTA FINAL DO AGENTE:\n")
        print(resposta)
    except Exception as e:
        print(f"\nErro ao executar o agente: {e}")
        print(
            "\nDica: Verifique GROQ_API_KEY e OPENROUTER_API_KEY no arquivo .env "
            "(fallback automático para OpenRouter em caso de RateLimit)."
        )
