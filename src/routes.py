# src/routes.py - VERSÃO FINAL CONSOLIDADA (v2.4)
import sqlite3
import csv
import io
import os
import uuid
import re
from pdf_generator import gerar_pdf_ativos
from datetime import datetime
from io import StringIO
from flask import Blueprint, jsonify, request, Response, send_file
from parsers import ActivityParser, Exporter

from models import (
    get_db_connection,
    # Ativos
    buscar_ativos, criar_ativo, atualizar_ativo, excluir_ativo,
    obter_atributos_ativo, atualizar_atributos_ativo,
    contar_ativos, contar_ativos_por_status,
    # Dashboard
    contar_ativos_por_tipo, contar_ativos_por_categoria,
    contar_ativos_por_proprietario, contar_ativos_por_local,
    buscar_ativos_recentes, buscar_ativos_com_defeito, buscar_ativos_sem_usuario,
    contar_usuarios_ativos, contar_usuarios_inativos,
    contar_empresas, contar_locais_ativos, contar_setores_ativos,
    # Empresas
    buscar_empresas, obter_empresa, criar_empresa, atualizar_empresa, excluir_empresa,
    # Setores
    buscar_setores, obter_setor, criar_setor, atualizar_setor, excluir_setor,
    # Locais
    buscar_locais, obter_local, criar_local, atualizar_local, excluir_local,
    # Usuários
    buscar_usuarios, obter_usuario, criar_usuario, atualizar_usuario, excluir_usuario,
    # Cargos
    buscar_cargos, obter_cargo, criar_cargo, atualizar_cargo, excluir_cargo,
    # Programas
    buscar_programas, obter_programa, criar_programa, atualizar_programa, excluir_programa,
    # Contratos e Solicitações
    buscar_contratos_locacao, vincular_ativo_contrato, desvincular_ativo_contrato, obter_contratos_do_ativo,
    criar_solicitacao, buscar_solicitacoes,
    # Autenticação
    verificar_credenciais
)

api_bp = Blueprint('api', __name__)


# ============================================================================
# 1. ATIVOS
# ============================================================================

@api_bp.route('/ativos', methods=['GET'])
def buscar_ativos_api():
    filtros = {}
    campos_filtro = ['tipo_ativo', 'categoria', 'status', 'codigo_ativo', 'descricao',
                     'ambiente_local', 'predio', 'setor_local', 'proprietario', 'usuario']
    for campo in campos_filtro:
        valor = request.args.get(campo)
        if valor:
            if ',' in valor:
                filtros[campo] = [v.strip() for v in valor.split(',') if v.strip()]
            else:
                filtros[campo] = valor
    return jsonify([dict(row) for row in buscar_ativos(filtros)])


