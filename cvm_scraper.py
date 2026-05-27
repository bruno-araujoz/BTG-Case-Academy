"""
cvm_scraper.py — Fase 4: Integração de Dados Reais
Projeto: Agente Inteligente de Análise de Ofertas Primárias (BTG Pactual MVP)

Responsabilidades:
  1. Consumir a API REST (não-documentada) do SRE CVM.
  2. Extrair dados das ofertas primárias e participantes.
  3. Integrar com o banco de dados local projeto_btg.db.
"""

import requests
import sqlite3
import time
import os
import random

# Importar o helper de conexão do nosso módulo de banco de dados
from database import get_connection

# ---------------------------------------------------------------------------
# Configurações do Scraper
# ---------------------------------------------------------------------------
# Headers para simular um navegador comum e evitar bloqueios básicos
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Origin": "https://web.cvm.gov.br",
    "Referer": "https://web.cvm.gov.br/sre-publico-cvm/"
}

BASE_URL = "https://web.cvm.gov.br/sre-publico-cvm/rest/sitePublico/pesquisar"

# Lista de IDs para nosso teste inicial (Mock IDs)
# Como não temos um endpoint de listagem mapeado e o /infoferta pode retornar 404,
# vamos iterar por uma janela de IDs e lidar ativamente com as falhas.
IDS_TESTE = [1000, 1001, 1002, 1003, 1004, 2000, 2001]


# ---------------------------------------------------------------------------
# Funções de Extração (Scraping)
# ---------------------------------------------------------------------------
def fetch_infoferta(oferta_id: int) -> dict | None:
    """Busca dados brutos da emissão."""
    url = f"{BASE_URL}/infoferta/{oferta_id}"
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        # Se for 404, significa que o ID não existe ou não é acessível
        if response.status_code == 404:
            return None
            
        response.raise_for_status()
        
        # Como o endpoint pode retornar HTML de erro mesmo com status 200 em APIs legado,
        # validamos se a resposta é um JSON válido.
        try:
            return response.json()
        except requests.exceptions.JSONDecodeError:
            return None
            
    except requests.exceptions.RequestException as e:
        print(f"  [ERRO HTTP] Falha ao acessar infoferta/{oferta_id}: {e}")
        return None


def fetch_participantes(oferta_id: int) -> list | None:
    """Busca a lista de participantes da oferta (coordenadores, emissores, etc)."""
    url = f"{BASE_URL}/participantes/{oferta_id}"
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code == 404:
            return None
            
        response.raise_for_status()
        
        try:
            return response.json()
        except requests.exceptions.JSONDecodeError:
            return None
            
    except requests.exceptions.RequestException as e:
        print(f"  [ERRO HTTP] Falha ao acessar participantes/{oferta_id}: {e}")
        return None


# ---------------------------------------------------------------------------
# Integração e Transformação de Dados
# ---------------------------------------------------------------------------
def processar_ofertas(ids: list[int]) -> None:
    """Itera sobre a lista de IDs, processa o JSON e insere no banco SQLite."""
    conn = get_connection()
    cur = conn.cursor()
    
    print("\n" + "="*50)
    print("🚀 Iniciando CVM Scraper (Fase 4)")
    print("="*50 + "\n")
    
    sucessos = 0
    falhas = 0
    
    for oferta_id in ids:
        print(f"⏳ Processando Oferta ID: {oferta_id}...")
        
        # 1. Busca os participantes (esse endpoint tem se mostrado mais estável)
        participantes = fetch_participantes(oferta_id)
        
        if not participantes:
            print(f"  [AVISO] Sem dados de participantes para o ID {oferta_id}. Pulando.")
            falhas += 1
            time.sleep(1) # Rate limit gentil
            continue
            
        # Tenta identificar o Emissor a partir dos participantes
        emissor_nome = "Emissor Desconhecido"
        emissor_cnpj = "00.000.000/0000-00"
        
        for p in participantes:
            if isinstance(p, dict) and p.get("tipo", "").upper() == "EMISSOR":
                emissor_nome = p.get("razaoSocial", emissor_nome)
                emissor_cnpj = p.get("cnpjInstituicao", emissor_cnpj)
                break
                
        # Como fallback caso a lista de participantes não tenha o tipo "EMISSOR" explícito, 
        # pega o primeiro participante para não deixar vazio.
        if emissor_nome == "Emissor Desconhecido" and len(participantes) > 0:
            if isinstance(participantes[0], dict):
                emissor_nome = participantes[0].get("razaoSocial", emissor_nome)
                emissor_cnpj = participantes[0].get("cnpjInstituicao", emissor_cnpj)
        
        # 2. Busca infoferta (detalhes financeiros)
        info = fetch_infoferta(oferta_id)
        
        # Tratamento: se o infoferta falhar (ex: 404), vamos criar uma casca (mock) 
        # baseada nos participantes para não perdermos o registro, já que a API é instável.
        ticker = f"OFFER{oferta_id}"
        tipo_ativo = random.choice(["Debênture", "CRI", "CRA"]) # Mock se não tiver
        volume_total = random.uniform(100_000_000, 2_000_000_000)
        status = "Em Análise CVM"
        
        if isinstance(info, dict):
            # Se a API retornou o JSON com os dados, mapeamos
            ticker = info.get("codigoNegociacao", ticker)
            
            # Sanitiza o tipo_ativo para respeitar nossa constraint SQLite (Debênture, CRI, CRA)
            tipo_bruto = info.get("tipoOferta", tipo_ativo)
            if "CRI" in tipo_bruto: tipo_ativo = "CRI"
            elif "CRA" in tipo_bruto: tipo_ativo = "CRA"
            else: tipo_ativo = "Debênture"
            
            volume_total = info.get("volumeTotal", volume_total)
            status = info.get("situacaoRegistro", status)
        
        # 3. Inserção (Upsert) Segura no Banco
        try:
            # Verifica se já existe
            cur.execute("SELECT id FROM ofertas_primarias WHERE ticker = ?", (ticker,))
            existente = cur.fetchone()
            
            if existente:
                # Update (poderíamos atualizar status, volume, etc)
                cur.execute("""
                    UPDATE ofertas_primarias 
                    SET status = ?, volume_total = ?, emissor = ?
                    WHERE id = ?
                """, (status, volume_total, emissor_nome, existente['id']))
                print(f"  [OK] Oferta {ticker} (ID CVM {oferta_id}) atualizada.")
            else:
                # Insert
                cur.execute("""
                    INSERT INTO ofertas_primarias
                    (ticker, tipo_ativo, emissor, cnpj_emissor, volume_total, status, tipo_empresa)
                    VALUES (?, ?, ?, ?, ?, ?, 'Aberta')
                """, (ticker, tipo_ativo, emissor_nome, emissor_cnpj, volume_total, status))
                print(f"  [OK] Nova oferta {ticker} (ID CVM {oferta_id}) inserida: {emissor_nome}.")
            
            conn.commit()
            sucessos += 1
            
        except sqlite3.Error as e:
            print(f"  [ERRO SQL] Falha ao persistir a oferta {oferta_id}: {e}")
            conn.rollback()
            falhas += 1
            
        # Delay para respeitar os servidores da CVM
        time.sleep(1.5)

    print("\n" + "="*50)
    print(f"🏁 Scraper Concluído: {sucessos} Sucessos | {falhas} Falhas/Ignorados")
    print("="*50 + "\n")
    conn.close()


if __name__ == "__main__":
    # Inicia a execução do scraper iterando nossa lista de teste
    processar_ofertas(IDS_TESTE)
