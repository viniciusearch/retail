#!/usr/bin/env python3
"""
Migração: Adiciona tabelas do módulo de Chamados (Helpdesk),
Termos de Responsabilidade e Log de Posse de Ativos.

Uso: python src/migrate_add_chamados.py
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'data', 'equipamentos_v3.db')


def executar_migracao():
    """Executa a migração completa do módulo de chamados."""
    
    # Verifica se o banco existe
    if not os.path.exists(DB_PATH):
        print(f"❌ Banco não encontrado em: {DB_PATH}")
        print("   Execute 'python src/init_db.py' primeiro para criar o banco.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")

    print("=" * 70)
    print("  MIGRAÇÃO: Módulo de Chamados + Termos + Posse de Ativos")
    print("=" * 70)
    print(f"  Banco: {DB_PATH}\n")

    # =========================================================================
    # 1. Tabela de Chamados (núcleo do módulo)
    # =========================================================================
    print("📋 Criando tabela 'chamados'...")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chamados (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            -- Identificação
            numero TEXT UNIQUE NOT NULL,
            
            -- Conteúdo
            titulo TEXT NOT NULL,
            descricao TEXT,
            categoria TEXT NOT NULL,
            prioridade TEXT DEFAULT 'Média',
            status TEXT DEFAULT 'Aberto',
            
            -- Vínculos
            usuario_id INTEGER NOT NULL,
            tecnico_id INTEGER,
            ativo_id INTEGER,
            local_id INTEGER,
            
            -- Campos internos (só técnicos veem)
            observacoes_internas TEXT,
            
            -- Datas
            data_abertura TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            data_fechamento TIMESTAMP,
            data_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            
            -- Foreign Keys
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE RESTRICT,
            FOREIGN KEY (tecnico_id) REFERENCES usuarios(id) ON DELETE SET NULL,
            FOREIGN KEY (ativo_id) REFERENCES ativos(id) ON DELETE SET NULL,
            FOREIGN KEY (local_id) REFERENCES locais(id) ON DELETE SET NULL
        )
    """)
    print("   ✅ Tabela 'chamados' criada")

    # Índices da tabela chamados
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_usuario ON chamados(usuario_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_tecnico ON chamados(tecnico_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_ativo ON chamados(ativo_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_local ON chamados(local_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_status ON chamados(status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_categoria ON chamados(categoria)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_prioridade ON chamados(prioridade)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_numero ON chamados(numero)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chamados_data ON chamados(data_abertura)")
    print("   ✅ Índices da tabela 'chamados' criados")

    # =========================================================================
    # 2. Tabela de Tratativas (timeline pública do chamado)
    # =========================================================================
    print("\n📋 Criando tabela 'chamado_tratativas'...")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chamado_tratativas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            chamado_id INTEGER NOT NULL,
            usuario_id INTEGER NOT NULL,
            
            tipo TEXT NOT NULL DEFAULT 'Resposta',
            descricao TEXT NOT NULL,
            
            data_hora TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            
            FOREIGN KEY (chamado_id) REFERENCES chamados(id) ON DELETE CASCADE,
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE RESTRICT
        )
    """)
    print("   ✅ Tabela 'chamado_tratativas' criada")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tratativas_chamado ON chamado_tratativas(chamado_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tratativas_usuario ON chamado_tratativas(usuario_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tratativas_data ON chamado_tratativas(data_hora)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tratativas_tipo ON chamado_tratativas(tipo)")
    print("   ✅ Índices da tabela 'chamado_tratativas' criados")

    # =========================================================================
    # 3. Tabela de Logs (auditoria automática - imutável)
    # =========================================================================
    print("\n📋 Criando tabela 'chamado_logs'...")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chamado_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            chamado_id INTEGER NOT NULL,
            usuario_id INTEGER,
            
            campo_alterado TEXT NOT NULL,
            valor_anterior TEXT,
            valor_novo TEXT,
            
            data_hora TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            
            FOREIGN KEY (chamado_id) REFERENCES chamados(id) ON DELETE CASCADE,
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
        )
    """)
    print("   ✅ Tabela 'chamado_logs' criada")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_chamado ON chamado_logs(chamado_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_usuario ON chamado_logs(usuario_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_data ON chamado_logs(data_hora)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_logs_campo ON chamado_logs(campo_alterado)")
    print("   ✅ Índices da tabela 'chamado_logs' criados")

    # =========================================================================
    # 4. Tabela de Termos de Responsabilidade
    # =========================================================================
    print("\n📋 Criando tabela 'termos_responsabilidade'...")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS termos_responsabilidade (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            -- Vínculos
            chamado_id INTEGER NOT NULL,
            usuario_id INTEGER NOT NULL,
            ativo_id INTEGER,
            
            -- Snapshot do ativo no momento da emissão
            codigo_ativo TEXT,
            patrimonio TEXT,
            descricao TEXT,
            
            -- Snapshot do usuário no momento da emissão
            cpf TEXT,
            matricula TEXT,
            cargo_nome TEXT,
            setor_nome TEXT,
            local_nome TEXT,
            
            -- Arquivo gerado
            caminho_arquivo TEXT NOT NULL,
            tipo_arquivo TEXT DEFAULT 'docx',
            
            -- Metadados
            data_emissao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            observacoes TEXT,
            
            FOREIGN KEY (chamado_id) REFERENCES chamados(id) ON DELETE RESTRICT,
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE RESTRICT,
            FOREIGN KEY (ativo_id) REFERENCES ativos(id) ON DELETE SET NULL
        )
    """)
    print("   ✅ Tabela 'termos_responsabilidade' criada")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_termos_chamado ON termos_responsabilidade(chamado_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_termos_usuario ON termos_responsabilidade(usuario_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_termos_ativo ON termos_responsabilidade(ativo_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_termos_data ON termos_responsabilidade(data_emissao)")
    print("   ✅ Índices da tabela 'termos_responsabilidade' criados")

    # =========================================================================
    # 5. Tabela de Posse de Ativos (log histórico)
    # =========================================================================
    print("\n📋 Criando tabela 'posse_ativos'...")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS posse_ativos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            
            -- Vínculos principais
            usuario_id INTEGER NOT NULL,
            ativo_id INTEGER NOT NULL,
            chamado_id INTEGER,
            
            -- Dados da posse
            data_posse TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            tipo TEXT NOT NULL,
            
            -- Snapshot do ativo no momento da posse
            codigo_ativo TEXT,
            descricao TEXT,
            patrimonio TEXT,
            numero_serie TEXT,
            usuario_nome TEXT,
            
            -- Metadados
            observacoes TEXT,
            data_devolucao TIMESTAMP,
            status TEXT DEFAULT 'ativo',
            usuario_atualizou INTEGER,
            
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE RESTRICT,
            FOREIGN KEY (ativo_id) REFERENCES ativos(id) ON DELETE RESTRICT,
            FOREIGN KEY (chamado_id) REFERENCES chamados(id) ON DELETE SET NULL,
            FOREIGN KEY (usuario_atualizou) REFERENCES usuarios(id) ON DELETE SET NULL
        )
    """)
    print("   ✅ Tabela 'posse_ativos' criada")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posse_usuario ON posse_ativos(usuario_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posse_ativo ON posse_ativos(ativo_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posse_chamado ON posse_ativos(chamado_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posse_data ON posse_ativos(data_posse)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posse_status ON posse_ativos(status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_posse_tipo ON posse_ativos(tipo)")
    print("   ✅ Índices da tabela 'posse_ativos' criados")

    # =========================================================================
    # 6. Validação final
    # =========================================================================
    conn.commit()
    
    print("\n" + "=" * 70)
    print("  🎉 MIGRAÇÃO CONCLUÍDA COM SUCESSO!")
    print("=" * 70)
    
    # Lista as tabelas criadas
    cursor.execute("""
        SELECT name FROM sqlite_master 
        WHERE type='table' 
        AND name IN ('chamados', 'chamado_tratativas', 'chamado_logs', 
                     'termos_responsabilidade', 'posse_ativos')
        ORDER BY name
    """)
    tabelas = [r[0] for r in cursor.fetchall()]
    
    print(f"\n  📊 Tabelas criadas/validadas ({len(tabelas)}):")
    for t in tabelas:
        cursor.execute(f"SELECT COUNT(*) FROM {t}")
        total = cursor.fetchone()[0]
        print(f"     • {t:35s} → {total} registros")
    
    # Conta índices
    cursor.execute("""
        SELECT COUNT(*) FROM sqlite_master 
        WHERE type='index' 
        AND name LIKE 'idx_%'
        AND tbl_name IN ('chamados', 'chamado_tratativas', 'chamado_logs', 
                         'termos_responsabilidade', 'posse_ativos')
    """)
    total_indices = cursor.fetchone()[0]
    print(f"\n  🔍 Total de índices criados: {total_indices}")
    
    conn.close()
    
    print("\n" + "=" * 70)
    print("  📋 PRÓXIMOS PASSOS:")
    print("=" * 70)
    print("   1. Reinicie o servidor Flask:")
    print("      python src/app.py")
    print("\n   2. Adicione as rotas web em src/web.py:")
    print("      @web_bp.route('/chamados')")
    print("      @web_bp.route('/posse-ativos')")
    print("\n   3. Adicione o item no menu lateral (base.html):")
    print("      <a href='/chamados'>Chamados</a>")
    print("\n   4. Envie o template .docx do Termo para ajustarmos")
    print("      a geração automática.")
    print("=" * 70)


if __name__ == "__main__":
    try:
        executar_migracao()
    except Exception as e:
        print(f"\n❌ ERRO durante a migração: {e}")
        import traceback
        traceback.print_exc()
        exit(1)