@api_bp.route('/ativos/<int:ativo_id>', methods=['GET'])
def obter_ativo(ativo_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT a.*, e.nome as proprietario_nome, u.nome_completo as usuario_nome,
                       l.nome as local_nome, l.ambiente as local_ambiente,
                       l.predio as local_predio, l.setor as local_setor
                FROM ativos a
                LEFT JOIN empresas e ON a.proprietario_id = e.id
                LEFT JOIN usuarios u ON a.usuario_atual_id = u.id
                LEFT JOIN locais l ON a.local_atual_id = l.id
                WHERE a.id = ?
            """, (ativo_id,))
            ativo = cursor.fetchone()
            if not ativo:
                return jsonify({"erro": "Ativo não encontrado"}), 404
            return jsonify(dict(ativo))
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar ativo: {str(e)}"}), 500


@api_bp.route('/ativos', methods=['POST'])
def criar_ativo_api():
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Dados JSON obrigatórios"}), 400
    try:
        ativo_id = criar_ativo(dados)
        return jsonify({
            "mensagem": "Ativo cadastrado com sucesso",
            "id": ativo_id,
            "codigo_ativo": dados.get('codigo_ativo')
        }), 201
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except sqlite3.IntegrityError as e:
        if 'UNIQUE constraint failed' in str(e) and 'codigo_ativo' in str(e):
            return jsonify({"erro": "Código de ativo já existe"}), 409
        return jsonify({"erro": "Erro de integridade ao salvar"}), 400
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/ativos/<int:ativo_id>', methods=['PATCH'])
def atualizar_ativo_api(ativo_id):
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Corpo JSON vazio"}), 400
    try:
        if atualizar_ativo(ativo_id, dados):
            return jsonify({"mensagem": "Ativo atualizado"}), 200
        return jsonify({"erro": "Ativo não encontrado"}), 404
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/ativos/<int:ativo_id>', methods=['DELETE'])
def deletar_ativo_api(ativo_id):
    try:
        if excluir_ativo(ativo_id):
            return jsonify({"mensagem": f"Ativo {ativo_id} excluído com sucesso"}), 200
        return jsonify({"erro": "Ativo não encontrado"}), 404
    except Exception as e:
        return jsonify({"erro": f"Erro ao excluir: {str(e)}"}), 500


@api_bp.route('/ativos/<int:ativo_id>/atributos', methods=['GET'])
def obter_atributos_ativo_api(ativo_id):
    try:
        return jsonify(obter_atributos_ativo(ativo_id))
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar atributos: {str(e)}"}), 500


@api_bp.route('/ativos/<int:ativo_id>/atributos', methods=['PUT'])
def atualizar_atributos_ativo_api(ativo_id):
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Dados JSON obrigatórios"}), 400
    try:
        atualizar_atributos_ativo(ativo_id, dados)
        return jsonify({"mensagem": "Atributos atualizados com sucesso"}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao atualizar atributos: {str(e)}"}), 500


# ============================================================================
# 2. EMPRESAS
# ============================================================================

@api_bp.route('/empresas', methods=['GET'])
def listar_empresas():
    try:
        if request.args.get('dropdown') == 'true':
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, nome, tipo FROM empresas ORDER BY nome")
                return jsonify([dict(row) for row in cursor.fetchall()])
        filtros = {}
        if request.args.get('nome'):
            filtros['nome'] = request.args.get('nome')
        if request.args.get('tipo'):
            filtros['tipo'] = request.args.get('tipo')
        return jsonify([dict(row) for row in buscar_empresas(filtros)])
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar empresas: {str(e)}"}), 500


@api_bp.route('/empresas/<int:empresa_id>', methods=['GET'])
def obter_empresa_api(empresa_id):
    try:
        resultado = obter_empresa(empresa_id)
        return jsonify(resultado) if resultado else (jsonify({"erro": "Empresa não encontrada"}), 404)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar empresa: {str(e)}"}), 500


@api_bp.route('/empresas', methods=['POST'])
def criar_empresa_api():
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Dados JSON obrigatórios"}), 400
    try:
        empresa_id = criar_empresa(dados)
        return jsonify({
            "mensagem": "Empresa criada com sucesso",
            "id": empresa_id,
            "nome": dados.get('nome')
        }), 201
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Já existe uma empresa com este nome"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/empresas/<int:empresa_id>', methods=['PUT'])
def atualizar_empresa_api(empresa_id):
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Corpo JSON vazio"}), 400
    try:
        if atualizar_empresa(empresa_id, dados):
            return jsonify({"mensagem": "Empresa atualizada"}), 200
        return jsonify({"erro": "Empresa não encontrada"}), 404
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Nome de empresa já existe"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/empresas/<int:empresa_id>', methods=['DELETE'])
def excluir_empresa_api(empresa_id):
    try:
        if excluir_empresa(empresa_id):
            return jsonify({"mensagem": "Empresa excluída"}), 200
        return jsonify({"erro": "Empresa não encontrada"}), 404
    except ValueError as e:
        return jsonify({"erro": str(e)}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro ao excluir: {str(e)}"}), 500


# ============================================================================
# 3. SETORES
# ============================================================================

@api_bp.route('/setores', methods=['GET'])
def listar_setores():
    try:
        if request.args.get('dropdown') == 'true':
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, nome, sigla FROM setores WHERE ativo = 1 ORDER BY nome")
                return jsonify([dict(row) for row in cursor.fetchall()])
        filtros = {'nome': request.args.get('nome')} if request.args.get('nome') else {}
        return jsonify([dict(row) for row in buscar_setores(filtros)])
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar setores: {str(e)}"}), 500


@api_bp.route('/setores/<int:setor_id>', methods=['GET'])
def obter_setor_api(setor_id):
    try:
        resultado = obter_setor(setor_id)
        return jsonify(resultado) if resultado else (jsonify({"erro": "Setor não encontrado"}), 404)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar setor: {str(e)}"}), 500


@api_bp.route('/setores', methods=['POST'])
def criar_setor_api():
    dados = request.get_json()
    if not dados or not dados.get('nome'):
        return jsonify({"erro": "Campo 'nome' é obrigatório"}), 400
    try:
        return jsonify({
            "mensagem": "Setor criado com sucesso",
            "id": criar_setor(dados)
        }), 201
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Nome ou sigla de setor já existe"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/setores/<int:setor_id>', methods=['PUT'])
def atualizar_setor_api(setor_id):
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Corpo JSON vazio"}), 400
    try:
        if atualizar_setor(setor_id, dados):
            return jsonify({"mensagem": "Setor atualizado"}), 200
        return jsonify({"erro": "Setor não encontrado"}), 404
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Nome ou sigla de setor já existe"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/setores/<int:setor_id>', methods=['DELETE'])
def excluir_setor_api(setor_id):
    try:
        if excluir_setor(setor_id):
            return jsonify({"mensagem": "Setor excluído"}), 200
        return jsonify({"erro": "Setor não encontrado"}), 404
    except ValueError as e:
        return jsonify({"erro": str(e)}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro ao excluir: {str(e)}"}), 500


# ============================================================================
# 4. LOCAIS
# ============================================================================

@api_bp.route('/locais', methods=['GET'])
def listar_locais():
    try:
        if request.args.get('dropdown') == 'true':
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, nome, codigo, ambiente, predio, setor FROM locais WHERE ativo = 1 ORDER BY nome")
                return jsonify([dict(row) for row in cursor.fetchall()])
        filtros = {k: request.args.get(k) for k in ['nome', 'codigo', 'ambiente', 'predio', 'setor'] if request.args.get(k)}
        return jsonify([dict(row) for row in buscar_locais(filtros)])
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar locais: {str(e)}"}), 500


@api_bp.route('/locais/<int:local_id>', methods=['GET'])
def obter_local_api(local_id):
    try:
        resultado = obter_local(local_id)
        return jsonify(resultado) if resultado else (jsonify({"erro": "Local não encontrado"}), 404)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar local: {str(e)}"}), 500


@api_bp.route('/locais', methods=['POST'])
def criar_local_api():
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Dados JSON obrigatórios"}), 400
    for campo in ['nome', 'codigo', 'ambiente', 'setor']:
        if not dados.get(campo):
            return jsonify({"erro": f"Campo '{campo}' é obrigatório"}), 400
    try:
        return jsonify({
            "mensagem": "Local criado com sucesso",
            "id": criar_local(dados)
        }), 201
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Código ou Nome de local já existe"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/locais/<int:local_id>', methods=['PUT'])
def atualizar_local_api(local_id):
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Corpo JSON vazio"}), 400
    try:
        if atualizar_local(local_id, dados):
            return jsonify({"mensagem": "Local atualizado"}), 200
        return jsonify({"erro": "Local não encontrado"}), 404
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Código ou Nome de local já existe"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/locais/<int:local_id>', methods=['DELETE'])
def excluir_local_api(local_id):
    try:
        if excluir_local(local_id):
            return jsonify({"mensagem": "Local excluído"}), 200
        return jsonify({"erro": "Local não encontrado"}), 404
    except ValueError as e:
        return jsonify({"erro": str(e)}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro ao excluir: {str(e)}"}), 500


# ============================================================================
# 5. USUÁRIOS
# ============================================================================

@api_bp.route('/usuarios', methods=['GET'])
def listar_usuarios():
    try:
        if request.args.get('dropdown') == 'true':
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, nome_completo FROM usuarios WHERE status = 'Ativo' ORDER BY nome_completo")
                return jsonify([dict(row) for row in cursor.fetchall()])
        filtros = {}
        if request.args.get('nome'):
            filtros['nome'] = request.args.get('nome')
        if request.args.get('status'):
            filtros['status'] = request.args.get('status')
        if request.args.get('setor_id'):
            filtros['setor_id'] = int(request.args.get('setor_id'))
        return jsonify([dict(row) for row in buscar_usuarios(filtros)])
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar usuários: {str(e)}"}), 500


@api_bp.route('/usuarios/<int:usuario_id>', methods=['GET'])
def obter_usuario_api(usuario_id):
    try:
        resultado = obter_usuario(usuario_id)
        return jsonify(resultado) if resultado else (jsonify({"erro": "Usuário não encontrado"}), 404)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar usuário: {str(e)}"}), 500


@api_bp.route('/usuarios', methods=['POST'])
def criar_usuario_api():
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Dados JSON obrigatórios"}), 400
    try:
        usuario_id = criar_usuario(dados)
        return jsonify({
            "mensagem": "Usuário criado com sucesso",
            "id": usuario_id,
            "nome": dados.get('nome_completo')
        }), 201
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except sqlite3.IntegrityError as e:
        if 'email' in str(e):
            return jsonify({"erro": "E-mail já está em uso"}), 409
        if 'matricula' in str(e):
            return jsonify({"erro": "Matrícula já está em uso"}), 409
        return jsonify({"erro": "Erro de integridade ao salvar"}), 400
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/usuarios/<int:usuario_id>', methods=['PUT'])
def atualizar_usuario_api(usuario_id):
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Corpo JSON vazio"}), 400
    try:
        if atualizar_usuario(usuario_id, dados):
            return jsonify({"mensagem": "Usuário atualizado com sucesso"}), 200
        return jsonify({"erro": "Usuário não encontrado"}), 404
    except sqlite3.IntegrityError as e:
        if 'email' in str(e):
            return jsonify({"erro": "E-mail já está em uso"}), 409
        if 'matricula' in str(e):
            return jsonify({"erro": "Matrícula já está em uso"}), 409
        return jsonify({"erro": "Erro de integridade ao atualizar"}), 400
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/usuarios/<int:usuario_id>', methods=['DELETE'])
def excluir_usuario_api(usuario_id):
    try:
        if excluir_usuario(usuario_id):
            return jsonify({"mensagem": "Usuário excluído com sucesso"}), 200
        return jsonify({"erro": "Usuário não encontrado"}), 404
    except ValueError as e:
        return jsonify({"erro": str(e)}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro ao excluir: {str(e)}"}), 500


@api_bp.route('/usuarios/atualizar-matriculas-lote', methods=['POST'])
def atualizar_matriculas_lote():
    if 'file' not in request.files:
        return jsonify({"erro": "Nenhum arquivo enviado"}), 400
    arquivo = request.files['file']
    if not arquivo.filename.endswith('.csv'):
        return jsonify({"erro": "Apenas arquivos CSV são permitidos"}), 400
    try:
        stream = io.StringIO(arquivo.stream.read().decode("UTF-8-sig"))
        csv_input = csv.DictReader(stream, delimiter=';')
        if 'email' not in csv_input.fieldnames or 'matricula' not in csv_input.fieldnames:
            return jsonify({"erro": "O CSV deve conter as colunas 'email' e 'matricula'"}), 400
        resultados = {"sucesso": 0, "nao_encontrados": [], "erros": []}
        with get_db_connection() as conn:
            cursor = conn.cursor()
            for linha_num, linha in enumerate(csv_input, start=2):
                try:
                    email = linha.get('email', '').strip().lower()
                    matricula = linha.get('matricula', '').strip()
                    if not email or not matricula:
                        resultados["erros"].append(f"Linha {linha_num}: Email ou Matrícula vazios")
                        continue
                    cursor.execute("SELECT id FROM usuarios WHERE email = ?", (email,))
                    usuario = cursor.fetchone()
                    if usuario:
                        cursor.execute("UPDATE usuarios SET matricula = ? WHERE id = ?", (matricula, usuario['id']))
                        resultados["sucesso"] += 1
                    else:
                        resultados["nao_encontrados"].append(f"Linha {linha_num}: Email '{email}' não cadastrado")
                except Exception as e:
                    resultados["erros"].append(f"Linha {linha_num}: {str(e)}")
            conn.commit()
        return jsonify({
            "mensagem": f"Processamento concluído: {resultados['sucesso']} atualizados.",
            "resultados": resultados
        }), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao processar o arquivo: {str(e)}"}), 500


# ============================================================================
# 5B. USUÁRIOS SEM ATIVOS
# ============================================================================

@api_bp.route('/usuarios/sem-ativos', methods=['GET'])
def usuarios_sem_ativos():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT u.id, u.nome_completo, u.email, u.matricula,
                       c.nome as cargo_nome, s.nome as setor_nome, u.status
                FROM usuarios u
                LEFT JOIN cargos c ON u.cargo_id = c.id
                LEFT JOIN setores s ON u.setor_id = s.id
                WHERE u.id NOT IN (
                    SELECT DISTINCT usuario_atual_id
                    FROM ativos
                    WHERE usuario_atual_id IS NOT NULL
                )
                AND u.status = 'Ativo'
                ORDER BY u.nome_completo
            """)
            usuarios = [dict(row) for row in cursor.fetchall()]
            return jsonify({
                'sucesso': True,
                'total': len(usuarios),
                'usuarios': usuarios
            })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"sucesso": False, "erro": f"Erro ao buscar usuários sem ativos: {str(e)}"}), 500


