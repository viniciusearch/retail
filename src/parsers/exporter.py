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
