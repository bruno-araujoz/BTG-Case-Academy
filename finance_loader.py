"""
finance_loader.py — Fase 5: Integração de Dados Contábeis (DFP CVM)
Projeto: Agente Inteligente de Análise de Ofertas Primárias (BTG Pactual MVP)

Responsabilidades:
  1. Ler um CSV local com demonstrativos financeiros (ex: dados da CVM).
  2. Processar e calcular métricas de crédito (Dívida Líquida, Alavancagem).
  3. Atualizar a tabela emissor_financeiro no banco de dados SQLite.
"""

import pandas as pd
import sqlite3
import os

# Importar o helper de conexão do nosso módulo de banco de dados
from database import get_connection

def carregar_dados_financeiros(caminho_csv: str):
    """
    Lê o CSV de dados financeiros, calcula alavancagem e insere/atualiza o banco.
    """
    print(f"\n[Finance Loader] Iniciando a carga de dados financeiros de {caminho_csv}...")
    
    if not os.path.exists(caminho_csv):
        print(f"  [ERRO] O arquivo {caminho_csv} não foi encontrado.")
        return

    try:
        df = pd.read_csv(caminho_csv)
    except Exception as e:
        print(f"  [ERRO] Falha ao ler o arquivo CSV: {e}")
        return

    colunas_necessarias = ['cnpj_emissor', 'ano', 'receita_liquida', 'ebitda', 'divida_bruta', 'caixa', 'lucro_liquido']
    for col in colunas_necessarias:
        if col not in df.columns:
            print(f"  [ERRO] Coluna obrigatória '{col}' ausente no CSV.")
            return

    # Processamento dos dados
    # Calcular Dívida Líquida e Alavancagem com segurança
    df['divida_liquida'] = df['divida_bruta'] - df['caixa']
    
    def calc_alavancagem(row):
        try:
            if pd.isna(row['ebitda']) or row['ebitda'] <= 0:
                return None # Evita divisão por zero ou negativa absurda
            return round(row['divida_liquida'] / row['ebitda'], 2)
        except Exception:
            return None

    df['alavancagem'] = df.apply(calc_alavancagem, axis=1)
    
    def definir_tag(alav):
        if pd.isna(alav): return "Sem Diagnóstico"
        if alav <= 2.0: return "Saudável (Baixo Risco)"
        if alav <= 3.5: return "Atenção (Médio Risco)"
        return "Alavancada (Alto Risco)"
        
    df['tag_credito'] = df['alavancagem'].apply(definir_tag)

    conn = get_connection()
    cur = conn.cursor()
    sucessos = 0
    falhas = 0

    print(f"  [INFO] Iniciando inserção/atualização de {len(df)} registros no banco de dados...")
    
    for _, row in df.iterrows():
        cnpj = row['cnpj_emissor']
        
        try:
            # Tenta encontrar o emissor no banco
            cur.execute("SELECT id FROM emissor_financeiro WHERE cnpj = ?", (cnpj,))
            existente = cur.fetchone()
            
            if existente:
                # Update
                cur.execute("""
                    UPDATE emissor_financeiro
                    SET receita_liquida = ?, ebitda = ?, divida_bruta = ?, caixa_equivalentes = ?,
                        divida_liquida = ?, alavancagem = ?, tag_credito = ?, data_referencia = ?, fonte_dados = 'DFP CVM'
                    WHERE id = ?
                """, (
                    row['receita_liquida'], row['ebitda'], row['divida_bruta'], row['caixa'],
                    row['divida_liquida'], row['alavancagem'], row['tag_credito'], str(row['ano']),
                    existente['id']
                ))
            else:
                # Insert (vamos assumir um nome genérico se for novo, o ideal é vir no CSV, mas como não veio, deixamos vazio)
                nome_emissor = f"Emissor ({cnpj})"
                cur.execute("""
                    INSERT INTO emissor_financeiro 
                    (cnpj, nome_emissor, tipo_empresa, receita_liquida, ebitda, divida_bruta, caixa_equivalentes,
                     divida_liquida, alavancagem, tag_credito, data_referencia, fonte_dados)
                    VALUES (?, ?, 'Aberta', ?, ?, ?, ?, ?, ?, ?, ?, 'DFP CVM')
                """, (
                    cnpj, nome_emissor, row['receita_liquida'], row['ebitda'], row['divida_bruta'], row['caixa'],
                    row['divida_liquida'], row['alavancagem'], row['tag_credito'], str(row['ano'])
                ))
            
            sucessos += 1
        except sqlite3.Error as e:
            print(f"  [ERRO SQL] Falha ao processar CNPJ {cnpj}: {e}")
            falhas += 1

    conn.commit()
    conn.close()
    print(f"  [SUCESSO] Processamento concluído. {sucessos} registros atualizados/inseridos. {falhas} falhas.")


if __name__ == '__main__':
    # Criação do DataFrame mock para teste prático
    print("=" * 50)
    print("Teste Isolado: Finance Loader (DFP)")
    print("=" * 50)
    
    dados_mock = [
        {
            # Rede D'Or (Já existe no banco pelo database.py)
            'cnpj_emissor': '06.047.087/0001-39',
            'ano': 2023,
            'receita_liquida': 46000000000.0,
            'ebitda': 7200000000.0,
            'divida_bruta': 30000000000.0,
            'caixa': 11000000000.0,
            'lucro_liquido': 3100000000.0
        },
        {
            # Emissor fictício novo para testar o INSERT
            'cnpj_emissor': '12.345.678/0001-99',
            'ano': 2023,
            'receita_liquida': 1500000000.0,
            'ebitda': 300000000.0, # Alavancagem esperada: (1000 - 100) / 300 = 3.0x
            'divida_bruta': 1000000000.0,
            'caixa': 100000000.0,
            'lucro_liquido': 50000000.0
        }
    ]
    
    df_teste = pd.DataFrame(dados_mock)
    
    # Criar diretório se não existir
    os.makedirs('data', exist_ok=True)
    caminho_teste = 'data/dfp_cvm_mock.csv'
    
    # Salvar CSV
    df_teste.to_csv(caminho_teste, index=False)
    print(f"[INFO] CSV de teste gerado dinamicamente em: {caminho_teste}")
    
    # Executar a função principal
    carregar_dados_financeiros(caminho_teste)
