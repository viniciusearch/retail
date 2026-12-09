#!/usr/bin/env python3
"""
Script de instalação do módulo Parser de Relatórios de Atividades.
Executa uma única vez para criar toda a estrutura de arquivos.

Uso:
    python setup_parser.py
"""

import os
from pathlib import Path

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================
BASE_DIR = Path(__file__).parent
SRC_DIR = BASE_DIR / "src"
PARSERS_DIR = SRC_DIR / "parsers"
UPLOADS_DIR = SRC_DIR / "uploads" / "atividades"
TEMPLATES_DIR = SRC_DIR / "templates"

# ============================================================================
# CONTEÚDO DOS ARQUIVOS
# ============================================================================

ENUMS_PY = '''\
"""Enumerações, estados e padrões de detecção do parser de atividades."""

from enum import Enum, auto
from typing import Final


class ParserState(Enum):
    """Estados da máquina de parsing."""
    IDLE = auto()
    EXPECTING_RESPONSIBLE = auto()
    PARSING_TABLE = auto()
    PARSING_ACTIVITY = auto()
    PARSING_DESCRIPTION = auto()


class TipoRegistro(str, Enum):
    """Tipos de registro conhecidos no relatório."""
    SOLUCAO_FINAL = "Solução final"
    CONFIGURACAO_REALIZADA = "Configuração Realizada"
    INFORMACAO_USUARIO = "Informação ao usuário"
    APROVACAO_GESTOR = "Aprovação do Superior/Gestor"
    ATENDIMENTO_ANALISTA = "Atendimento do Analista"
    REUNIAO_REALIZADA = "Reunião realizada"
    TESTE_INVESTIGACAO = "Teste de investigação"
    TESTE_VALIDACAO = "Teste de validação"
    IMPLEMENTACAO = "Implementação/ Desenvolvimento"
    CHAMADO_FORNECEDOR = "Chamado aberto no fornecedor"
    CHAMADO_REPROVADO = "Chamado reprovado"

    @classmethod
    def from_text(cls, text: str) -> "TipoRegistro | None":
        """Identifica o tipo de registro a partir do texto (match parcial)."""
        t = text.strip().lower()
        for tipo in cls:
            if tipo.value.lower() in t:
                return tipo
        return None


# ── Padrões de detecção (regex) ─────────────────────────────────────────────
PATTERN_DATA: Final[str] = r"^\\d{2}/\\d{2}/\\d{4}$"
PATTERN_ESFORCO: Final[str] = r"(\\d{1,3})h(\\d{2})m"
PATTERN_CHAMADO: Final[str] = r"(\\d{5,6})(?:-(\\d{1,2}))?-\\s*(?:\\[Web\\])?\\s*(.+)"
PATTERN_CATEGORIA: Final[str] = r"^[A-ZÀ-Ú][\\wÀ-ú\\s&/-]{2,}\\s*-\\s*\\S.*$"

# ── Frases de rodapé/cabeçalho de página (devem ser descartadas) ────────────
FOOTER_PATTERNS: Final[list[str]] = [
    "planilha de atividades",
    "de quinta-feira", "de sexta-feira", "de sábado", "de domingo",
    "de segunda-feira", "de terça-feira", "de quarta-feira",
    "página ", "impresso ",
    "total geral",
]

# ── Placeholders do template ────────────────────────────────────────────────
PLACEHOLDER_PATTERNS: Final[list[str]] = [
    "descrever qual foi a solução final",
    "descreva a informação que deseja enviar",
    "descrever quais configurações",
    "descrever detalhes da reunião",
    "descrever testes efetuados",
]

# ── Cabeçalho da tabela ─────────────────────────────────────────────────────
TABLE_HEADER: Final[str] = "Data Descrição Categoria Esforço total"
'''

