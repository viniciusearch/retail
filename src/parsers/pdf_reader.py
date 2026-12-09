"""Leitura do PDF com pdfplumber, com fallback robusto."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pdfplumber


@dataclass(frozen=True)
class TextLine:
    """Linha de texto reconstruída a partir das palavras da página."""
    text: str
    page: int
    top: float
    x0: float


class PDFReader:
    """Extrai texto do PDF usando múltiplas estratégias."""

    LINE_TOLERANCE = 4.0  # Aumentado para lidar com variações de linha

    def __init__(self, pdf_path: str | Path):
        self.pdf_path = Path(pdf_path)
        if not self.pdf_path.exists():
            raise FileNotFoundError(f"PDF não encontrado: {self.pdf_path}")

    def read_lines(self) -> list[TextLine]:
        """Extrai linhas usando coordenadas (método principal)."""
        lines: list[TextLine] = []
        with pdfplumber.open(self.pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):
                lines.extend(self._extract_page_lines(page, page_num))
        return lines

    def _extract_page_lines(self, page, page_num: int):
        """Extrai linhas agrupando palavras por coordenada Y."""
        words = page.extract_words(use_text_flow=True, keep_blank_chars=False, x_tolerance=3, y_tolerance=3)
        if not words:
            # Fallback: extract_text
            text = page.extract_text() or ""
            if text.strip():
                for i, line in enumerate(text.split("\n")):
                    if line.strip():
                        yield TextLine(text=line.strip(), page=page_num, top=float(i * 10), x0=0.0)
            return

        # Agrupa por linha (top)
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

        # Reconstrói linhas ordenadas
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
            return "\n".join(page.extract_text() or "" for page in pdf.pages)