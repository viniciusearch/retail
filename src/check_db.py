#!/usr/bin/env python3
"""
Script de diagnóstico do banco de dados.
Uso: python src/check_db.py
"""

import sqlite3
import os
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "equipamentos_v3.db"

def conectar():
    if not DB_PATH.exists():
        print(f"❌ Banco não encontrado em: {DB_PATH}")
        return None
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def listar_tabelas(cursor):
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    return [r['name'] for r in cursor.fetchall()]

def contar_registros(cursor, tabela):
    try:
        cursor.execute(f"SELECT COUNT(*) as total FROM {tabela}")
        return cursor.fetchone()['total']
    except Exception as e:
        return f"Erro: {e}"

def ver_schema(cursor, tabela):
    cursor.execute(f"SELECT sql FROM sqlite_master WHERE type='table' AND name='{tabela}'")
    row = cursor.fetchone()
    return row['sql'] if row else "Tabela não encontrada"

def verificar_indices(cursor):
    cursor.execute("SELECT name, tbl_name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%' ORDER BY tbl_name")
    return cursor.fetchall()

def verificar_fks(cursor, tabela):
    cursor.execute(f"PRAGMA foreign_key_list({tabela})")
    return cursor.fetchall()

def main():
    print("=" * 70)
    print("  DIAGNÓSTICO DO BANCO DE DADOS - CTC INFRA")
    print("=" * 70)
    
    conn = conectar()
    if not conn:
        return
    
    cursor = conn.cursor()
    
    # 1. Tabelas existentes
    tabelas = listar_tabelas(cursor)
    print(f"\n📋 TABELAS EXISTENTES ({len(tabelas)}):")
    for t in tabelas:
        print(f"   • {t}")
    
    # 2. Contagem de registros
    print(f"\n📊 CONTAGEM DE REGISTROS:")
    for t in tabelas:
        total = contar_registros(cursor, t)
        print(f"   • {t:30s} → {total} registros")
    
    # 3. Schema das tabelas principais
    tabelas_principais = ['ativos', 'usuarios', 'empresas', 'locais', 'cargos', 
                          'setores', 'programas', 'cargo_programas', 'perfis_usuario']
    print(f"\n🏗️  SCHEMA DAS TABELAS PRINCIPAIS:")
    for t in tabelas_principais:
        if t in tabelas:
            schema = ver_schema(cursor, t)
            print(f"\n   ── {t} ──")
            print(f"   {schema}")
    
    # 4. Índices
    indices = verificar_indices(cursor)
    print(f"\n🔍 ÍNDICES ({len(indices)}):")
    for idx in indices:
        print(f"   • {idx['name']} → tabela {idx['tbl_name']}")
    
    # 5. Integridade
    cursor.execute("PRAGMA integrity_check")
    integridade = cursor.fetchone()[0]
    print(f"\n✅ INTEGRIDADE: {integridade}")
    
    # 6. Foreign Keys habilitadas?
    cursor.execute("PRAGMA foreign_keys")
    fk_status = cursor.fetchone()[0]
    print(f"🔗 FOREIGN KEYS ATIVAS: {'Sim' if fk_status else 'Não'}")
    
    # 7. Verificar se migrações foram aplicadas
    print(f"\n🔄 VERIFICAÇÃO DE MIGRAÇÕES:")
    migrações_esperadas = {
        'programas': 'Migração de programas',
        'cargo_programas': 'Migração de cargo_programas',
        'ativo_programas': 'Migração de ativo_programas',
    }
    for tabela, descricao in migrações_esperadas.items():
        status = "✅ Aplicada" if tabela in tabelas else "❌ Pendente"
        print(f"   {status} → {descricao} (tabela: {tabela})")
    
    # 8. Tabelas que FALTAM (para novas features)
    print(f"\n🆕 TABELAS PARA NOVAS FEATURES (ainda não criadas):")
    tabelas_futuras = [
        'sharepoint_sites', 'sharepoint_pastas', 'cargo_sharepoint_pastas',
        'usuario_sharepoint_pastas', 'chamados', 'chamado_tratativas',
        'chamado_logs', 'termos_responsabilidade', 'posse_ativos'
    ]
    for t in tabelas_futuras:
        status = "⚠️  Já existe" if t in tabelas else "⏳ Pendente"
        print(f"   {status} → {t}")
    
    conn.close()
    print("\n" + "=" * 70)
    print("  ✅ Diagnóstico concluído!")
    print("=" * 70)

if __name__ == "__main__":
    main()