MODELS_PY = '''\
"""Modelos Pydantic para validação e estruturação dos dados extraídos."""

from __future__ import annotations

import re
from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from .enums import TipoRegistro


class Esforco(BaseModel):
    """Esforço com conversão automática para minutos."""
    texto: str = Field(..., description="Texto original (ex: '1h30m')")
    minutos: int = Field(0, ge=0, description="Duração total em minutos")

    @field_validator("texto")
    @classmethod
    def validar_formato(cls, v: str) -> str:
        if not re.match(r"^\\d{1,3}h\\d{2}m$", v):
            raise ValueError(f"Formato de esforço inválido: {v}")
        return v

    @model_validator(mode="after")
    def calcular_minutos(self) -> "Esforco":
        match = re.match(r"(\\d{1,3})h(\\d{2})m", self.texto)
        if match:
            self.minutos = int(match.group(1)) * 60 + int(match.group(2))
        return self


class Chamado(BaseModel):
    """Número do chamado, sub-tarefa e serviço."""
    numero: str = Field(..., description="Número do chamado (ex: '59646')")
    numero_tarefa: Optional[str] = Field(None, description="Sub-tarefa (ex: '5' em 59744-5-)")
    servico: Optional[str] = Field(None, description="Serviço (ex: 'Rede')")
    eh_web: bool = Field(False, description="Indica se é chamado [Web]")

    @field_validator("numero")
    @classmethod
    def validar_numero(cls, v: str) -> str:
        if not v.isdigit() or len(v) < 5:
            raise ValueError(f"Número de chamado inválido: {v}")
        return v


class Atividade(BaseModel):
    """Registro completo de uma atividade."""
    competencia: str = Field(..., description="YYYY-MM")
    responsavel: str = Field(..., min_length=3)
    data: date
    chamado: Chamado
    categoria: Optional[str] = None
    tipo_registro: Optional[TipoRegistro] = None
    descricao: str = ""
    esforco: Esforco

    @property
    def identificador(self) -> str:
        if self.chamado.numero_tarefa:
            return f"{self.chamado.numero}-{self.chamado.numero_tarefa}"
        return self.chamado.numero

    def to_flat_dict(self) -> dict:
        """Dicionário achatado — ideal para Power BI / pandas / CSV."""
        return {
            "competencia": self.competencia,
            "responsavel": self.responsavel,
            "data": self.data.isoformat(),
            "numero_chamado": self.chamado.numero,
            "numero_tarefa": self.chamado.numero_tarefa or "",
            "servico": self.chamado.servico or "",
            "eh_web": "Sim" if self.chamado.eh_web else "Não",
            "categoria": self.categoria or "",
            "tipo_registro": self.tipo_registro.value if self.tipo_registro else "",
            "descricao": self.descricao,
            "esforco": self.esforco.texto,
            "esforco_minutos": self.esforco.minutos,
        }


class RelatorioAtividades(BaseModel):
    """Relatório consolidado com metadados."""
    periodo_inicio: Optional[date] = None
    periodo_fim: Optional[date] = None
    competencia: str = ""
    atividades: list[Atividade] = Field(default_factory=list)

    @property
    def total_atividades(self) -> int:
        return len(self.atividades)

    @property
    def total_minutos(self) -> int:
        return sum(a.esforco.minutos for a in self.atividades)

    @property
    def total_horas(self) -> float:
        return round(self.total_minutos / 60, 2)

    @property
    def responsaveis(self) -> list[str]:
        return sorted({a.responsavel for a in self.atividades})

    @property
    def categorias(self) -> list[str]:
        return sorted({a.categoria for a in self.atividades if a.categoria})

    def resumo_por_responsavel(self) -> list[dict]:
        resumo: dict[str, dict] = {}
        for a in self.atividades:
            r = resumo.setdefault(a.responsavel, {
                "responsavel": a.responsavel,
                "total_atividades": 0,
                "total_minutos": 0,
            })
            r["total_atividades"] += 1
            r["total_minutos"] += a.esforco.minutos
        for r in resumo.values():
            r["total_horas"] = round(r["total_minutos"] / 60, 2)
        return sorted(resumo.values(), key=lambda x: -x["total_minutos"])
'''

PDF_READER_PY = '''\
"""Leitura do PDF com pdfplumber, normalizando linhas com coordenadas."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import pdfplumber


@dataclass(frozen=True)
class TextLine:
    """Linha de texto reconstruída a partir das palavras da página."""
    text: str
    page: int
    top: float
    x0: float


class PDFReader:
    """Extrai e normaliza o texto do PDF de atividades.

    Estratégia:
      1. Usa extract_words() para obter palavras com coordenadas.
      2. Agrupa palavras por linha (tolerância vertical de 3pt).
      3. Reconstrói cada linha ordenando por x0.
    """

    LINE_TOLERANCE = 3.0

    def __init__(self, pdf_path: str | Path):
        self.pdf_path = Path(pdf_path)
        if not self.pdf_path.exists():
            raise FileNotFoundError(f"PDF não encontrado: {self.pdf_path}")

    def read_lines(self) -> list[TextLine]:
        lines: list[TextLine] = []
        with pdfplumber.open(self.pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):
                lines.extend(self._extract_page_lines(page, page_num))
        return lines

    def _extract_page_lines(self, page: pdfplumber.page.Page, page_num: int) -> Iterator[TextLine]:
        words = page.extract_words(use_text_flow=False, keep_blank_chars=False)
        if not words:
            return

        groups: dict[float, list[dict]] = {}
        for w in words:
            top = round(w["top"], 1)
            key = None
            for g_top in groups:
                if abs(g_top - top) <= self.LINE_TOLERANCE:
                    key = g_top
                    break
            if key is None:
                groups[top] = [w]
            else:
                groups[key].append(w)

        for top in sorted(groups):
            row_words = sorted(groups[top], key=lambda w: w["x0"])
            text = " ".join(w["text"] for w in row_words).strip()
            if text:
                yield TextLine(
                    text=text,
                    page=page_num,
                    top=top,
                    x0=min(w["x0"] for w in row_words),
                )

    def extract_raw_text(self) -> str:
        """Extração simples (para debugging)."""
        with pdfplumber.open(self.pdf_path) as pdf:
            return "\\n".join(page.extract_text() or "" for page in pdf.pages)
'''

