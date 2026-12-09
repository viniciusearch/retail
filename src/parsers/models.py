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
        if not re.match(r"^\d{1,3}h\d{2}m$", v):
            raise ValueError(f"Formato de esforço inválido: {v}")
        return v

    @model_validator(mode="after")
    def calcular_minutos(self) -> "Esforco":
        match = re.match(r"(\d{1,3})h(\d{2})m", self.texto)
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
