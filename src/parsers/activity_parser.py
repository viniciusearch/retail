"""Parser principal com máquina de estados - Versão corrigida para PDF real."""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from .enums import (
    ParserState, TipoRegistro, TABLE_HEADER,
    FOOTER_PATTERNS, PLACEHOLDER_PATTERNS,
)
from .models import Atividade, Chamado, Esforco, RelatorioAtividades
from .pdf_reader import PDFReader


class ActivityParser:
    """Parser resiliente ao formato real da Planilha de Atividades.

    Padrão detectado no PDF:
      - Nome do responsável aparece sozinho em uma linha (2-5 palavras capitalizadas)
      - Após o nome, vem "Data Descrição Categoria Esforço total" (cabeçalho)
      - Linhas de atividade começam com DD/MM/YYYY
      - Bloco termina com "XhYm Total:" seguido de "Planilha de Atividades..."
      - Próximo responsável aparece após o bloco
    """

    # Regex para detectar início de linha de atividade
    RE_DATA_INICIO = re.compile(r"^(\d{2}/\d{2}/\d{4})\s+(.*)$")
    RE_ESFORCO = re.compile(r"(\d{1,3})h(\d{2})m")
    RE_CHAMADO = re.compile(r"(\d{5,6})(?:-(\d{1,2}))?-\s*(?:\[Web\])?\s*(.*)")
    RE_TOTAL = re.compile(r"^\d{1,3}h\d{2}m\s*Total", re.IGNORECASE)
    RE_PERIODO = re.compile(
        r"(\d{1,2}\s+de\s+\w+\s+de\s+\d{4})\s+a\s+(\d{1,2}\s+de\s+\w+\s+de\s+\d{4})",
        re.IGNORECASE,
    )

    def __init__(self, pdf_path: str | Path):
        self.reader = PDFReader(pdf_path)
        self.state = ParserState.IDLE
        self.atividades: list[Atividade] = []
        self.competencia: str = ""
        self.periodo_inicio: Optional[str] = None
        self.periodo_fim: Optional[str] = None

        # Estado da atividade corrente
        self.current_responsavel: Optional[str] = None
        self.current_data: Optional[date] = None
        self.current_chamado: Optional[Chamado] = None
        self.current_categoria: Optional[str] = None
        self.current_esforco: Optional[str] = None
        self.current_tipo: Optional[TipoRegistro] = None
        self.current_descricao: list[str] = []

        # Debug
        self.debug_info: dict = {
            "total_linhas": 0,
            "responsaveis_detectados": [],
            "atividades_por_responsavel": {},
        }

    def parse(self) -> RelatorioAtividades:
        self._reset()
        lines = self.reader.read_lines()
        self.debug_info["total_linhas"] = len(lines)

        for line in lines:
            self._process_line(line.text)

        self._flush_activity()

        datas = [a.data for a in self.atividades if a.data]
        if not self.competencia and datas:
            self.competencia = min(datas).strftime("%Y-%m")

        return RelatorioAtividades(
            periodo_inicio=self._parse_date(self.periodo_inicio) if self.periodo_inicio else (min(datas) if datas else None),
            periodo_fim=self._parse_date(self.periodo_fim) if self.periodo_fim else (max(datas) if datas else None),
            competencia=self.competencia,
            atividades=self.atividades,
        )

    def get_debug_info(self) -> dict:
        return self.debug_info

    def _process_line(self, raw: str) -> None:
        line = raw.strip()
        if not line:
            return

        # 1. Rodapé/cabeçalho de página
        if self._is_footer(line):
            return

        # 2. Linha de total geral (ex: "1020h08 m Total Geral:")
        if "Total Geral" in line:
            return

        # 3. Linha de total por responsável (ex: "156h40m Total:")
        if self.RE_TOTAL.match(line):
            self._flush_activity()
            self.current_responsavel = None  # ✅ Reset para detectar próximo responsável
            return

        # 4. Detecta período do relatório
        m_periodo = self.RE_PERIODO.search(line)
        if m_periodo:
            self.periodo_inicio = m_periodo.group(1)
            self.periodo_fim = m_periodo.group(2)
            year_match = re.search(r"de\s+(\d{4})", line)
            if year_match:
                self.competencia = year_match.group(1)
            return

        # 5. Cabeçalho da tabela
        if TABLE_HEADER.lower() in line.lower():
            self.state = ParserState.PARSING_TABLE
            return

        # 6. Linha de atividade (começa com data)
        m_data = self.RE_DATA_INICIO.match(line)
        if m_data:
            self._flush_activity()
            self._parse_activity_line(m_data.group(1), m_data.group(2))
            return

        # 7. Nome de responsável (aparece entre blocos)
        if self._is_responsible_name(line):
            # ✅ Se já temos um responsável diferente, mantém o novo
            if self.current_responsavel != line:
                self.current_responsavel = line
                if line not in self.debug_info["responsaveis_detectados"]:
                    self.debug_info["responsaveis_detectados"].append(line)
                self.state = ParserState.PARSING_TABLE
            return

        # 8. Estamos dentro de uma atividade → preenche campos restantes
        if self.state in (ParserState.PARSING_ACTIVITY, ParserState.PARSING_DESCRIPTION):
            self._parse_remaining_fields(line)

    def _parse_activity_line(self, data_str: str, resto: str) -> None:
        """Parseia uma linha de atividade com formato variável."""
        self.current_data = self._parse_date(data_str)
        self.state = ParserState.PARSING_ACTIVITY

        # Tenta extrair esforço do resto da linha
        m_eff = self.RE_ESFORCO.search(resto)
        if m_eff:
            self.current_esforco = m_eff.group(0)
            resto = resto[:m_eff.start()] + " " + resto[m_eff.end():]
            resto = resto.strip()

        # Tenta extrair chamado
        m_ch = self.RE_CHAMADO.search(resto)
        if m_ch:
            numero, tarefa, servico = m_ch.group(1), m_ch.group(2), m_ch.group(3)
            self.current_chamado = Chamado(
                numero=numero,
                numero_tarefa=tarefa,
                servico=servico.replace("[Web]", "").strip() or None,
                eh_web="[Web]" in resto,
            )
            resto = resto[:m_ch.start()] + " " + resto[m_ch.end():]
            resto = resto.strip()

        # Tenta extrair categoria (padrão "Xxx - Yyy" ou "Xxx")
        if resto and not self._is_tipo_registro(resto):
            # Procura padrão "Palavra - Palavra" no resto
            m_cat = re.search(r"([A-ZÀ-Ú][\wÀ-ú]+(?:\s+[A-ZÀ-Ú][\wÀ-ú]+)*)\s*-\s*([A-ZÀ-Ú][\wÀ-ú]+(?:\s+[A-ZÀ-Ú][\wÀ-ú]+)*)", resto)
            if m_cat:
                self.current_categoria = m_cat.group(0).strip()
                resto = resto[:m_cat.start()] + " " + resto[m_cat.end():]
                resto = resto.strip()

        # Tenta extrair tipo de registro
        tipo = self._detect_tipo_registro(resto)
        if tipo:
            self.current_tipo = tipo
            self.state = ParserState.PARSING_DESCRIPTION
            resto = resto.replace(tipo.value, "").strip()

        # O que sobrar pode ser parte da descrição ou categoria
        if resto and not self._is_placeholder(resto):
            if not self.current_categoria and len(resto) > 3:
                if not self._is_tipo_registro(resto):
                    self.current_categoria = resto
            elif resto not in ("Descrever qual foi a solução final dada ao usuário, após testes de validação.",
                              "Descreva a informação que deseja enviar ao usuário.",
                              "Descrever quais configurações e como elas foram realizadas",
                              "Descrever detalhes da reunião realizada. Ex: participantes, assuntos abordados, etc.",
                              "Descrever testes efetuados para descobrir origem do problema."):
                self.current_descricao.append(resto)

    def _parse_remaining_fields(self, line: str) -> None:
        """Preenche campos faltantes em linhas seguintes."""
        # Esforço isolado
        if not self.current_esforco:
            m_eff = self.RE_ESFORCO.match(line)
            if m_eff:
                self.current_esforco = m_eff.group(0)
                return

        # Categoria isolada
        if not self.current_categoria:
            m_cat = re.search(r"([A-ZÀ-Ú][\wÀ-ú]+(?:\s+[A-ZÀ-Ú][\wÀ-ú]+)*)\s*-\s*([A-ZÀ-Ú][\wÀ-ú]+(?:\s+[A-ZÀ-Ú][\wÀ-ú]+)*)", line)
            if m_cat:
                cat_text = m_cat.group(0).strip()
                if len(cat_text) >= 2 and not self._is_tipo_registro(cat_text):
                    self.current_categoria = cat_text
                    return

        # Tipo de registro isolado
        if not self.current_tipo:
            tipo = self._detect_tipo_registro(line)
            if tipo:
                self.current_tipo = tipo
                self.state = ParserState.PARSING_DESCRIPTION
                return

        # Descrição (ignora placeholders)
        if not self._is_placeholder(line):
            self.current_descricao.append(line)

    def _detect_tipo_registro(self, text: str) -> Optional[TipoRegistro]:
        """Detecta tipo de registro no texto."""
        tipo = TipoRegistro.from_text(text)
        if tipo:
            return tipo
        for t in TipoRegistro:
            if text.strip().lower().startswith(t.value.lower()):
                return t
        return None

    def _is_tipo_registro(self, text: str) -> bool:
        """Verifica se o texto é um tipo de registro conhecido."""
        return self._detect_tipo_registro(text) is not None

    @staticmethod
    def _is_footer(line: str) -> bool:
        low = line.lower()
        return any(p in low for p in FOOTER_PATTERNS)

    @staticmethod
    def _is_responsible_name(line: str) -> bool:
        """Heurística: 2-5 palavras capitalizadas, sem números, sem data."""
        if re.match(r"^\d{2}/\d{2}/\d{4}", line):
            return False
        if any(ch.isdigit() for ch in line):
            return False
        if len(line) > 60 or len(line) < 5:
            return False
        words = line.split()
        if not (2 <= len(words) <= 5):
            return False
        return all(w[0].isupper() for w in words if w)

    @staticmethod
    def _is_placeholder(text: str) -> bool:
        low = text.lower()
        return any(p in low for p in PLACEHOLDER_PATTERNS)

    def _flush_activity(self) -> None:
        """Finaliza atividade corrente e adiciona à lista."""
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
            
            # Debug: conta atividades por responsável
            if self.current_responsavel not in self.debug_info["atividades_por_responsavel"]:
                self.debug_info["atividades_por_responsavel"][self.current_responsavel] = 0
            self.debug_info["atividades_por_responsavel"][self.current_responsavel] += 1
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
        self.competencia = ""
        self.periodo_inicio = None
        self.periodo_fim = None
        self._clear_activity()
        self.debug_info = {
            "total_linhas": 0,
            "responsaveis_detectados": [],
            "atividades_por_responsavel": {},
        }

    @staticmethod
    def _parse_date(date_str: str) -> date:
        """Parse de DD/MM/YYYY."""
        return datetime.strptime(date_str, "%d/%m/%Y").date()