ACTIVITY_PARSER_PY = '''\
"""Parser principal com máquina de estados (State Machine)."""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from .enums import (
    ParserState, TipoRegistro, TABLE_HEADER,
    PATTERN_DATA, PATTERN_ESFORCO, PATTERN_CHAMADO, PATTERN_CATEGORIA,
    FOOTER_PATTERNS, PLACEHOLDER_PATTERNS,
)
from .models import Atividade, Chamado, Esforco, RelatorioAtividades
from .pdf_reader import PDFReader, TextLine


class ActivityParser:
    """Parser resiliente a pequenas variações de layout."""

    def __init__(self, pdf_path: str | Path):
        self.reader = PDFReader(pdf_path)
        self.state = ParserState.IDLE
        self.atividades: list[Atividade] = []
        self.competencia: str = ""

        self.current_responsavel: Optional[str] = None
        self.current_data: Optional[date] = None
        self.current_chamado: Optional[Chamado] = None
        self.current_categoria: Optional[str] = None
        self.current_esforco: Optional[str] = None
        self.current_tipo: Optional[TipoRegistro] = None
        self.current_descricao: list[str] = []

    def parse(self) -> RelatorioAtividades:
        self._reset()
        lines = self.reader.read_lines()

        for line in lines:
            self._process_line(line.text)

        self._flush_activity()

        datas = [a.data for a in self.atividades if a.data]
        competencia = self.competencia
        if not competencia and datas:
            competencia = min(datas).strftime("%Y-%m")

        return RelatorioAtividades(
            periodo_inicio=min(datas) if datas else None,
            periodo_fim=max(datas) if datas else None,
            competencia=competencia,
            atividades=self.atividades,
        )

    def _process_line(self, raw: str) -> None:
        line = raw.strip()
        if not line:
            return

        if self._is_footer(line):
            return

        if self._is_total_line(line):
            return

        if TABLE_HEADER.lower() in line.lower():
            self.state = ParserState.PARSING_TABLE
            return

        first_token = line.split(maxsplit=1)[0] if line.split() else ""
        if re.match(PATTERN_DATA, first_token):
            self._flush_activity()
            self._parse_activity_line(line)
            return

        if self.state == ParserState.IDLE and self._is_responsible_name(line):
            self.current_responsavel = line
            return

        if self.state in (ParserState.PARSING_ACTIVITY, ParserState.PARSING_DESCRIPTION):
            self._parse_remaining_fields(line)

    @staticmethod
    def _is_footer(line: str) -> bool:
        low = line.lower()
        return any(p in low for p in FOOTER_PATTERNS)

    @staticmethod
    def _is_total_line(line: str) -> bool:
        return bool(re.search(r"total\\s*(geral)?\\s*:?\\s*$", line, re.IGNORECASE))

    @staticmethod
    def _is_responsible_name(line: str) -> bool:
        if re.match(PATTERN_DATA, line.split()[0] if line.split() else ""):
            return False
        if any(ch.isdigit() for ch in line):
            return False
        if len(line) > 60 or len(line) < 5:
            return False
        words = line.split()
        if not (2 <= len(words) <= 5):
            return False
        return all(w[0].isupper() for w in words if w)

    def _parse_activity_line(self, line: str) -> None:
        parts = line.split(maxsplit=1)
        self.current_data = self._parse_date(parts[0])
        resto = parts[1] if len(parts) > 1 else ""

        m_eff = re.search(PATTERN_ESFORCO, resto)
        if m_eff:
            self.current_esforco = m_eff.group(0)
            resto = resto.replace(m_eff.group(0), " ").strip()

        m_ch = re.search(PATTERN_CHAMADO, resto)
        if m_ch:
            numero, tarefa, servico = m_ch.group(1), m_ch.group(2), m_ch.group(3)
            self.current_chamado = Chamado(
                numero=numero,
                numero_tarefa=tarefa,
                servico=servico.replace("[Web]", "").strip() or None,
                eh_web="[Web]" in resto,
            )
            resto = (resto[:m_ch.start()] + " " + resto[m_ch.end():]).strip()

        m_cat = re.match(PATTERN_CATEGORIA, resto)
        if m_cat:
            self.current_categoria = resto
            resto = ""

        tipo = TipoRegistro.from_text(resto)
        if tipo:
            self.current_tipo = tipo
            self.state = ParserState.PARSING_DESCRIPTION
        else:
            self.state = ParserState.PARSING_ACTIVITY

    def _parse_remaining_fields(self, line: str) -> None:
        if not self.current_esforco and re.match(PATTERN_ESFORCO, line):
            self.current_esforco = line.strip()
            return

        if not self.current_categoria and re.match(PATTERN_CATEGORIA, line):
            self.current_categoria = line
            return

        if not self.current_tipo:
            tipo = TipoRegistro.from_text(line)
            if tipo:
                self.current_tipo = tipo
                self.state = ParserState.PARSING_DESCRIPTION
                return

        if not self._is_placeholder(line):
            self.current_descricao.append(line)

    @staticmethod
    def _is_placeholder(text: str) -> bool:
        low = text.lower()
        return any(p in low for p in PLACEHOLDER_PATTERNS)

    def _flush_activity(self) -> None:
        if not (self.current_responsavel and self.current_data and self.current_chamado):
            self._clear_activity()
            return

        descricao = " ".join(self.current_descricao).strip()

        try:
            atividade = Atividade(
                competencia=self.competencia or self.current_data.strftime("%Y-%m"),
                responsavel=self.current_responsavel,
                data=self.current_data,
                chamado=self.current_chamado,
                categoria=self.current_categoria,
                tipo_registro=self.current_tipo,
                descricao=descricao,
                esforco=Esforco(texto=self.current_esforco or "0h00m"),
            )
            self.atividades.append(atividade)
        except Exception as e:
            print(f"[WARN] Atividade descartada: {e}")

        self._clear_activity()

    def _clear_activity(self) -> None:
        self.current_data = None
        self.current_chamado = None
        self.current_categoria = None
        self.current_esforco = None
        self.current_tipo = None
        self.current_descricao = []
        self.state = ParserState.PARSING_TABLE

    def _reset(self) -> None:
        self.state = ParserState.IDLE
        self.atividades = []
        self.current_responsavel = None
        self._clear_activity()

    @staticmethod
    def _parse_date(date_str: str) -> date:
        return datetime.strptime(date_str, "%d/%m/%Y").date()
'''