# ============================================================================
# 6. CARGOS
# ============================================================================

@api_bp.route('/cargos', methods=['GET'])
def listar_cargos():
    try:
        if request.args.get('dropdown') == 'true':
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, nome FROM cargos ORDER BY nome")
                return jsonify([dict(row) for row in cursor.fetchall()])
        filtros = {}
        if request.args.get('nome'):
            filtros['nome'] = request.args.get('nome')
        if request.args.get('descricao'):
            filtros['descricao'] = request.args.get('descricao')
        return jsonify([dict(row) for row in buscar_cargos(filtros)])
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar cargos: {str(e)}"}), 500


@api_bp.route('/cargos/<int:cargo_id>', methods=['GET'])
def obter_cargo_api(cargo_id):
    try:
        resultado = obter_cargo(cargo_id)
        return jsonify(resultado) if resultado else (jsonify({"erro": "Cargo não encontrado"}), 404)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar cargo: {str(e)}"}), 500


@api_bp.route('/cargos', methods=['POST'])
def criar_cargo_api():
    dados = request.get_json()
    if not dados or not dados.get('nome'):
        return jsonify({"erro": "Campo 'nome' é obrigatório"}), 400
    try:
        cargo_id = criar_cargo(dados)
        return jsonify({
            "mensagem": "Cargo criado com sucesso",
            "id": cargo_id,
            "nome": dados.get('nome')
        }), 201
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Já existe um cargo com este nome"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/cargos/<int:cargo_id>', methods=['PUT'])
def atualizar_cargo_api(cargo_id):
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Corpo JSON vazio"}), 400
    try:
        if atualizar_cargo(cargo_id, dados):
            return jsonify({"mensagem": "Cargo atualizado com sucesso"}), 200
        return jsonify({"erro": "Cargo não encontrado"}), 404
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Nome de cargo já existe"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/cargos/<int:cargo_id>', methods=['DELETE'])
def excluir_cargo_api(cargo_id):
    try:
        if excluir_cargo(cargo_id):
            return jsonify({"mensagem": "Cargo excluído com sucesso"}), 200
        return jsonify({"erro": "Cargo não encontrado"}), 404
    except ValueError as e:
        return jsonify({"erro": str(e)}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro ao excluir: {str(e)}"}), 500


# ============================================================================
# 6B. PROGRAMAS
# ============================================================================

@api_bp.route('/programas', methods=['GET'])
def listar_programas():
    try:
        if request.args.get('dropdown') == 'true':
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, nome, categoria FROM programas WHERE ativo = 1 ORDER BY nome")
                return jsonify([dict(row) for row in cursor.fetchall()])
        filtros = {}
        if request.args.get('nome'):
            filtros['nome'] = request.args.get('nome')
        if request.args.get('categoria'):
            filtros['categoria'] = request.args.get('categoria')
        return jsonify([dict(row) for row in buscar_programas(filtros)])
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar programas: {str(e)}"}), 500


@api_bp.route('/programas/<int:programa_id>', methods=['GET'])
def obter_programa_api(programa_id):
    try:
        resultado = obter_programa(programa_id)
        return jsonify(resultado) if resultado else (jsonify({"erro": "Programa não encontrado"}), 404)
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar programa: {str(e)}"}), 500


@api_bp.route('/programas', methods=['POST'])
def criar_programa_api():
    dados = request.get_json()
    if not dados or not dados.get('nome'):
        return jsonify({"erro": "Campo 'nome' é obrigatório"}), 400
    try:
        programa_id = criar_programa(dados)
        return jsonify({
            "mensagem": "Programa criado com sucesso",
            "id": programa_id,
            "nome": dados.get('nome')
        }), 201
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Já existe um programa com este nome"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/programas/<int:programa_id>', methods=['PUT'])
def atualizar_programa_api(programa_id):
    dados = request.get_json()
    if not dados:
        return jsonify({"erro": "Corpo JSON vazio"}), 400
    try:
        if atualizar_programa(programa_id, dados):
            return jsonify({"mensagem": "Programa atualizado com sucesso"}), 200
        return jsonify({"erro": "Programa não encontrado"}), 404
    except sqlite3.IntegrityError:
        return jsonify({"erro": "Nome de programa já existe"}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro interno: {str(e)}"}), 500


@api_bp.route('/programas/<int:programa_id>', methods=['DELETE'])
def excluir_programa_api(programa_id):
    try:
        if excluir_programa(programa_id):
            return jsonify({"mensagem": "Programa desativado com sucesso"}), 200
        return jsonify({"erro": "Programa não encontrado"}), 404
    except ValueError as e:
        return jsonify({"erro": str(e)}), 409
    except Exception as e:
        return jsonify({"erro": f"Erro ao excluir: {str(e)}"}), 500


# ============================================================================
# 6C. PERFIS DE CARGO
# ============================================================================

@api_bp.route('/perfis-cargo', methods=['GET'])
def listar_perfis_cargo():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT c.id, c.nome, c.descricao,
                       COALESCE(COUNT(cp.programa_id), 0) as total_programas,
                       COALESCE(SUM(CASE WHEN cp.obrigatorio = 1 THEN 1 ELSE 0 END), 0) as total_obrigatorios
                FROM cargos c
                LEFT JOIN cargo_programas cp ON c.id = cp.cargo_id
                LEFT JOIN programas p ON cp.programa_id = p.id AND p.ativo = 1
                GROUP BY c.id
                ORDER BY c.nome
            """)
            return jsonify([dict(row) for row in cursor.fetchall()])
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"erro": f"Erro ao buscar perfis de cargo: {str(e)}"}), 500


@api_bp.route('/perfis-cargo/<int:cargo_id>', methods=['GET'])
def obter_perfil_cargo(cargo_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, nome, descricao FROM cargos WHERE id = ?", (cargo_id,))
            cargo = cursor.fetchone()
            if not cargo:
                return jsonify({"erro": "Cargo não encontrado"}), 404
            cargo_dict = dict(cargo)
            cursor.execute("""
                SELECT cp.programa_id, cp.obrigatorio, p.nome, p.categoria, p.fornecedor, p.tipo
                FROM cargo_programas cp
                JOIN programas p ON cp.programa_id = p.id
                WHERE cp.cargo_id = ? AND p.ativo = 1
                ORDER BY cp.obrigatorio DESC, p.nome
            """, (cargo_id,))
            cargo_dict['programas'] = [dict(row) for row in cursor.fetchall()]
            cursor.execute("SELECT id, nome, categoria, tipo FROM programas WHERE ativo = 1 ORDER BY nome")
            cargo_dict['todos_programas'] = [dict(row) for row in cursor.fetchall()]
            return jsonify(cargo_dict)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"erro": f"Erro ao buscar perfil de cargo: {str(e)}"}), 500


@api_bp.route('/perfis-cargo/<int:cargo_id>', methods=['PUT'])
def salvar_perfil_cargo(cargo_id):
    dados = request.get_json()
    if not dados or 'programas' not in dados:
        return jsonify({"erro": "Campo 'programas' obrigatório"}), 400
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM cargos WHERE id = ?", (cargo_id,))
            if not cursor.fetchone():
                return jsonify({"erro": "Cargo não encontrado"}), 404
            cursor.execute("DELETE FROM cargo_programas WHERE cargo_id = ?", (cargo_id,))
            for prog in dados['programas']:
                programa_id = prog.get('programa_id')
                obrigatorio = 1 if prog.get('obrigatorio', False) else 0
                if programa_id:
                    cursor.execute("""
                        INSERT INTO cargo_programas (cargo_id, programa_id, obrigatorio)
                        VALUES (?, ?, ?)
                    """, (cargo_id, programa_id, obrigatorio))
            conn.commit()
            return jsonify({"mensagem": "Perfil de cargo atualizado com sucesso"}), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"erro": f"Erro ao salvar perfil de cargo: {str(e)}"}), 500


# ============================================================================
# 7. PERFIS (ACESSO)
# ============================================================================

@api_bp.route('/perfis', methods=['GET'])
def listar_perfis():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            query = ("SELECT id, nome FROM perfis_usuario ORDER BY nivel_acesso DESC"
                     if request.args.get('dropdown') == 'true'
                     else "SELECT id, nome, nivel_acesso, descricao FROM perfis_usuario ORDER BY nivel_acesso DESC")
            cursor.execute(query)
            return jsonify([dict(row) for row in cursor.fetchall()])
    except Exception as e:
        return jsonify({"erro": f"Erro ao buscar perfis: {str(e)}"}), 500


# ============================================================================
# 8. CONTRATOS E SOLICITAÇÕES
# ============================================================================

@api_bp.route('/contratos-locacao', methods=['GET'])
def buscar_contratos_locacao_api():
    filtros = {k: request.args.get(k) for k in ['numero_contrato', 'fornecedor', 'status'] if request.args.get(k)}
    return jsonify([dict(row) for row in buscar_contratos_locacao(filtros)])


@api_bp.route('/solicitacoes', methods=['GET'])
def buscar_solicitacoes_api():
    filtros = {'status': request.args.get('status')} if request.args.get('status') else {}
    return jsonify([dict(row) for row in buscar_solicitacoes(filtros)])


# ============================================================================
# 9. EXPORTAÇÃO E UPLOAD
# ============================================================================

@api_bp.route('/ativos/exportar', methods=['GET'])
def exportar_ativos():
    try:
        filtros = {k: request.args.get(k, '').strip() for k in ['tipo_ativo', 'categoria', 'status', 'ambiente_local', 'predio', 'setor_local'] if request.args.get(k)}
        resultados = buscar_ativos(filtros)
        if not resultados:
            return jsonify({'sucesso': False, 'erro': 'Nenhum ativo encontrado'}), 404
        output = StringIO()
        writer = csv.writer(output)
        cabecalho = ['codigo_ativo', 'tipo_ativo', 'categoria', 'descricao', 'status',
                     'proprietario_nome', 'usuario_nome', 'local_nome', 'projeto']
        writer.writerow(cabecalho)
        for row in resultados:
            writer.writerow([str(row.get(c, '')) if row.get(c) is not None else '' for c in cabecalho])
        filename = f'ativos_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        return Response(output.getvalue(), mimetype='text/csv', headers={'Content-Disposition': f'attachment; filename={filename}'})
    except Exception as e:
        return jsonify({'sucesso': False, 'erro': f'Erro ao exportar: {str(e)}'}), 500


@api_bp.route('/ativos/relatorio-pdf', methods=['GET'])
def gerar_relatorio_pdf():
    try:
        filtros = {}
        campos_filtro = ['tipo_ativo', 'categoria', 'status', 'codigo_ativo', 'descricao',
                         'ambiente_local', 'predio', 'setor_local', 'proprietario', 'usuario']
        for campo in campos_filtro:
            valor = request.args.get(campo)
            if valor:
                if ',' in valor:
                    filtros[campo] = [v.strip() for v in valor.split(',') if v.strip()]
                else:
                    filtros[campo] = valor
        resultados = buscar_ativos(filtros)
        if not resultados:
            return jsonify({'sucesso': False, 'erro': 'Nenhum ativo encontrado para o relatório'}), 404
        filtros_legiveis = {}
        if filtros.get('tipo_ativo'):
            filtros_legiveis['Tipo'] = filtros['tipo_ativo']
        if filtros.get('status'):
            filtros_legiveis['Status'] = filtros['status']
        if filtros.get('proprietario'):
            filtros_legiveis['Proprietário'] = filtros['proprietario']
        if filtros.get('codigo_ativo'):
            filtros_legiveis['Código'] = filtros['codigo_ativo']
        pdf_bytes = gerar_pdf_ativos([dict(row) for row in resultados], filtros_aplicados=filtros_legiveis)
        filename = f'relatorio_ativos_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf'
        return send_file(io.BytesIO(pdf_bytes), mimetype='application/pdf', as_attachment=True, download_name=filename)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'sucesso': False, 'erro': f'Erro ao gerar PDF: {str(e)}'}), 500


@api_bp.route('/ativos/lote', methods=['POST'])
def processar_lote_ativos():
    if 'file' not in request.files:
        return jsonify({"erro": "Nenhum arquivo enviado"}), 400
    arquivo = request.files['file']
    if not arquivo.filename.endswith('.csv'):
        return jsonify({"erro": "Apenas arquivos CSV são permitidos"}), 400
    try:
        stream = io.StringIO(arquivo.stream.read().decode("UTF-8-sig"))
        csv_input = csv.DictReader(stream, delimiter=';')
        if 'DESCRITIVO' not in csv_input.fieldnames:
            return jsonify({"erro": "Formato de CSV inválido. Use o modelo da obra."}), 400
        resultados = {"sucesso": 0, "erros": [], "detalhes": []}
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cache_empresas = {r['nome']: r['id'] for r in cursor.execute("SELECT id, nome FROM empresas").fetchall()}
            cache_locais = {r['nome']: r['id'] for r in cursor.execute("SELECT id, nome FROM locais").fetchall()}
            cache_usuarios = {r['nome_completo']: r['id'] for r in cursor.execute("SELECT id, nome_completo FROM usuarios").fetchall()}
            for linha_num, linha in enumerate(csv_input, start=2):
                try:
                    descritivo = linha.get('DESCRITIVO', '').strip()
                    if not descritivo:
                        continue
                    pat_serie = linha.get('PATRIMONIO_NUMERO_SERIE', '').strip()
                    patrimonio, numero_serie = None, None
                    if '/' in pat_serie:
                        partes = [p.strip() for p in pat_serie.split('/')]
                        if len(partes) >= 1 and partes[0].upper() not in ['SEM PATR', '']:
                            patrimonio = partes[0]
                        if len(partes) >= 2 and partes[1].upper() not in ['SEM SN', 'SEM Nº SERIE', '']:
                            numero_serie = partes[1]
                    elif pat_serie and pat_serie.upper() not in ['SEM PATR', 'SEM SN']:
                        numero_serie = pat_serie
                    centro_custo = linha.get('CENTRO CUSTO', '').strip()
                    empresa_id = cache_empresas.get(centro_custo)
                    if not empresa_id:
                        cursor.execute("SELECT id FROM empresas WHERE nome LIKE ?", (f"%{centro_custo}%",))
                        res = cursor.fetchone()
                        empresa_id = res[0] if res else None
                    if not empresa_id:
                        raise ValueError(f"Proprietário '{centro_custo}' não encontrado")
                    local_nome = linha.get('LOCAL ATUAL', '').strip()
                    local_id = cache_locais.get(local_nome)
                    if not local_id:
                        raise ValueError(f"Local '{local_nome}' não cadastrado no sistema")
                    usuario_nome = linha.get('USUÁRIO', '').strip()
                    usuario_id = cache_usuarios.get(usuario_nome)
                    desc_upper = descritivo.upper()
                    tipo_ativo, categoria = 'hardware', 'Outros'
                    if 'NOTEBOOK' in desc_upper:
                        categoria = 'Notebook'
                    elif 'MONITOR' in desc_upper:
                        tipo_ativo, categoria = 'periferico', 'Monitor'
                    elif 'SMARTPHONE' in desc_upper:
                        categoria = 'Smartphone'
                    elif 'TABLET' in desc_upper:
                        categoria = 'Tablet'
                    elif 'IMPRESSORA' in desc_upper:
                        tipo_ativo, categoria = 'periferico', 'Impressora'
                    elif 'RADIO' in desc_upper or 'WALKIE' in desc_upper:
                        tipo_ativo, categoria = 'radio', 'Walkie-Talkie'
                    obs = linha.get('OBSERVAÇÃO', '').strip().upper()
                    status = ('Desmobilizado' if 'DESMOBILIZADO' in obs
                              else 'Em Estoque' if 'ESTOQUE' in obs
                              else 'Com Defeito' if 'DEFEITO' in obs
                              else 'Em uso')
                    codigo_ativo = f"{categoria[:3].upper()}-{linha_num}"
                    cursor.execute("""
                        INSERT INTO ativos (codigo_ativo, patrimonio, numero_serie, tipo_ativo, categoria,
                                           descricao, status, proprietario_id, usuario_atual_id, local_atual_id,
                                           projeto, observacoes)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (codigo_ativo, patrimonio, numero_serie, tipo_ativo, categoria,
                          descritivo, status, empresa_id, usuario_id, local_id,
                          linha.get('OBRA / PROJETO'), obs))
                    ativo_id = cursor.lastrowid
                    if 'IMEI' in linha and linha['IMEI']:
                        cursor.execute("INSERT INTO atributos_ativos (ativo_id, chave, valor) VALUES (?, ?, ?)",
                                       (ativo_id, 'imei', linha['IMEI']))
                    resultados["sucesso"] += 1
                except Exception as e:
                    resultados["erros"].append(f"Linha {linha_num}: {str(e)}")
            conn.commit()
        return jsonify({
            "mensagem": f"Processamento concluído: {resultados['sucesso']} importados.",
            "resultados": resultados
        }), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao processar: {str(e)}"}), 500


# ============================================================================
# 10. SAÚDE E AUTENTICAÇÃO
# ============================================================================

@api_bp.route('/health', methods=['GET'])
def health_check():
    try:
        with get_db_connection() as conn:
            total = conn.execute("SELECT COUNT(*) FROM ativos").fetchone()[0]
            return jsonify({'status': 'online', 'total_ativos': total})
    except Exception as e:
        return jsonify({'status': 'error', 'erro': str(e)}), 500


@api_bp.route('/login', methods=['POST'])
def login_api():
    dados = request.get_json()
    if not dados or not dados.get('email') or not dados.get('password'):
        return jsonify({"erro": "Email e senha são obrigatórios"}), 400
    try:
        usuario = verificar_credenciais(dados['email'], dados['password'])
        if usuario:
            return jsonify({"sucesso": True, "usuario": usuario}), 200
        return jsonify({"erro": "Email ou senha inválidos"}), 401
    except Exception as e:
        return jsonify({"erro": f"Erro na autenticação: {str(e)}"}), 500


# ============================================================================
# 11. DASHBOARD
# ============================================================================

@api_bp.route('/dashboard', methods=['GET'])
def dashboard_data():
    try:
        filtros_locais = {}
        if request.args.get('ambiente'):
            filtros_locais['ambiente'] = request.args.get('ambiente')
        if request.args.get('setor'):
            filtros_locais['setor'] = request.args.get('setor')

        total_ativos = contar_ativos()
        ativos_por_status = contar_ativos_por_status()
        ativos_por_tipo = contar_ativos_por_tipo()
        ativos_por_categoria = contar_ativos_por_categoria()
        ativos_por_proprietario = contar_ativos_por_proprietario()
        ativos_por_local = contar_ativos_por_local(filtros_locais)

        total_usuarios_ativos = contar_usuarios_ativos()
        total_usuarios_inativos = contar_usuarios_inativos()
        total_empresas = contar_empresas()
        total_locais = contar_locais_ativos()
        total_setores = contar_setores_ativos()

        status_dict = {row['status']: row['total'] for row in ativos_por_status}
        em_uso = status_dict.get('Em uso', 0)
        devolvido = status_dict.get('Devolvido', 0)
        em_estoque = status_dict.get('Em Estoque', 0)
        com_defeito = status_dict.get('Com Defeito', 0)
        desmobilizado = status_dict.get('Desmobilizado', 0)

        ativos_recentes = [dict(row) for row in buscar_ativos_recentes(5)]
        ativos_com_defeito = [dict(row) for row in buscar_ativos_com_defeito()]
        ativos_sem_usuario = [dict(row) for row in buscar_ativos_sem_usuario()]

        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COUNT(*) as total FROM usuarios
                WHERE id NOT IN (
                    SELECT DISTINCT usuario_atual_id
                    FROM ativos
                    WHERE usuario_atual_id IS NOT NULL
                )
                AND status = 'Ativo'
            """)
            usuarios_sem_ativos_count = cursor.fetchone()['total']

        with get_db_connection() as conn:
            cursor = conn.cursor()
            ambientes = [r[0] for r in cursor.execute(
                "SELECT DISTINCT ambiente FROM locais WHERE ambiente IS NOT NULL ORDER BY ambiente"
            ).fetchall()]
            setores = [r[0] for r in cursor.execute(
                "SELECT DISTINCT setor FROM locais WHERE setor IS NOT NULL ORDER BY setor"
            ).fetchall()]

        return jsonify({
            'sucesso': True,
            'dados': {
                'kpis': {
                    'total_ativos': total_ativos,
                    'em_uso': em_uso,
                    'devolvido': devolvido,
                    'em_estoque': em_estoque,
                    'com_defeito': com_defeito,
                    'desmobilizado': desmobilizado,
                    'total_usuarios_ativos': total_usuarios_ativos,
                    'total_usuarios_inativos': total_usuarios_inativos,
                    'total_empresas': total_empresas,
                    'total_locais': total_locais,
                    'total_setores': total_setores
                },
                'graficos': {
                    'por_status': [dict(row) for row in ativos_por_status],
                    'por_tipo': [dict(row) for row in ativos_por_tipo],
                    'por_categoria': [dict(row) for row in ativos_por_categoria],
                    'por_proprietario': [dict(row) for row in ativos_por_proprietario],
                    'por_local': [dict(row) for row in ativos_por_local]
                },
                'filtros_locais': {
                    'ambientes': ambientes,
                    'setores': setores,
                    'ambiente_selecionado': filtros_locais.get('ambiente', ''),
                    'setor_selecionado': filtros_locais.get('setor', '')
                },
                'alertas': {
                    'ativos_com_defeito': ativos_com_defeito,
                    'ativos_sem_usuario': ativos_sem_usuario,
                    'usuarios_sem_ativos': usuarios_sem_ativos_count
                },
                'recentes': ativos_recentes
            }
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'sucesso': False, 'erro': f'Erro ao carregar dashboard: {str(e)}'}), 500


# ============================================================================
# 12. DETALHES DE LOCAIS (Accordion)
# ============================================================================

@api_bp.route('/dashboard/locais-detalhes', methods=['GET'])
def dashboard_locais_detalhes():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT l.id, l.nome, l.codigo, l.ambiente, l.predio, l.setor,
                       COUNT(a.id) as total_ativos
                FROM locais l
                LEFT JOIN ativos a ON a.local_atual_id = l.id
                WHERE l.ativo = 1
                GROUP BY l.id
                HAVING total_ativos > 0
                ORDER BY total_ativos DESC, l.nome
            """)
            locais = [dict(r) for r in cursor.fetchall()]

            for local in locais:
                cursor.execute("""
                    SELECT u.id as usuario_id, u.nome_completo, u.matricula,
                           c.nome as cargo_nome, COUNT(a.id) as total_ativos
                    FROM usuarios u
                    JOIN ativos a ON a.usuario_atual_id = u.id
                    LEFT JOIN cargos c ON u.cargo_id = c.id
                    WHERE a.local_atual_id = ?
                    GROUP BY u.id
                    ORDER BY total_ativos DESC
                """, (local['id'],))
                usuarios = [dict(r) for r in cursor.fetchall()]

                for usuario in usuarios:
                    cursor.execute("""
                        SELECT a.id, a.codigo_ativo, a.patrimonio, a.descricao,
                               a.tipo_ativo, a.categoria, a.status,
                               e.nome as proprietario_nome
                        FROM ativos a
                        LEFT JOIN empresas e ON a.proprietario_id = e.id
                        WHERE a.usuario_atual_id = ? AND a.local_atual_id = ?
                        ORDER BY a.categoria, a.codigo_ativo
                    """, (usuario['usuario_id'], local['id']))
                    usuario['ativos'] = [dict(r) for r in cursor.fetchall()]

                local['usuarios'] = usuarios

                cursor.execute("""
                    SELECT a.id, a.codigo_ativo, a.patrimonio, a.descricao,
                           a.tipo_ativo, a.categoria, a.status,
                           e.nome as proprietario_nome
                    FROM ativos a
                    LEFT JOIN empresas e ON a.proprietario_id = e.id
                    WHERE a.local_atual_id = ?
                      AND (a.usuario_atual_id IS NULL OR a.usuario_atual_id = '')
                    ORDER BY a.categoria, a.codigo_ativo
                """, (local['id'],))
                local['ativos_sem_usuario'] = [dict(r) for r in cursor.fetchall()]

            return jsonify(locais)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"erro": f"Erro ao buscar detalhes: {str(e)}"}), 500


