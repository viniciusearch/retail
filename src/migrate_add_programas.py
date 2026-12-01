# src/migrate_add_programas.py
"""Migração: adiciona tabelas de programas e relações com cargos/ativos"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'data', 'equipamentos_v3.db')

def migrar():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 1. Tabela programas
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS programas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL UNIQUE,
            categoria TEXT,
            fornecedor TEXT,
            tipo TEXT DEFAULT 'software',
            custo_mensal REAL DEFAULT 0,
            ativo INTEGER DEFAULT 1,
            descricao TEXT,
            data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("✅ Tabela 'programas' criada")
    
    # 2. Tabela cargo_programas
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cargo_programas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cargo_id INTEGER NOT NULL,
            programa_id INTEGER NOT NULL,
            obrigatorio INTEGER DEFAULT 1,
            FOREIGN KEY (cargo_id) REFERENCES cargos(id) ON DELETE CASCADE,
            FOREIGN KEY (programa_id) REFERENCES programas(id) ON DELETE CASCADE,
            UNIQUE(cargo_id, programa_id)
        )
    """)
    print("✅ Tabela 'cargo_programas' criada")
    
    # 3. Tabela ativo_programas
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ativo_programas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ativo_id INTEGER NOT NULL,
            programa_id INTEGER NOT NULL,
            status TEXT DEFAULT 'pendente',
            data_instalacao TEXT,
            chave_licenca TEXT,
            observacoes TEXT,
            FOREIGN KEY (ativo_id) REFERENCES ativos(id) ON DELETE CASCADE,
            FOREIGN KEY (programa_id) REFERENCES programas(id) ON DELETE CASCADE,
            UNIQUE(ativo_id, programa_id)
        )
    """)
    print("✅ Tabela 'ativo_programas' criada")
    
    # 4. Índices
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_cp_cargo ON cargo_programas(cargo_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_cp_programa ON cargo_programas(programa_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ap_ativo ON ativo_programas(ativo_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ap_programa ON ativo_programas(programa_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ap_status ON ativo_programas(status)")
    print("✅ Índices criados")
    
    # 5. Dados de exemplo (programas comuns em engenharia/TI)
    programas_exemplo = [
        ('Microsoft 365 Business', 'office', 'Microsoft', 'software', 75.00),
        ('AutoCAD 2024', 'cad', 'Autodesk', 'software', 250.00),
        ('Revit 2024', 'cad', 'Autodesk', 'software', 320.00),
        ('SAP Business One', 'erp', 'SAP', 'software', 180.00),
        ('GlobalProtect VPN', 'vpn', 'Palo Alto', 'acesso_web', 0),
        ('Adobe Creative Cloud', 'design', 'Adobe', 'software', 95.00),
        ('Microsoft Project', 'office', 'Microsoft', 'software', 45.00),
        ('SketchUp Pro', 'cad', 'Trimble', 'software', 120.00),
        ('TeamViewer', 'acesso_remoto', 'TeamViewer', 'software', 30.00),
        ('Google Workspace', 'office', 'Google', 'acesso_web', 35.00),
    ]
    
    for nome, categoria, fornecedor, tipo, custo in programas_exemplo:
        try:
            cursor.execute(
                "INSERT INTO programas (nome, categoria, fornecedor, tipo, custo_mensal) VALUES (?, ?, ?, ?, ?)",
                (nome, categoria, fornecedor, tipo, custo)
            )
        except sqlite3.IntegrityError:
            pass  # Já existe
    print(f"✅ {len(programas_exemplo)} programas de exemplo inseridos")
    
    conn.commit()
    conn.close()
    print("🎉 Migração de programas concluída!")

if __name__ == '__main__':
    migrar()