EXPORTER_PY = '''\
"""Exportação para JSON (Power BI) e CSV."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .models import RelatorioAtividades


class Exporter:
    """Exporta relatórios para múltiplos formatos."""

    @staticmethod
    def to_json(relatorio: RelatorioAtividades, output_path: str | Path) -> Path:
        output_path = Path(output_path)
        payload = {
            "meta": {
                "competencia": relatorio.competencia,
                "periodo_inicio": relatorio.periodo_inicio.isoformat() if relatorio.periodo_inicio else None,
                "periodo_fim": relatorio.periodo_fim.isoformat() if relatorio.periodo_fim else None,
                "total_atividades": relatorio.total_atividades,
                "total_horas": relatorio.total_horas,
                "total_minutos": relatorio.total_minutos,
                "responsaveis": relatorio.responsaveis,
                "categorias": relatorio.categorias,
            },
            "resumo_por_responsavel": relatorio.resumo_por_responsavel(),
            "atividades": [a.to_flat_dict() for a in relatorio.atividades],
        }
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return output_path

    @staticmethod
    def to_csv(relatorio: RelatorioAtividades, output_path: str | Path) -> Path:
        output_path = Path(output_path)
        rows = [a.to_flat_dict() for a in relatorio.atividades]
        if not rows:
            output_path.write_text("", encoding="utf-8-sig")
            return output_path

        with output_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
        return output_path

    @staticmethod
    def to_list(relatorio: RelatorioAtividades) -> list[dict[str, Any]]:
        return [a.to_flat_dict() for a in relatorio.atividades]
'''

INIT_PY = '''\
"""Parser de relatórios de atividades de TI (PDF → JSON/CSV)."""

from .activity_parser import ActivityParser
from .enums import ParserState, TipoRegistro
from .exporter import Exporter
from .models import Atividade, Chamado, Esforco, RelatorioAtividades
from .pdf_reader import PDFReader

__all__ = [
    "ActivityParser",
    "PDFReader",
    "Exporter",
    "Atividade",
    "Chamado",
    "Esforco",
    "RelatorioAtividades",
    "ParserState",
    "TipoRegistro",
]
'''