@api_bp.route('/locais/<int:local_id>/detalhes', methods=['GET'])
def detalhes_local(local_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, nome, codigo, ambiente, predio, setor FROM locais WHERE id = ? AND ativo = 1",
                           (local_id,))
            local = cursor.fetchone()
            if not local:
                return jsonify({"erro": "Local não encontrado"}), 404
            local_dict = dict(local)

            cursor.execute("SELECT COUNT(*) as total FROM ativos WHERE local_atual_id = ?", (local_id,))
            local_dict['total_ativos'] = cursor.fetchone()['total']

            cursor.execute("SELECT categoria, COUNT(*) as total FROM ativos WHERE local_atual_id = ? GROUP BY categoria ORDER BY total DESC", (local_id,))
            local_dict['ativos_por_categoria'] = [dict(r) for r in cursor.fetchall()]

            cursor.execute("SELECT tipo_ativo, COUNT(*) as total FROM ativos WHERE local_atual_id = ? GROUP BY tipo_ativo ORDER BY total DESC", (local_id,))
            local_dict['ativos_por_tipo'] = [dict(r) for r in cursor.fetchall()]

            cursor.execute("SELECT e.nome as proprietario_nome, COUNT(a.id) as total FROM ativos a LEFT JOIN empresas e ON a.proprietario_id = e.id WHERE a.local_atual_id = ? GROUP BY e.nome ORDER BY total DESC", (local_id,))
            local_dict['ativos_por_proprietario'] = [dict(r) for r in cursor.fetchall()]

            cursor.execute("SELECT status, COUNT(*) as total FROM ativos WHERE local_atual_id = ? GROUP BY status ORDER BY total DESC", (local_id,))
            local_dict['ativos_por_status'] = [dict(r) for r in cursor.fetchall()]

            cursor.execute("""
                SELECT u.id, u.nome_completo, u.matricula, u.email,
                       c.nome as cargo_nome, s.nome as setor_nome,
                       COUNT(a.id) as total_ativos
                FROM usuarios u
                JOIN ativos a ON a.usuario_atual_id = u.id
                LEFT JOIN cargos c ON u.cargo_id = c.id
                LEFT JOIN setores s ON u.setor_id = s.id
                WHERE a.local_atual_id = ?
                GROUP BY u.id
                ORDER BY total_ativos DESC
            """, (local_id,))
            usuarios = [dict(r) for r in cursor.fetchall()]

            for usuario in usuarios:
                cursor.execute("""
                    SELECT a.id, a.codigo_ativo, a.patrimonio, a.descricao,
                           a.tipo_ativo, a.categoria, a.status,
                           e.nome as proprietario_nome
                    FROM ativos a
                    LEFT JOIN empresas e ON a.proprietario_id = e.id
                    WHERE a.usuario_atual_id = ? AND a.local_atual_id = ?
                    ORDER BY a.codigo_ativo
                """, (usuario['id'], local_id))
                usuario['ativos'] = [dict(r) for r in cursor.fetchall()]

            local_dict['usuarios'] = usuarios

            cursor.execute("""
                SELECT a.id, a.codigo_ativo, a.patrimonio, a.descricao,
                       a.tipo_ativo, a.categoria, a.status,
                       u.nome_completo as usuario_nome,
                       e.nome as proprietario_nome
                FROM ativos a
                LEFT JOIN usuarios u ON a.usuario_atual_id = u.id
                LEFT JOIN empresas e ON a.proprietario_id = e.id
                WHERE a.local_atual_id = ?
                ORDER BY a.codigo_ativo
            """, (local_id,))
            local_dict['ativos'] = [dict(r) for r in cursor.fetchall()]

            return jsonify(local_dict)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"erro": f"Erro ao buscar detalhes: {str(e)}"}), 500


