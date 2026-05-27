"""
pdf_parser.py — Fase 5: Extração de Dados de Prospectos (PDF)
Projeto: Agente Inteligente de Análise de Ofertas Primárias (BTG Pactual MVP)

Responsabilidades:
  1. Abrir e ler PDFs de prospectos de ofertas primárias.
  2. Procurar palavras-chave críticas (covenants, garantias, etc.).
  3. Extrair o contexto e gravar no banco de dados SQLite (tabela prospectos_arquivos).
"""

import pdfplumber
import sqlite3
import os
import re

# Importar o helper de conexão do nosso módulo de banco de dados
from database import get_connection

def processar_prospecto(caminho_pdf: str, ticker: str):
    """
    Lê o PDF de um prospecto, procura por cláusulas importantes e salva no banco de dados.
    """
    print(f"\n[PDF Parser] Iniciando processamento de {caminho_pdf} para o ticker {ticker}...")
    
    if not os.path.exists(caminho_pdf):
        print(f"  [ERRO] O arquivo {caminho_pdf} não foi encontrado.")
        return

    # 1. Recuperar o ID da oferta pelo ticker
    conn = get_connection()
    cur = conn.cursor()
    
    try:
        cur.execute("SELECT id FROM ofertas_primarias WHERE ticker = ?", (ticker,))
        resultado = cur.fetchone()
        
        if not resultado:
            print(f"  [ERRO] Ticker {ticker} não encontrado na tabela de ofertas_primarias.")
            return
            
        oferta_id = resultado['id']
    except sqlite3.Error as e:
        print(f"  [ERRO SQL] Falha ao consultar o ticker {ticker}: {e}")
        return
    finally:
        conn.close()

    # 2. Configurar os padrões de busca e extração
    palavras_chave = {
        'covenant': r'(?i)(covenants?|obrigações adicionais|vencimento antecipado|índice de cobertura)',
        'garantia': r'(?i)(garantia|fidejussória|fiança|penhor|alienação fiduciária)'
    }
    
    contextos_extraidos = {
        'covenant': [],
        'garantia': []
    }

    # 3. Ler o PDF e extrair os blocos de texto
    print(f"  [INFO] Lendo o arquivo PDF... Isso pode demorar alguns segundos.")
    try:
        with pdfplumber.open(caminho_pdf) as pdf:
            total_paginas = len(pdf.pages)
            print(f"  [INFO] PDF aberto com sucesso. Total de páginas: {total_paginas}")
            
            for num_pagina, pagina in enumerate(pdf.pages, start=1):
                texto = pagina.extract_text()
                
                if not texto:
                    continue
                
                # Quebrar por parágrafos (usando quebra de linha dupla como heurística)
                paragrafos = texto.split('\n\n')
                if len(paragrafos) == 1:
                    # Fallback: quebrar por ponto final se não houver quebra de linha dupla
                    paragrafos = texto.split('. ')
                
                for paragrafo in paragrafos:
                    paragrafo_limpo = paragrafo.replace('\n', ' ').strip()
                    
                    if len(paragrafo_limpo) < 20: # Ignorar linhas muito curtas (cabeçalhos, rodapés)
                        continue
                        
                    # Checar cada tipo de bloco (covenant, garantia)
                    for bloco_tipo, padrao in palavras_chave.items():
                        if re.search(padrao, paragrafo_limpo):
                            # Salvar o parágrafo encontrado junto com a página
                            contextos_extraidos[bloco_tipo].append({
                                'texto': paragrafo_limpo,
                                'pagina': num_pagina
                            })
                            
    except Exception as e:
        print(f"  [ERRO] Falha ao ler o PDF {caminho_pdf}: {e}")
        return

    # 4. Salvar os resultados no banco de dados
    print(f"  [INFO] Extração concluída. Covenants: {len(contextos_extraidos['covenant'])}, Garantias: {len(contextos_extraidos['garantia'])}")
    
    if sum(len(lista) for lista in contextos_extraidos.values()) == 0:
        print(f"  [AVISO] Nenhuma cláusula de covenant ou garantia foi encontrada no documento.")
        return
        
    conn = get_connection()
    cur = conn.cursor()
    
    try:
        nome_arquivo = os.path.basename(caminho_pdf)
        registros_inseridos = 0
        
        for bloco_tipo, extracoes in contextos_extraidos.items():
            if not extracoes:
                continue
                
            # Agrupar todo o texto encontrado para aquele tipo em uma única string resumida (para não poluir muito o banco)
            # ou salvar bloco por bloco. Vamos salvar tudo consolidado para facilitar pro LLM, limitando o tamanho.
            texto_consolidado = " | ".join([f"[Pág. {ex['pagina']}] {ex['texto']}" for ex in extracoes])
            
            # Limitar a 3000 caracteres para evitar estourar o limite de contexto do LLM
            if len(texto_consolidado) > 3000:
                texto_consolidado = texto_consolidado[:2997] + "..."
            
            # Opcional: deletar extrações anteriores da mesma oferta e tipo para evitar duplicidade
            cur.execute("DELETE FROM prospectos_arquivos WHERE oferta_id = ? AND bloco_tipo = ?", (oferta_id, bloco_tipo))
            
            cur.execute("""
                INSERT INTO prospectos_arquivos (oferta_id, nome_arquivo, caminho_pdf, bloco_tipo, texto_extraido, pagina_inicio, pagina_fim)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (oferta_id, nome_arquivo, caminho_pdf, bloco_tipo, texto_consolidado, extracoes[0]['pagina'], extracoes[-1]['pagina']))
            
            registros_inseridos += 1
            
        conn.commit()
        print(f"  [SUCESSO] {registros_inseridos} blocos de texto gravados na tabela prospectos_arquivos para o ticker {ticker}.")
        
    except sqlite3.Error as e:
        print(f"  [ERRO SQL] Falha ao salvar dados extraídos: {e}")
        conn.rollback()
    finally:
        conn.close()


if __name__ == '__main__':
    # Bloco de testes
    print("=" * 50)
    print("Teste Isolado: PDF Parser")
    print("=" * 50)
    
    # Vamos criar um arquivo PDF de texto puro para garantir que a lógica do teste funcione
    # sem precisar de um PDF real gigantesco, caso não exista um na pasta.
    diretorio_teste = "data/pdfs"
    os.makedirs(diretorio_teste, exist_ok=True)
    pdf_teste = os.path.join(diretorio_teste, "CRI-Rede-Dor-Prospecto-Preliminar.pdf")
    
    if not os.path.exists(pdf_teste):
        print(f"  [AVISO] O PDF de teste não existe. Por favor, crie uma pasta 'data/pdfs' e coloque um PDF real lá,")
        print(f"          ou altere o caminho na chamada da função abaixo para um PDF válido.")
    else:
        # Ticker de teste (assumindo que rodou o cvm_scraper ou o mock inicial do banco)
        # Vamos usar um dos tickers que sabemos existir (ex: RDOR11 ou OFFER1000)
        processar_prospecto(pdf_teste, "RDOR11")