TEMPLATE_HTML = '''\
{% extends "base.html" %}

{% block title %}Relatórios de Atividades{% endblock %}
{% block page_title %}Relatórios de Atividades{% endblock %}
{% block page_subtitle %}Importação de PDF da equipe de TI{% endblock %}
{% block breadcrumb_active %}Atividades{% endblock %}

{% block content %}
<div class="container-fluid" x-data="gerenciarAtividades()">
    <div class="row mb-4 align-items-center">
        <div class="col-md-8">
            <h2 class="mb-0">
                <i class="fas fa-file-import me-2 text-primary"></i>Relatórios de Atividades
            </h2>
            <p class="text-muted mb-0">Faça upload da Planilha de Atividades (PDF) e exporte JSON para Power BI</p>
        </div>
        <div class="col-md-4 text-end">
            <button class="btn btn-outline-danger" @click="limparTudo()" x-show="atividades.length > 0">
                <i class="fas fa-trash me-2"></i>Limpar Tudo
            </button>
        </div>
    </div>

    <div class="alert alert-info">
        <i class="fas fa-info-circle me-2"></i>
        <strong>Como funciona:</strong> Faça upload do PDF gerado pelo sistema de chamados.
        O parser extrai todas as atividades (todos os responsáveis) e gera um JSON pronto para
        importar no <strong>Power BI</strong>. Os dados <strong>não</strong> são salvos no banco.
    </div>

    <!-- Upload -->
    <div class="card mb-4" x-show="atividades.length === 0">
        <div class="card-body text-center py-5">
            <div
                class="border rounded p-5"
                :class="{\'border-primary bg-light\': arrastando}"
                style="border-style: dashed; cursor: pointer;"
                @dragover.prevent="arrastando = true"
                @dragleave.prevent="arrastando = false"
                @drop.prevent="handleDrop($event)"
                @click="$refs.fileInput.click()"
            >
                <i class="fas fa-cloud-upload-alt fa-3x text-primary mb-3"></i>
                <h5>Arraste o PDF aqui ou clique para selecionar</h5>
                <p class="text-muted mb-0">Formato aceito: <strong>.pdf</strong> (Planilha de Atividades)</p>
                <input type="file" class="d-none" accept=".pdf" x-ref="fileInput" @change="handleFile($event)">
            </div>
            <div x-show="processando" class="mt-4">
                <div class="spinner-border text-primary" role="status"></div>
                <p class="mt-2 text-muted">Processando PDF... isso pode levar alguns segundos.</p>
            </div>
        </div>
    </div>

    <!-- Resultados -->
    <template x-if="atividades.length > 0">
        <div>
            <!-- KPIs -->
            <div class="row g-3 mb-4">
                <div class="col-6 col-md-3">
                    <div class="card border-0 shadow-sm">
                        <div class="card-body text-center">
                            <i class="fas fa-list fa-2x text-primary mb-2"></i>
                            <div class="fs-4 fw-bold" x-text="meta.total_atividades"></div>
                            <div class="text-muted small">Atividades</div>
                        </div>
                    </div>
                </div>
                <div class="col-6 col-md-3">
                    <div class="card border-0 shadow-sm">
                        <div class="card-body text-center">
                            <i class="fas fa-clock fa-2x text-success mb-2"></i>
                            <div class="fs-4 fw-bold" x-text="meta.total_horas + \'h\'"></div>
                            <div class="text-muted small">Horas totais</div>
                        </div>
                    </div>
                </div>
                <div class="col-6 col-md-3">
                    <div class="card border-0 shadow-sm">
                        <div class="card-body text-center">
                            <i class="fas fa-user-tie fa-2x text-info mb-2"></i>
                            <div class="fs-4 fw-bold" x-text="meta.responsaveis.length"></div>
                            <div class="text-muted small">Responsáveis</div>
                        </div>
                    </div>
                </div>
                <div class="col-6 col-md-3">
                    <div class="card border-0 shadow-sm">
                        <div class="card-body text-center">
                            <i class="fas fa-tags fa-2x text-warning mb-2"></i>
                            <div class="fs-4 fw-bold" x-text="meta.categorias.length"></div>
                            <div class="text-muted small">Categorias</div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Download -->
            <div class="card mb-4">
                <div class="card-body d-flex flex-wrap gap-2 align-items-center">
                    <h6 class="mb-0 me-3"><i class="fas fa-download me-2"></i>Exportar:</h6>
                    <button class="btn btn-primary" @click="baixarJSON()">
                        <i class="fas fa-file-code me-2"></i>JSON (Power BI)
                    </button>
                    <button class="btn btn-success" @click="baixarCSV()">
                        <i class="fas fa-file-csv me-2"></i>CSV (Excel)
                    </button>
                    <span class="text-muted small ms-auto" x-show="meta.periodo_inicio">
                        Período: <span x-text="meta.periodo_inicio"></span> a <span x-text="meta.periodo_fim"></span>
                    </span>
                </div>
            </div>

            <!-- Filtros -->
            <div class="card mb-3">
                <div class="card-body">
                    <div class="row g-3">
                        <div class="col-md-3">
                            <select class="form-select" x-model="filtroResponsavel" @change="aplicarFiltros()">
                                <option value="">Todos os Responsáveis</option>
                                <template x-for="r in meta.responsaveis" :key="r">
                                    <option :value="r" x-text="r"></option>
                                </template>
                            </select>
                        </div>
                        <div class="col-md-3">
                            <select class="form-select" x-model="filtroCategoria" @change="aplicarFiltros()">
                                <option value="">Todas as Categorias</option>
                                <template x-for="c in meta.categorias" :key="c">
                                    <option :value="c" x-text="c"></option>
                                </template>
                            </select>
                        </div>
                        <div class="col-md-4">
                            <input type="text" class="form-control" placeholder="Buscar chamado, serviço ou descrição..."
                                   x-model="busca" @input="aplicarFiltros()">
                        </div>
                        <div class="col-md-2">
                            <button class="btn btn-outline-secondary w-100" @click="limparFiltros()">
                                <i class="fas fa-xmark me-1"></i>Limpar
                            </button>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Resumo por responsável -->
            <div class="card mb-4">
                <div class="card-header bg-white">
                    <h6 class="mb-0"><i class="fas fa-chart-bar text-primary me-2"></i>Resumo por Responsável</h6>
                </div>
                <div class="card-body p-0">
                    <div class="table-responsive">
                        <table class="table table-hover mb-0">
                            <thead class="table-light">
                                <tr><th class="ps-3">Responsável</th><th>Atividades</th><th>Horas</th></tr>
                            </thead>
                            <tbody>
                                <template x-for="r in resumoResponsavel" :key="r.responsavel">
                                    <tr>
                                        <td class="ps-3 fw-bold" x-text="r.responsavel"></td>
                                        <td><span class="badge bg-primary" x-text="r.total_atividades"></span></td>
                                        <td><span class="badge bg-success" x-text="r.total_horas + \'h\'"></span></td>
                                    </tr>
                                </template>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>

            <!-- Tabela -->
            <div class="card">
                <div class="card-header bg-white d-flex justify-content-between align-items-center">
                    <h6 class="mb-0"><i class="fas fa-list text-info me-2"></i>Atividades Detalhadas</h6>
                    <span class="badge bg-info" x-text="atividadesFiltradas.length + \' de \' + atividades.length"></span>
                </div>
                <div class="card-body p-0">
                    <div class="table-responsive" style="max-height: 500px; overflow-y: auto;">
                        <table class="table table-hover table-sm align-middle mb-0">
                            <thead class="table-light sticky-top">
                                <tr>
                                    <th class="ps-3">Data</th>
                                    <th>Responsável</th>
                                    <th>Chamado</th>
                                    <th>Serviço</th>
                                    <th>Categoria</th>
                                    <th>Tipo</th>
                                    <th>Esforço</th>
                                    <th>Descrição</th>
                                </tr>
                            </thead>
                            <tbody>
                                <template x-for="(a, i) in atividadesFiltradas.slice(0, 200)" :key="i">
                                    <tr>
                                        <td class="ps-3 small" x-text="a.data"></td>
                                        <td class="small" x-text="a.responsavel"></td>
                                        <td>
                                            <span class="badge bg-dark" x-text="a.numero_chamado"></span>
                                            <span x-show="a.numero_tarefa" x-text="\'-\' + a.numero_tarefa"></span>
                                            <span x-show="a.eh_web === \'Sim\'" class="badge bg-info ms-1">Web</span>
                                        </td>
                                        <td class="small" x-text="a.servico || \'-\'"></td>
                                        <td class="small" x-text="a.categoria || \'-\'"></td>
                                        <td><span class="badge bg-secondary small" x-text="a.tipo_registro || \'-\'"></span></td>
                                        <td><span class="badge bg-success" x-text="a.esforco"></span></td>
                                        <td class="small" style="max-width: 250px;"
                                            x-text="a.descricao.length > 80 ? a.descricao.substring(0, 80) + \'...\' : a.descricao"></td>
                                    </tr>
                                </template>
                            </tbody>
                        </table>
                    </div>
                    <div class="card-footer bg-light text-muted small" x-show="atividadesFiltradas.length > 200">
                        Mostrando as primeiras 200 linhas. Use os filtros ou exporte o JSON completo.
                    </div>
                </div>
            </div>
        </div>
    </template>
</div>

<script>
function gerenciarAtividades() {
    return {
        processando: false,
        arrastando: false,
        fileId: null,
        meta: { total_atividades: 0, total_horas: 0, responsaveis: [], categorias: [], periodo_inicio: null, periodo_fim: null },
        resumoResponsavel: [],
        atividades: [],
        atividadesFiltradas: [],
        filtroResponsavel: \'\',
        filtroCategoria: \'\',
        busca: \'\',

        handleDrop(event) {
            this.arrastando = false;
            const file = event.dataTransfer.files[0];
            if (file) this.uploadFile(file);
        },

        handleFile(event) {
            const file = event.target.files[0];
            if (file) this.uploadFile(file);
        },

        async uploadFile(file) {
            if (!file.name.toLowerCase().endsWith(\'.pdf\')) {
                Swal.fire(\'Erro\', \'Apenas arquivos PDF são permitidos\', \'error\');
                return;
            }

            this.processando = true;
            const formData = new FormData();
            formData.append(\'file\', file);

            try {
                const response = await fetch(\'/api/atividades/processar\', {
                    method: \'POST\',
                    body: formData
                });
                const data = await response.json();

                if (data.sucesso) {
                    this.fileId = data.file_id;
                    this.meta = data.meta;
                    this.resumoResponsavel = data.resumo_por_responsavel;
                    this.atividades = data.atividades;
                    this.atividadesFiltradas = data.atividades;
                    Toast.fire({ icon: \'success\', title: `${data.meta.total_atividades} atividades extraídas!` });
                } else {
                    Swal.fire(\'Erro\', data.erro || \'Falha ao processar o PDF\', \'error\');
                }
            } catch (error) {
                console.error(\'Erro:\', error);
                Swal.fire(\'Erro\', \'Falha na comunicação com o servidor\', \'error\');
            } finally {
                this.processando = false;
            }
        },

        aplicarFiltros() {
            this.atividadesFiltradas = this.atividades.filter(a => {
                const matchResp = !this.filtroResponsavel || a.responsavel === this.filtroResponsavel;
                const matchCat = !this.filtroCategoria || a.categoria === this.filtroCategoria;
                const busca = this.busca.toLowerCase();
                const matchBusca = !busca ||
                    (a.numero_chamado && a.numero_chamado.includes(busca)) ||
                    (a.servico && a.servico.toLowerCase().includes(busca)) ||
                    (a.categoria && a.categoria.toLowerCase().includes(busca)) ||
                    (a.descricao && a.descricao.toLowerCase().includes(busca));
                return matchResp && matchCat && matchBusca;
            });
        },

        limparFiltros() {
            this.filtroResponsavel = \'\';
            this.filtroCategoria = \'\';
            this.busca = \'\';
            this.atividadesFiltradas = this.atividades;
        },

        baixarJSON() {
            if (!this.fileId) return;
            window.location.href = `/api/atividades/download/${this.fileId}`;
        },

        baixarCSV() {
            const headers = Object.keys(this.atividades[0] || {});
            if (headers.length === 0) return;

            let csv = headers.join(\';\') + \'\\n\';
            this.atividadesFiltradas.forEach(a => {
                csv += headers.map(h => `"${String(a[h] ?? \'\').replace(/"/g, \'""\')}"`).join(\';\') + \'\\n\';
            });

            const blob = new Blob([\'\\ufeff\' + csv], { type: \'text/csv;charset=utf-8;\' });
            const link = document.createElement(\'a\');
            link.href = URL.createObjectURL(blob);
            link.download = `atividades_ti_${this.meta.competencia}.csv`;
            link.click();
        },

        limparTudo() {
            Swal.fire({
                title: \'Limpar tudo?\',
                text: \'Os dados processados serão descartados.\',
                icon: \'warning\',
                showCancelButton: true,
                confirmButtonText: \'Sim, limpar\',
                cancelButtonText: \'Cancelar\'
            }).then(async (result) => {
                if (result.isConfirmed) {
                    this.atividades = [];
                    this.atividadesFiltradas = [];
                    this.fileId = null;
                    await fetch(\'/api/atividades/limpar\', { method: \'POST\' });
                }
            });
        }
    }
}
</script>
{% endblock %}
'''