# ============================================================================
# 13. SETORES E LOCAIS (Tabela Dashboard)
# ============================================================================

@api_bp.route('/dashboard/setores-locais', methods=['GET'])
def dashboard_setores_locais():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    l.id, l.nome as local_nome, l.codigo as local_codigo,
                    l.ambiente, l.predio, l.setor as setor_nome,
                    COUNT(a.id) as total_ativos,
                    COALESCE(SUM(CASE WHEN a.status = 'Em uso' THEN 1 ELSE 0 END), 0) as ativos_em_uso,
                    COALESCE(SUM(CASE WHEN a.status IN ('Em Estoque', 'Devolvido') THEN 1 ELSE 0 END), 0) as ativos_disponiveis,
                    COALESCE(SUM(CASE WHEN a.status = 'Com Defeito' THEN 1 ELSE 0 END), 0) as ativos_defeito,
                    COUNT(DISTINCT a.usuario_atual_id) as total_usuarios
                FROM locais l
                LEFT JOIN ativos a ON a.local_atual_id = l.id
                WHERE l.ativo = 1
                GROUP BY l.id
                ORDER BY total_ativos DESC, l.nome ASC
            """)
            locais = [dict(r) for r in cursor.fetchall()]

            total_geral = sum(l['total_ativos'] for l in locais) or 1
            for local in locais:
                local['percentual'] = round((local['total_ativos'] / total_geral) * 100, 1)

            cursor.execute("""
                SELECT l.setor as setor_nome,
                       COUNT(DISTINCT l.id) as total_locais,
                       COUNT(a.id) as total_ativos,
                       COUNT(DISTINCT a.usuario_atual_id) as total_usuarios
                FROM locais l
                LEFT JOIN ativos a ON a.local_atual_id = l.id
                WHERE l.ativo = 1 AND l.setor IS NOT NULL
                GROUP BY l.setor
                ORDER BY total_ativos DESC
            """)
            setores_resumo = [dict(r) for r in cursor.fetchall()]

            return jsonify({
                'sucesso': True,
                'dados': {
                    'locais': locais,
                    'setores_resumo': setores_resumo,
                    'total_geral_ativos': total_geral
                }
            })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"sucesso": False, "erro": f"Erro ao buscar setores/locais: {str(e)}"}), 500


# ============================================================================
# 14. PROPRIETÁRIOS E ATIVOS (drill-down)
# ============================================================================

@api_bp.route('/dashboard/proprietarios-detalhes', methods=['GET'])
def dashboard_proprietarios_detalhes():
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    e.id,
                    e.nome as proprietario_nome,
                    e.tipo as proprietario_tipo,
                    COUNT(a.id) as total_ativos,
                    COALESCE(SUM(CASE WHEN a.status = 'Em uso' THEN 1 ELSE 0 END), 0) as ativos_em_uso,
                    COALESCE(SUM(CASE WHEN a.status IN ('Em Estoque', 'Devolvido') THEN 1 ELSE 0 END), 0) as ativos_disponiveis,
                    COALESCE(SUM(CASE WHEN a.status = 'Com Defeito' THEN 1 ELSE 0 END), 0) as ativos_defeito
                FROM empresas e
                LEFT JOIN ativos a ON a.proprietario_id = e.id
                GROUP BY e.id
                HAVING total_ativos > 0
                ORDER BY total_ativos DESC, e.nome ASC
            """)
            proprietarios = [dict(r) for r in cursor.fetchall()]

            for prop in proprietarios:
                cursor.execute("""
                    SELECT l.id as local_id, l.nome as local_nome,
                           l.ambiente, l.setor as setor_nome,
                           COUNT(a.id) as total_ativos
                    FROM ativos a
                    LEFT JOIN locais l ON a.local_atual_id = l.id
                    WHERE a.proprietario_id = ?
                    GROUP BY l.id
                    ORDER BY total_ativos DESC
                """, (prop['id'],))
                locais = [dict(r) for r in cursor.fetchall()]

                for local in locais:
                    cursor.execute("""
                        SELECT a.id, a.codigo_ativo, a.patrimonio, a.descricao,
                               a.tipo_ativo, a.categoria, a.status,
                               u.nome_completo as usuario_nome,
                               l.nome as local_nome
                        FROM ativos a
                        LEFT JOIN usuarios u ON a.usuario_atual_id = u.id
                        LEFT JOIN locais l ON a.local_atual_id = l.id
                        WHERE a.proprietario_id = ? AND a.local_atual_id = ?
                        ORDER BY a.categoria, a.codigo_ativo
                    """, (prop['id'], local['local_id']))
                    local['ativos'] = [dict(r) for r in cursor.fetchall()]

                prop['locais'] = locais

                cursor.execute("""
                    SELECT a.id, a.codigo_ativo, a.patrimonio, a.descricao,
                           a.tipo_ativo, a.categoria, a.status,
                           u.nome_completo as usuario_nome
                    FROM ativos a
                    LEFT JOIN usuarios u ON a.usuario_atual_id = u.id
                    WHERE a.proprietario_id = ?
                      AND (a.local_atual_id IS NULL OR a.local_atual_id = '')
                    ORDER BY a.categoria, a.codigo_ativo
                """, (prop['id'],))
                prop['ativos_sem_local'] = [dict(r) for r in cursor.fetchall()]

            return jsonify(proprietarios)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"erro": f"Erro ao buscar proprietários: {str(e)}"}), 500


