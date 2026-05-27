"""
database.py — Camada de Armazenamento (SQLite)
Projeto: Agente Inteligente de Análise de Ofertas Primárias (BTG Pactual MVP)

Responsabilidades:
  1. Criar/conectar ao banco 'projeto_btg.db'
  2. Definir as 4 tabelas relacionais (ofertas_primarias, ofertas_condicoes,
     emissor_financeiro, prospectos_arquivos)
  3. Popular com dados fictícios (mock) para dois cenários:
     - Cenário A: Empresa Aberta (ex.: Rede D'Or)
     - Cenário B: Empresa Fechada (ex.: Aegea Saneamento)
"""

import sqlite3
import os
from datetime import date

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
DB_NAME = "projeto_btg.db"
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_NAME)


# ---------------------------------------------------------------------------
# Conexão
# ---------------------------------------------------------------------------
def get_connection() -> sqlite3.Connection:
    """Retorna uma conexão com o banco SQLite com suporte a FK ativado."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    # Permite acessar colunas por nome (row["coluna"])
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# Criação das tabelas
# ---------------------------------------------------------------------------
def criar_tabelas(conn: sqlite3.Connection) -> None:
    """Cria as 4 tabelas do schema caso ainda não existam."""

    cur = conn.cursor()

    # 1. OFERTAS_PRIMARIAS — dados mestres da emissão
    cur.execute("""
    CREATE TABLE IF NOT EXISTS ofertas_primarias (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        ticker          TEXT    NOT NULL,
        tipo_ativo      TEXT    NOT NULL CHECK(tipo_ativo IN ('Debênture','CRI','CRA')),
        emissor         TEXT    NOT NULL,
        cnpj_emissor    TEXT    NOT NULL,
        serie           TEXT,
        emissao_numero  INTEGER,
        volume_total    REAL,
        data_emissao    TEXT,
        data_vencimento TEXT,
        status          TEXT    DEFAULT 'Em Análise',
        rating          TEXT,
        tipo_empresa    TEXT    CHECK(tipo_empresa IN ('Aberta','Fechada')),
        created_at      TEXT    DEFAULT (datetime('now','localtime'))
    );
    """)

    # 2. OFERTAS_CONDICOES — taxas / spreads / indexadores por fonte
    cur.execute("""
    CREATE TABLE IF NOT EXISTS ofertas_condicoes (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        oferta_id       INTEGER NOT NULL,
        fonte           TEXT    NOT NULL,
        indexador       TEXT,
        spread_percent  REAL,
        taxa_indicativa REAL,
        duration_anos   REAL,
        observacoes     TEXT,
        FOREIGN KEY (oferta_id) REFERENCES ofertas_primarias(id)
    );
    """)

    # 3. EMISSOR_FINANCEIRO — múltiplos de crédito unificados
    cur.execute("""
    CREATE TABLE IF NOT EXISTS emissor_financeiro (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        cnpj                TEXT    NOT NULL,
        nome_emissor        TEXT    NOT NULL,
        tipo_empresa        TEXT    CHECK(tipo_empresa IN ('Aberta','Fechada')),
        receita_liquida     REAL,
        ebitda              REAL,
        divida_bruta        REAL,
        caixa_equivalentes  REAL,
        divida_liquida      REAL,
        alavancagem         REAL,
        tag_credito         TEXT,
        fonte_dados         TEXT,
        data_referencia     TEXT,
        created_at          TEXT    DEFAULT (datetime('now','localtime'))
    );
    """)

    # 4. PROSPECTOS_ARQUIVOS — referência do PDF + blocos de texto extraídos
    cur.execute("""
    CREATE TABLE IF NOT EXISTS prospectos_arquivos (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        oferta_id       INTEGER NOT NULL,
        nome_arquivo    TEXT,
        caminho_pdf     TEXT,
        bloco_tipo      TEXT    CHECK(bloco_tipo IN ('covenant','garantia','resumo','outro')),
        texto_extraido  TEXT,
        pagina_inicio   INTEGER,
        pagina_fim      INTEGER,
        created_at      TEXT    DEFAULT (datetime('now','localtime')),
        FOREIGN KEY (oferta_id) REFERENCES ofertas_primarias(id)
    );
    """)

    conn.commit()
    print("[OK] Tabelas criadas com sucesso.")


# ---------------------------------------------------------------------------
# Popular dados de teste (mock)
# ---------------------------------------------------------------------------
def popular_dados_teste(conn: sqlite3.Connection) -> None:
    """
    Insere dados fictícios cobrindo dois cenários:
      Cenário A — Empresa Aberta  (Rede D'Or São Luiz S.A.)
      Cenário B — Empresa Fechada (Aegea Saneamento e Participações S.A.)
    """
    cur = conn.cursor()

    # Verificação: evita duplicação se rodar mais de uma vez
    cur.execute("SELECT COUNT(*) FROM ofertas_primarias;")
    if cur.fetchone()[0] > 0:
        print("[INFO] Dados de teste já existem. Pulando inserção.")
        return

    # -----------------------------------------------------------------------
    # CENÁRIO A — Rede D'Or (Empresa Aberta, Debênture)
    # -----------------------------------------------------------------------
    cur.execute("""
    INSERT INTO ofertas_primarias
        (ticker, tipo_ativo, emissor, cnpj_emissor, serie, emissao_numero,
         volume_total, data_emissao, data_vencimento, status, rating, tipo_empresa)
    VALUES
        ('RDOR11', 'Debênture', 'Rede D''Or São Luiz S.A.', '06.047.087/0001-39',
         '1ª Série', 5, 1500000000.00, '2025-06-15', '2030-06-15',
         'Bookbuilding', 'AAA (Fitch)', 'Aberta');
    """)
    oferta_a_id = cur.lastrowid

    # Condições da oferta A — duas fontes
    cur.executemany("""
    INSERT INTO ofertas_condicoes
        (oferta_id, fonte, indexador, spread_percent, taxa_indicativa, duration_anos, observacoes)
    VALUES (?, ?, ?, ?, ?, ?, ?);
    """, [
        (oferta_a_id, 'ANBIMA',  'CDI+', 1.35, None, 5.0,
         'Spread indicativo da curva ANBIMA para rating AAA'),
        (oferta_a_id, 'XP Investimentos', 'CDI+', 1.40, 12.15, 5.0,
         'Taxa indicativa XP desk de renda fixa'),
    ])

    # Dados financeiros Rede D'Or (Empresa Aberta — dados CVM/ITR)
    receita_a      = 28_000_000_000.0   # R$ 28 bi
    ebitda_a       = 5_600_000_000.0    # R$ 5.6 bi
    divida_bruta_a = 18_000_000_000.0
    caixa_a        = 6_500_000_000.0
    divida_liq_a   = divida_bruta_a - caixa_a  # 11.5 bi
    alavancagem_a  = round(divida_liq_a / ebitda_a, 2)  # ~2.05x

    cur.execute("""
    INSERT INTO emissor_financeiro
        (cnpj, nome_emissor, tipo_empresa, receita_liquida, ebitda,
         divida_bruta, caixa_equivalentes, divida_liquida, alavancagem,
         tag_credito, fonte_dados, data_referencia)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, (
        '06.047.087/0001-39', 'Rede D\'Or São Luiz S.A.', 'Aberta',
        receita_a, ebitda_a, divida_bruta_a, caixa_a, divida_liq_a,
        alavancagem_a,
        _gerar_tag_credito(alavancagem_a),
        'CVM — ITR 1T2025',
        '2025-03-31',
    ))

    # Prospectos — Rede D'Or (covenant + garantia)
    cur.executemany("""
    INSERT INTO prospectos_arquivos
        (oferta_id, nome_arquivo, caminho_pdf, bloco_tipo,
         texto_extraido, pagina_inicio, pagina_fim)
    VALUES (?, ?, ?, ?, ?, ?, ?);
    """, [
        (oferta_a_id,
         'prospecto_RDOR11_5emissao.pdf',
         'prospectos/prospecto_RDOR11_5emissao.pdf',
         'covenant',
         'Cláusula 6.1 — Índice de Cobertura do Serviço da Dívida (ICSD): '
         'A Emissora se obriga a manter, ao final de cada trimestre, '
         'o ICSD igual ou superior a 1,2x, calculado conforme Anexo III. '
         'Em caso de descumprimento por 2 trimestres consecutivos, '
         'será declarado vencimento antecipado facultativo.',
         42, 44),
        (oferta_a_id,
         'prospecto_RDOR11_5emissao.pdf',
         'prospectos/prospecto_RDOR11_5emissao.pdf',
         'garantia',
         'Garantia: Fidejussória — Fiança prestada pela controladora '
         'Rede D\'Or São Luiz S.A. e suas subsidiárias integrais '
         'Hospital Copa D\'Or Ltda. e Hospital Quinta D\'Or Ltda. '
         'Sem garantia real.',
         45, 46),
    ])

    # -----------------------------------------------------------------------
    # CENÁRIO B — Aegea Saneamento (Empresa Fechada, CRA)
    # -----------------------------------------------------------------------
    cur.execute("""
    INSERT INTO ofertas_primarias
        (ticker, tipo_ativo, emissor, cnpj_emissor, serie, emissao_numero,
         volume_total, data_emissao, data_vencimento, status, rating, tipo_empresa)
    VALUES
        ('CRA-AEGEA-25', 'CRA', 'Aegea Saneamento e Participações S.A.',
         '22.288.026/0001-82', 'Série Única', 3, 800000000.00,
         '2025-07-01', '2032-07-01', 'Em Análise', 'AA+ (S&P)', 'Fechada');
    """)
    oferta_b_id = cur.lastrowid

    # Condições da oferta B
    cur.executemany("""
    INSERT INTO ofertas_condicoes
        (oferta_id, fonte, indexador, spread_percent, taxa_indicativa, duration_anos, observacoes)
    VALUES (?, ?, ?, ?, ?, ?, ?);
    """, [
        (oferta_b_id, 'ANBIMA', 'IPCA+', 6.80, None, 7.0,
         'Curva ANBIMA NTN-B + spread de crédito AA+'),
        (oferta_b_id, 'BTG Pactual', 'IPCA+', 6.95, 12.80, 7.0,
         'Precificação interna BTG desk crédito privado'),
    ])

    # Dados financeiros Aegea (Empresa Fechada — dados do Prospecto/PDF)
    receita_b      = 8_500_000_000.0
    ebitda_b       = 3_200_000_000.0
    divida_bruta_b = 14_000_000_000.0
    caixa_b        = 2_800_000_000.0
    divida_liq_b   = divida_bruta_b - caixa_b  # 11.2 bi
    alavancagem_b  = round(divida_liq_b / ebitda_b, 2)  # ~3.5x

    cur.execute("""
    INSERT INTO emissor_financeiro
        (cnpj, nome_emissor, tipo_empresa, receita_liquida, ebitda,
         divida_bruta, caixa_equivalentes, divida_liquida, alavancagem,
         tag_credito, fonte_dados, data_referencia)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, (
        '22.288.026/0001-82', 'Aegea Saneamento e Participações S.A.', 'Fechada',
        receita_b, ebitda_b, divida_bruta_b, caixa_b, divida_liq_b,
        alavancagem_b,
        _gerar_tag_credito(alavancagem_b),
        'Prospecto Definitivo CRA Aegea — Seção 5.3',
        '2024-12-31',
    ))

    # Prospectos — Aegea (covenant + garantia)
    cur.executemany("""
    INSERT INTO prospectos_arquivos
        (oferta_id, nome_arquivo, caminho_pdf, bloco_tipo,
         texto_extraido, pagina_inicio, pagina_fim)
    VALUES (?, ?, ?, ?, ?, ?, ?);
    """, [
        (oferta_b_id,
         'prospecto_CRA_AEGEA_3emissao.pdf',
         'prospectos/prospecto_CRA_AEGEA_3emissao.pdf',
         'covenant',
         'Cláusula 8.2 — Alavancagem Máxima: A Devedora compromete-se '
         'a manter a relação Dívida Líquida / EBITDA igual ou inferior a 4,0x '
         'ao final de cada exercício social. O descumprimento por período '
         'superior a 90 dias configura evento de inadimplemento, '
         'podendo o Agente Fiduciário declarar o vencimento antecipado '
         'das obrigações.',
         78, 80),
        (oferta_b_id,
         'prospecto_CRA_AEGEA_3emissao.pdf',
         'prospectos/prospecto_CRA_AEGEA_3emissao.pdf',
         'garantia',
         'Garantia: Cessão fiduciária de recebíveis oriundos dos contratos '
         'de concessão de saneamento dos municípios de Campo Grande/MS e '
         'Teresina/PI, no montante mínimo de 120% do saldo devedor. '
         'Adicionalmente, fiança da holding Aegea Saneamento.',
         81, 83),
    ])

    conn.commit()
    print("[OK] Dados de teste inseridos com sucesso (2 ofertas, 2 emissores).")


# ---------------------------------------------------------------------------
# Funções auxiliares
# ---------------------------------------------------------------------------
def _gerar_tag_credito(alavancagem: float) -> str:
    """Retorna uma tag de diagnóstico de crédito baseada na alavancagem."""
    if alavancagem < 2.0:
        return "[CRÉDITO ROBUSTO]"
    elif alavancagem < 3.0:
        return "[CRÉDITO SAUDÁVEL]"
    elif alavancagem < 4.0:
        return "[ATENÇÃO — ALAVANCAGEM MODERADA]"
    else:
        return "[ALTO RISCO DE CRÉDITO]"


def listar_ofertas(conn: sqlite3.Connection) -> list[dict]:
    """Retorna todas as ofertas com dados básicos (útil para debug)."""
    cur = conn.execute("""
        SELECT op.id, op.ticker, op.tipo_ativo, op.emissor, op.tipo_empresa,
               op.volume_total, op.status, op.rating,
               ef.alavancagem, ef.tag_credito
        FROM ofertas_primarias op
        LEFT JOIN emissor_financeiro ef ON op.cnpj_emissor = ef.cnpj
        ORDER BY op.id;
    """)
    return [dict(row) for row in cur.fetchall()]


# ---------------------------------------------------------------------------
# Execução direta (para teste rápido no terminal)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print(f"[DB] Banco de dados: {DB_PATH}")
    conn = get_connection()
    criar_tabelas(conn)
    popular_dados_teste(conn)

    # Validação rápida
    print("\n--- Ofertas cadastradas ---")
    for oferta in listar_ofertas(conn):
        print(f"  [{oferta['ticker']}] {oferta['emissor']}")
        print(f"    Tipo: {oferta['tipo_ativo']} | Empresa: {oferta['tipo_empresa']}")
        print(f"    Volume: R$ {oferta['volume_total']:,.2f}")
        print(f"    Rating: {oferta['rating']} | Alavancagem: {oferta['alavancagem']}x")
        print(f"    Diagnóstico: {oferta['tag_credito']}")
        print()

    # Contagem de registros por tabela
    print("--- Contagem de registros ---")
    for tabela in ['ofertas_primarias', 'ofertas_condicoes',
                   'emissor_financeiro', 'prospectos_arquivos']:
        count = conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
        print(f"  {tabela}: {count} registros")

    conn.close()
    print("\n[OK] Banco de dados pronto para uso.")
