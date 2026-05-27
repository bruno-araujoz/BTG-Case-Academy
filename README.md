# Inteligência em Ofertas Primárias — Case BTG Pactual

MVP acadêmico da **Inteli Academy** que simula um **Analista de Crédito Sênior** do BTG Pactual, capaz de avaliar ofertas primárias de renda fixa (Debêntures, CRI e CRA) cruzando dados internos, contratuais, macroeconômicos e informacionais — tudo via interface conversacional.

---

## Sumário

1. [Visão geral](#1-visão-geral)
2. [Objetivos e alinhamento TAPI BTG](#2-objetivos-e-alinhamento-tapi-btg)
3. [Arquitetura do sistema](#3-arquitetura-do-sistema)
4. [Stack tecnológica](#4-stack-tecnológica)
5. [Estrutura do repositório](#5-estrutura-do-repositório)
6. [Modelo de dados](#6-modelo-de-dados)
7. [Agente de IA (ReAct)](#7-agente-de-ia-react)
8. [Ferramentas do agente](#8-ferramentas-do-agente)
9. [Pipelines de ingestão (ETL)](#9-pipelines-de-ingestão-etl)
10. [Interface Streamlit](#10-interface-streamlit)
11. [Regras de negócio financeiro](#11-regras-de-negócio-financeiro)
12. [Resiliência e fallbacks](#12-resiliência-e-fallbacks)
13. [Instalação](#13-instalação)
14. [Configuração](#14-configuração)
15. [Como executar](#15-como-executar)
16. [Fluxo de uma análise completa](#16-fluxo-de-uma-análise-completa)
17. [Exemplos de perguntas](#17-exemplos-de-perguntas)
18. [Limitações conhecidas](#18-limitações-conhecidas)
19. [Roadmap sugerido](#19-roadmap-sugerido)
20. [Segurança](#20-segurança)

---

## 1. Visão geral

O projeto entrega um **assistente inteligente** para análise de **ofertas primárias** de renda fixa corporativa. O usuário interage em linguagem natural (chat) e o sistema:

- Identifica emissões no banco SQLite local
- Avalia saúde financeira e risco de crédito do emissor
- Consulta covenants e garantias de prospectos
- Contextualiza com **Selic** e **IPCA** (API do Banco Central)
- Monitora notícias de mercado (RSS)
- Compara spreads com concorrentes (benchmarking dinâmico)
- Produz relatório estruturado com veredito de investimento

O núcleo é um **agente ReAct** (LangChain + LangGraph) com **Llama 3.3 70B** (Groq), fallback automático para **OpenRouter** e **memória de conversa** integrada ao Streamlit.

---

## 2. Objetivos e alinhamento TAPI BTG

| Requisito TAPI | Implementação no MVP |
|----------------|----------------------|
| Dados internos de ofertas | SQLite + tools SQL |
| Análise de crédito do emissor | `analisar_emissor_e_risco` |
| Covenants / garantias | `consultar_clausulas_prospecto` + PDF parser |
| Contexto macro (Selic, IPCA) | `macro_tools.py` → API SGS BCB |
| Contexto informacional | `news_tools.py` → RSS |
| Correlação macro × taxa do ativo | Regras no `system_prompt` + cálculo em tools |
| Benchmark / Relative Value | `comparar_com_concorrencia` |
| Empresa aberta vs fechada | Rede D'Or (CVM) vs Aegea (prospecto) |

---

## 3. Arquitetura do sistema

```mermaid
flowchart TB
    subgraph UI["Camada de Apresentação"]
        ST[app.py — Streamlit Chat]
    end

    subgraph AI["Camada de Inteligência"]
        AG[agent.py — LangChain Agent ReAct]
        LLM1[Groq — Llama 3.3 70B]
        LLM2[OpenRouter — Fallback]
        MEM[Chat History — session_state]
    end

    subgraph TOOLS["Ferramentas @tool"]
        T1[buscar_ofertas_recentes]
        T2[analisar_emissor_e_risco]
        T3[consultar_clausulas_prospecto]
        T4[comparar_com_concorrencia]
        T5[consultar_taxa_selic_atual]
        T6[consultar_inflacao_ipca_acumulado]
        T7[buscar_noticias_mercado]
    end

    subgraph DATA["Camada de Dados"]
        DB[(projeto_btg.db — SQLite)]
    end

    subgraph ETL["Pipelines Offline"]
        E1[database.py — Seed]
        E2[cvm_scraper.py]
        E3[finance_loader.py]
        E4[pdf_parser.py]
        E5[pdf_downloader.py — JIT]
    end

    subgraph EXT["APIs Externas"]
        BCB[BCB SGS API]
        RSS[Feeds RSS — G1 / InfoMoney]
        CVM[CVM SRE API]
    end

    ST --> AG
    AG --> MEM
    AG --> LLM1
    LLM1 -.->|RateLimit| LLM2
    AG --> T1 & T2 & T3 & T4 & T5 & T6 & T7
    T1 & T2 & T3 & T4 --> DB
    T5 & T6 --> BCB
    T7 --> RSS
    T3 --> E5
    E1 & E2 & E3 & E4 --> DB
    E2 --> CVM
```

### Princípios de design

| Princípio | Descrição |
|-----------|-----------|
| **Monólito modular** | Scripts Python independentes, sem API REST intermediária |
| **Tools como fronteira** | O LLM só acessa dados via funções `@tool` com retorno `str` |
| **Fallback em Python** | Rede, RSS e PDF não travam o agente — lógica de contingência no código |
| **JIT seguro** | Download de PDF é efeito colateral interno, não altera o grafo ReAct |
| **Prompt como política** | Regras de negócio financeiro e protocolo de execução no `system_prompt` |

---

## 4. Stack tecnológica

| Camada | Tecnologia | Versão (referência) |
|--------|------------|---------------------|
| Linguagem | Python | 3.12+ |
| Agente | LangChain + LangGraph (`create_agent`) | 1.3.x |
| LLM primário | Groq — `llama-3.3-70b-versatile` | via langchain-groq |
| LLM fallback | OpenRouter — `meta-llama/llama-3.3-70b-instruct` | via langchain-openai |
| UI | Streamlit | 1.57.x |
| Banco | SQLite | embutido |
| PDF | pdfplumber | 0.11.x |
| HTTP | requests | 2.34.x |
| RSS | feedparser | 6.0.x |
| Dados tabulares | pandas | 3.0.x |
| Config | python-dotenv | 1.2.x |

---

## 5. Estrutura do repositório

```
Case do BTG/
├── agent.py              # Agente ReAct, tools SQL, LLM, prompt, memória de chat
├── app.py                # Interface Streamlit (chat + sidebar)
├── database.py           # Schema SQLite + seed mock (Rede D'Or, Aegea)
├── macro_tools.py        # Selic e IPCA — API BCB SGS
├── news_tools.py         # Notícias — RSS com fallback em camadas
├── pdf_downloader.py     # Download JIT de prospectos + contingência
├── pdf_parser.py         # Extração de covenants/garantias de PDF
├── finance_loader.py     # Carga de DFP/CVM via CSV
├── cvm_scraper.py        # Ingestão de ofertas reais — API CVM SRE
├── projeto_btg.db        # Banco SQLite (gerado)
├── data/
│   ├── dfp_cvm_mock.csv  # Demonstrativos financeiros mock
│   └── pdfs/           # Prospectos PDF locais
├── requirements.txt
├── .env.example
├── .env                  # Chaves (não versionar)
└── README.md
```

---

## 6. Modelo de dados

Banco: **`projeto_btg.db`** (SQLite, 4 tabelas relacionais).

```mermaid
erDiagram
    ofertas_primarias ||--o{ ofertas_condicoes : possui
    ofertas_primarias ||--o{ prospectos_arquivos : referencia
    ofertas_primarias }o--|| emissor_financeiro : "cnpj_emissor = cnpj"

    ofertas_primarias {
        int id PK
        text ticker
        text tipo_ativo "Debênture|CRI|CRA"
        text emissor
        text cnpj_emissor
        real volume_total
        text status
        text rating
        text tipo_empresa "Aberta|Fechada"
    }

    ofertas_condicoes {
        int id PK
        int oferta_id FK
        text fonte "ANBIMA|XP|BTG"
        text indexador
        real spread_percent
        real taxa_indicativa
    }

    emissor_financeiro {
        int id PK
        text cnpj
        text nome_emissor
        real receita_liquida
        real divida_liquida
        real alavancagem
        text tag_credito
    }

    prospectos_arquivos {
        int id PK
        int oferta_id FK
        text bloco_tipo "covenant|garantia"
        text texto_extraido
    }
```

### Cenários de demonstração (seed)

| ID | Ticker | Emissor | Tipo | Empresa | Indexador |
|----|--------|---------|------|---------|-----------|
| 1 | RDOR11 | Rede D'Or São Luiz S.A. | Debênture | Aberta | CDI+ |
| 2 | CRA-AEGEA-25 | Aegea Saneamento | CRA | Fechada | IPCA+ |

Ofertas adicionais podem ser inseridas via `cvm_scraper.py` (dados reais da API CVM).

---

## 7. Agente de IA (ReAct)

### Configuração

- **Framework:** `langchain.agents.create_agent` (grafo LangGraph)
- **Modelo primário:** `ChatGroq(model="llama-3.3-70b-versatile", temperature=0)`
- **Fallback:** `ChatOpenAI` apontando para OpenRouter via `.with_fallbacks()`
- **Exceções de fallback:** `GroqRateLimitError`, `OpenAIRateLimitError`

### Memória de conversa

O histórico do Streamlit (`st.session_state.messages`) é convertido em `HumanMessage` / `AIMessage` e injetado via:

```python
CHAT_PROMPT = ChatPromptTemplate.from_messages([
    MessagesPlaceholder(variable_name="chat_history"),
    ("human", "{input}"),
])
```

Isso permite perguntas de acompanhamento como *"E quais as cláusulas dela?"* sem perder o contexto da Rede D'Or.

### Protocolo de execução (2 fases)

**Fase 1 — Investigação (obrigatória):** o agente deve executar tools antes de gerar qualquer seção do relatório.

| Passo | Ferramenta | Objetivo |
|-------|-----------|----------|
| 1 | `buscar_ofertas_recentes` | ID, ticker, CNPJ |
| 2 | `analisar_emissor_e_risco` | Alavancagem, tag de crédito |
| 3 | `consultar_clausulas_prospecto` | Covenants e garantias |
| 4 | `consultar_taxa_selic_atual` + `consultar_inflacao_ipca_acumulado` | Cenário macro |
| 5 | `buscar_noticias_mercado` | Radar informacional |
| 6 | `comparar_com_concorrencia` | Benchmark (quando aplicável) |

**Fase 2 — Resposta final:** template Markdown com 6 seções (📊 📜 🌐 📰 ⚖️ 📈).

### API pública do agente

```python
from agent import fazer_pergunta_ao_agente

resposta = fazer_pergunta_ao_agente(
    pergunta="Qual o risco da debênture da Rede D'Or?",
    historico=[{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}],
)
```

---

## 8. Ferramentas do agente

### 8.1 `buscar_ofertas_recentes`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `nome_empresa` | str (opcional) | Filtra por emissor ou ticker (`LIKE`) |
| `tipo_ativo` | str (opcional) | `Debênture`, `CRI` ou `CRA` |

**Fonte:** SQLite — `ofertas_primarias` + `ofertas_condicoes`.

---

### 8.2 `analisar_emissor_e_risco`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `cnpj` | str | CNPJ do emissor |

**Retorna:** receita, dívida líquida, alavancagem (DL/EBITDA), `tag_credito`.

---

### 8.3 `consultar_clausulas_prospecto`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `oferta_id` | str | ID numérico da oferta |

**Comportamento JIT:** se o PDF não existir localmente, chama `garantir_prospecto_local()` automaticamente antes de consultar o banco.

**Fonte:** `prospectos_arquivos` (texto pré-extraído).

---

### 8.4 `comparar_com_concorrencia`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `setor` | str | Ex.: `Saúde`, `Saneamento` |

**Funcionalidades:**

- Query SQL com JOIN em ofertas, condições e emissor
- Inferência de setor por emissor (Saúde / Saneamento)
- **Fallback de risco:** se poucos pares setoriais, usa alavancagem 2,0x–3,5x
- Calcula **retorno real** por linha (CDI+ ou IPCA+)
- Retorna **tabela Markdown** pronta para o relatório

---

### 8.5 `consultar_taxa_selic_atual`

Consulta série **SGS 432** (Selic Meta % a.a.) — API BCB.

Fallback em falha: Selic padrão **10,50%**.

---

### 8.6 `consultar_inflacao_ipca_acumulado`

Consulta série **SGS 13522** (IPCA acumulado 12 meses) — API BCB.

Fallback em falha: IPCA padrão **4,50%**.

---

### 8.7 `buscar_noticias_mercado`

| Parâmetro | Tipo | Descrição |
|-----------|------|-----------|
| `termo_busca` | str | Nome da empresa ou setor |

**Busca em camadas (100% Python):**

1. **Passo A:** match por nome do emissor nos últimos 10 títulos RSS
2. **Passo B:** match setorial automático (ex.: Rede D'Or → saúde/hospital)
3. **Passo C:** mensagem fixa `DETECTOR DE RADAR` (cenário estável)

O agente deve **transcrever exatamente** o retorno — sem inventar desculpas.

---

## 9. Pipelines de ingestão (ETL)

Scripts executados **offline** (fora do loop ReAct):

| Script | Comando | Função |
|--------|---------|--------|
| `database.py` | `python database.py` | Cria tabelas + seed Rede D'Or e Aegea |
| `cvm_scraper.py` | `python cvm_scraper.py` | Busca ofertas na API CVM SRE |
| `finance_loader.py` | `python finance_loader.py` | Carrega `data/dfp_cvm_mock.csv` |
| `pdf_parser.py` | `python pdf_parser.py` | Extrai covenants de PDF → SQLite |
| `pdf_downloader.py` | import / tool | Download JIT com contingência |

### Bootstrap recomendado

```bash
python database.py
python cvm_scraper.py          # opcional
python finance_loader.py       # opcional
python pdf_parser.py           # opcional — requer PDF em data/pdfs/
```

---

## 10. Interface Streamlit

**Arquivo:** `app.py`

| Área | Funcionalidade |
|------|----------------|
| **Sidebar** | Lista de ofertas com ticker, volume, rating, alavancagem |
| **Chat principal** | Conversa com o agente; histórico em `st.session_state.messages` |
| **Memória** | Cada turno envia `historico=messages[:-1]` para o agente |

```bash
streamlit run app.py
```

Acesse: `http://localhost:8501`

---

## 11. Regras de negócio financeiro

O `system_prompt` impõe regras mandatórias ao LLM:

### Títulos CDI+ (ex.: Debênture RDOR11 — CDI + 1,35%)

```
Taxa Nominal = Selic + Spread
Retorno Real ≈ Taxa Nominal − IPCA
```

**Exemplo:** 14,50% + 1,35% = **15,85%** → 15,85% − 4,39% = **11,46%** real.

### Títulos IPCA+ (ex.: CRA Aegea — IPCA + 6,80%)

```
Taxa Nominal = IPCA + Spread
Retorno Real ≈ Spread (prêmio acima da inflação)
```

**Exemplo:** IPCA + 6,80% → Retorno Real ≈ **6,80%** (não subtrair IPCA novamente).

### Regra do spread

O spread é **sempre somado** ao indexador. **Nunca subtrair** o spread da Selic.

### Relative Value

Se não houver pares do mesmo setor, usar benchmark de risco similar ou outros AAA do banco — **proibido** responder "não há informações suficientes" após executar a tool.

---

## 12. Resiliência e fallbacks

| Componente | Falha | Comportamento |
|------------|-------|---------------|
| **Groq API** | RateLimit / Quota | Fallback automático → OpenRouter |
| **BCB SGS** | Timeout / erro | Selic 10,50% / IPCA 4,50% (mensagem `[AVISO]`) |
| **RSS** | Feed vazio / erro | `DETECTOR DE RADAR` (string fixa) |
| **Download PDF** | Link quebrado | Copia PDF de contingência local |
| **Benchmark setor** | Poucos dados | Fallback alavancagem 2,0x–3,5x |

---

## 13. Instalação

### Pré-requisitos

- Python 3.12+
- Conta [Groq](https://console.groq.com/) com API key
- Conta [OpenRouter](https://openrouter.ai/) com API key (fallback)

### Passos

```bash
cd "Inteli Academy - Case do BTG"

python -m venv .venv
source .venv/bin/activate   # Linux/macOS
# .venv\Scripts\activate    # Windows

pip install -r requirements.txt

cp .env.example .env
# Edite .env com suas chaves
```

---

## 14. Configuração

Arquivo **`.env`** (nunca commitar):

```env
GROQ_API_KEY=sua_chave_groq
OPENROUTER_API_KEY=sua_chave_openrouter
OPENROUTER_MODEL=meta-llama/llama-3.3-70b-instruct   # opcional
```

---

## 15. Como executar

### 1. Inicializar banco de dados

```bash
python database.py
```

### 2. (Opcional) Enriquecer dados

```bash
python cvm_scraper.py
python finance_loader.py
python pdf_parser.py
```

### 3. Subir interface web

```bash
streamlit run app.py
```

### 4. Testar agente via terminal

```bash
python agent.py
```

---

## 16. Fluxo de uma análise completa

```mermaid
sequenceDiagram
    participant U as Usuário
    participant S as Streamlit
    participant A as Agente ReAct
    participant T as Tools
    participant DB as SQLite
    participant API as BCB / RSS

    U->>S: "A debênture RDOR11 está atrativa?"
    S->>A: pergunta + chat_history
    A->>T: buscar_ofertas_recentes("Rede D'Or")
    T->>DB: SELECT ofertas
    DB-->>T: ID=1, CNPJ, taxas CDI+1.35%
    T-->>A: Observation
    A->>T: analisar_emissor_e_risco(CNPJ)
    A->>T: consultar_clausulas_prospecto("1")
    A->>T: consultar_taxa_selic_atual()
    A->>T: consultar_inflacao_ipca_acumulado()
    A->>T: buscar_noticias_mercado("Rede D'Or")
    T->>API: HTTP
    API-->>T: Selic, IPCA, notícias
    A->>A: Calcula retorno real (Selic+spread−IPCA)
    A-->>S: Relatório 📊📜🌐📰⚖️
    S-->>U: Resposta formatada
```

---

## 17. Exemplos de perguntas

| Pergunta | Tools esperadas |
|----------|-----------------|
| *Quais ofertas primárias estão disponíveis?* | `buscar_ofertas_recentes` |
| *Qual o risco de crédito da Rede D'Or?* | Passos 1–5 do protocolo |
| *E quais as cláusulas dela?* | Memória + `consultar_clausulas_prospecto` |
| *A RDOR11 está atrativa no cenário macro?* | Macro tools + cálculo CDI+ |
| *Compare com a concorrência no setor de saúde* | `comparar_com_concorrencia("Saúde")` |
| *Qual o retorno real do CRA da Aegea?* | IPCA+ (spread ≈ retorno real) |

---

## 18. Limitações conhecidas

| Limitação | Impacto |
|-----------|---------|
| SQLite local | Sem concorrência multi-usuário em produção |
| Dados mock + amostra CVM | Cobertura limitada de emissores |
| Prospectos | Texto pré-extraído no banco; parser regex é ruidoso |
| RSS | Últimos 10 títulos; feeds podem mudar URL |
| LLM | Pode errar aritmética sem tools; mitigado por regras no prompt |
| Sem autenticação | MVP acadêmico — qualquer um com URL acessa |
| `requirements.txt` | Versões fixas; atualizar com cautela |

---

## 19. Roadmap sugerido

- [ ] `README` + CI com testes unitários das tools
- [ ] Migrar SQLite → PostgreSQL
- [ ] RAG com embeddings nos prospectos (substituir regex)
- [ ] API FastAPI entre UI e agente
- [ ] Autenticação e auditoria de perguntas/respostas
- [ ] Docker Compose para deploy
- [ ] Expandir `.gitignore` (`.venv/`, `*.db`, `__pycache__/`)

---

## 20. Segurança

- **Nunca** commitar o arquivo `.env` com chaves reais
- Rotacionar `GROQ_API_KEY` e `OPENROUTER_API_KEY` se expostas
- API CVM é não documentada — verificar termos de uso antes de produção
- Dados são corporativos agregados; não há PII no escopo atual

---

## Licença e contexto acadêmico

Projeto desenvolvido no contexto do **Case BTG Pactual — Inteli Academy**. Uso destinado a fins educacionais e demonstração de MVP; não constitui recomendação de investimento.

---

**Inteli Academy · Case BTG Pactual · MVP Inteligência em Ofertas Primárias**
