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
PATTERN_DATA: Final[str] = r"^\d{2}/\d{2}/\d{4}$"
PATTERN_ESFORCO: Final[str] = r"(\d{1,3})h(\d{2})m"
PATTERN_CHAMADO: Final[str] = r"(\d{5,6})(?:-(\d{1,2}))?-\s*(?:\[Web\])?\s*(.+)"
PATTERN_CATEGORIA: Final[str] = r"^[A-ZÀ-Ú][\wÀ-ú\s&/-]{2,}\s*-\s*\S.*$"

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