# ============================================================================
# FUNÇÕES AUXILIARES
# ============================================================================

def write_file(path: Path, content: str) -> None:
    """Escreve conteúdo em um arquivo, criando diretórios se necessário."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"  ✅ {path.relative_to(BASE_DIR)}")


def append_to_routes() -> None:
    """Adiciona as rotas de atividades ao routes.py."""
    routes_file = SRC_DIR / "routes.py"
    if not routes_file.exists():
        print(f"  ⚠️  {routes_file.relative_to(BASE_DIR)} não encontrado — pule")
        return

    content = routes_file.read_text(encoding="utf-8")

    # Verifica se já existe
    if "/atividades/processar" in content:
        print(f"  ⏭️  Rotas de atividades já existem em routes.py")
        return

    # Adiciona import no topo
    import_block = """
# Parser de atividades
from parsers import ActivityParser, Exporter
import os
import uuid
"""
    if "from parsers import ActivityParser" not in content:
        content = content.replace(
            "api_bp = Blueprint('api', __name__)",
            import_block.strip() + "\n\napi_bp = Blueprint('api', __name__)",
        )

    # Adiciona seção 15 no final
    secao_15 = """

# ============================================================================
# 15. ATIVIDADES DE TI (parser de PDF - standalone)
# ============================================================================