# ============================================================================
# 15. ATIVIDADES DE TI (Parser de PDF - Standalone)
# ============================================================================

UPLOAD_DIR_ATIVIDADES = os.path.join(os.path.dirname(__file__), 'uploads', 'atividades')
os.makedirs(UPLOAD_DIR_ATIVIDADES, exist_ok=True)


@api_bp.route('/atividades/processar', methods=['POST'])
def processar_atividades():
    """Upload de PDF de atividades → parsing → retorna JSON para pré-visualização."""
    if 'file' not in request.files:
        return jsonify({"sucesso": False, "erro": "Nenhum arquivo enviado"}), 400

    arquivo = request.files['file']
    if not arquivo.filename or not arquivo.filename.lower().endswith('.pdf'):
        return jsonify({"sucesso": False, "erro": "Apenas arquivos PDF são permitidos"}), 400

    file_id = uuid.uuid4().hex[:12]
    temp_path = os.path.join(UPLOAD_DIR_ATIVIDADES, f"{file_id}.pdf")
    json_path = os.path.join(UPLOAD_DIR_ATIVIDADES, f"{file_id}.json")
    debug_path = os.path.join(UPLOAD_DIR_ATIVIDADES, f"{file_id}_debug.json")

    try:
        arquivo.save(temp_path)

        parser = ActivityParser(temp_path)
        relatorio = parser.parse()
        debug_info = parser.get_debug_info()

        # Salva debug para análise
        import json as json_lib
        with open(debug_path, 'w', encoding='utf-8') as f:
            json_lib.dump(debug_info, f, ensure_ascii=False, indent=2)

        if relatorio.total_atividades == 0:
            return jsonify({
                "sucesso": False,
                "erro": "Nenhuma atividade reconhecida no PDF. Verifique o formato.",
                "debug": debug_info
            }), 422

        Exporter.to_json(relatorio, json_path)

        return jsonify({
            "sucesso": True,
            "file_id": file_id,
            "meta": {
                "competencia": relatorio.competencia,
                "periodo_inicio": relatorio.periodo_inicio.isoformat() if relatorio.periodo_inicio else None,
                "periodo_fim": relatorio.periodo_fim.isoformat() if relatorio.periodo_fim else None,
                "total_atividades": relatorio.total_atividades,
                "total_horas": relatorio.total_horas,
                "responsaveis": relatorio.responsaveis,
                "categorias": relatorio.categorias,
            },
            "resumo_por_responsavel": relatorio.resumo_por_responsavel(),
            "atividades": Exporter.to_list(relatorio),
        }), 200

    except FileNotFoundError as e:
        return jsonify({"sucesso": False, "erro": str(e)}), 400
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"sucesso": False, "erro": f"Erro ao processar PDF: {str(e)}"}), 500
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)
    
@api_bp.route('/atividades/download/<file_id>', methods=['GET'])
def baixar_atividades(file_id: str):
    """Baixa o JSON gerado (para importar no Power BI)."""
    # Sanitização: só permite hex
    if not file_id.isalnum() or len(file_id) != 12:
        return jsonify({"erro": "Identificador inválido"}), 400

    json_path = os.path.join(UPLOAD_DIR_ATIVIDADES, f"{file_id}.json")
    
    # Debug: verifica se o arquivo existe
    if not os.path.exists(json_path):
        # Lista arquivos no diretório para debug
        try:
            arquivos = os.listdir(UPLOAD_DIR_ATIVIDADES)
            return jsonify({
                "erro": f"Arquivo não encontrado: {file_id}.json",
                "arquivos_existentes": arquivos
            }), 404
        except Exception as e:
            return jsonify({"erro": f"Arquivo não encontrado e erro ao listar: {str(e)}"}), 404

    return send_file(
        json_path,
        mimetype='application/json',
        as_attachment=True,
        download_name=f"atividades_ti_{file_id}.json"
    )