UPLOAD_DIR_ATIVIDADES = os.path.join(os.path.dirname(__file__), 'uploads', 'atividades')
os.makedirs(UPLOAD_DIR_ATIVIDADES, exist_ok=True)


@api_bp.route('/atividades/processar', methods=['POST'])
def processar_atividades():
    if 'file' not in request.files:
        return jsonify({"sucesso": False, "erro": "Nenhum arquivo enviado"}), 400

    arquivo = request.files['file']
    if not arquivo.filename or not arquivo.filename.lower().endswith('.pdf'):
        return jsonify({"sucesso": False, "erro": "Apenas arquivos PDF são permitidos"}), 400

    file_id = uuid.uuid4().hex[:12]
    temp_path = os.path.join(UPLOAD_DIR_ATIVIDADES, f"{file_id}.pdf")
    json_path = os.path.join(UPLOAD_DIR_ATIVIDADES, f"{file_id}.json")

    try:
        arquivo.save(temp_path)

        parser = ActivityParser(temp_path)
        relatorio = parser.parse()

        if relatorio.total_atividades == 0:
            return jsonify({
                "sucesso": False,
                "erro": "Nenhuma atividade reconhecida no PDF."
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
    if not file_id.isalnum():
        return jsonify({"erro": "Identificador inválido"}), 400

    json_path = os.path.join(UPLOAD_DIR_ATIVIDADES, f"{file_id}.json")
    if not os.path.exists(json_path):
        return jsonify({"erro": "Arquivo não encontrado ou expirado"}), 404

    return send_file(
        json_path,
        mimetype='application/json',
        as_attachment=True,
        download_name=f"atividades_ti_{file_id}.json"
    )


@api_bp.route('/atividades/limpar', methods=['POST'])
def limpar_atividades():
    try:
        removidos = 0
        for f in os.listdir(UPLOAD_DIR_ATIVIDADES):
            if f.endswith('.json') or f.endswith('.pdf'):
                os.remove(os.path.join(UPLOAD_DIR_ATIVIDADES, f))
                removidos += 1
        return jsonify({"sucesso": True, "removidos": removidos}), 200
    except Exception as e:
        return jsonify({"sucesso": False, "erro": str(e)}), 500
"""

    content += secao_15
    routes_file.write_text(content, encoding="utf-8")
    print(f"  ✅ Rotas de atividades adicionadas a routes.py")


def append_to_web() -> None:
    """Adiciona a rota web ao web.py."""
    web_file = SRC_DIR / "web.py"
    if not web_file.exists():
        print(f"  ⚠️  {web_file.relative_to(BASE_DIR)} não encontrado — pule")
        return

    content = web_file.read_text(encoding="utf-8")

    if "gerenciar_atividades" in content:
        print(f"  ⏭️  Rota web de atividades já existe")
        return

    rota = """

@web_bp.route('/atividades')
@login_required_wrapper
def gerenciar_atividades():
    \"\"\"Página de processamento de relatórios de atividades (PDF → JSON).\"\"\"
    return render_template('gerenciar_atividades.html')
"""
    content += rota
    web_file.write_text(content, encoding="utf-8")
    print(f"  ✅ Rota web adicionada a web.py")


def update_requirements() -> None:
    """Adiciona dependências ao requirements.txt."""
    req_file = BASE_DIR / "requirements.txt"
    if not req_file.exists():
        print(f"  ⚠️  requirements.txt não encontrado — crie manualmente")
        return

    content = req_file.read_text(encoding="utf-8")
    novas_deps = []
    if "pdfplumber" not in content:
        novas_deps.append("pdfplumber>=0.11.0")
    if "pydantic" not in content:
        novas_deps.append("pydantic>=2.7.0")

    if novas_deps:
        content += "\n# Parser de atividades\n" + "\n".join(novas_deps) + "\n"
        req_file.write_text(content, encoding="utf-8")
        print(f"  ✅ Dependências adicionadas: {', '.join(novas_deps)}")
    else:
        print(f"  ⏭️  Dependências já presentes")


# ============================================================================
# EXECUÇÃO PRINCIPAL
# ============================================================================

def main():
    print("=" * 70)
    print("  SETUP: Parser de Relatórios de Atividades")
    print("=" * 70)

    print("\n📁 Criando diretórios...")
    PARSERS_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"  ✅ {PARSERS_DIR.relative_to(BASE_DIR)}")
    print(f"  ✅ {UPLOADS_DIR.relative_to(BASE_DIR)}")

    print("\n📝 Criando arquivos do parser...")
    write_file(PARSERS_DIR / "__init__.py", INIT_PY)
    write_file(PARSERS_DIR / "enums.py", ENUMS_PY)
    write_file(PARSERS_DIR / "models.py", MODELS_PY)
    write_file(PARSERS_DIR / "pdf_reader.py", PDF_READER_PY)
    write_file(PARSERS_DIR / "activity_parser.py", ACTIVITY_PARSER_PY)
    write_file(PARSERS_DIR / "exporter.py", EXPORTER_PY)

    print("\n🌐 Criando template HTML...")
    write_file(TEMPLATES_DIR / "gerenciar_atividades.html", TEMPLATE_HTML)

    print("\n🔗 Integrando rotas...")
    append_to_routes()
    append_to_web()

    print("\n📦 Atualizando dependências...")
    update_requirements()

    print("\n" + "=" * 70)
    print("  ✅ INSTALAÇÃO CONCLUÍDA!")
    print("=" * 70)
    print("\n📋 Próximos passos:")
    print("  1. Instale as dependências:")
    print("     pip install pdfplumber pydantic")
    print("\n  2. Reinicie o servidor Flask:")
    print("     python src/app.py")
    print("\n  3. Acesse a nova página:")
    print("     http://localhost:5000/atividades")
    print("\n  4. Adicione o item no menu lateral (base.html):")
    print('     <a href="/atividades"><i class="fas fa-file-import"></i> Atividades</a>')
    print()


if __name__ == "__main__":
    main()