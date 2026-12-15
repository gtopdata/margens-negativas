"""HTML -> PDF com o Chrome/Edge headless e pós-processamento (marcadores, metadados)."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import pymupdf

from app.config import CHROME_CANDIDATOS


def achar_navegador() -> Path:
    for caminho in CHROME_CANDIDATOS:
        if caminho.exists():
            return caminho
    raise FileNotFoundError("Chrome ou Edge não encontrado; ajuste CHROME_CANDIDATOS em app/config.py")


def html_para_pdf(html_path: Path, pdf_path: Path, toc: list[tuple[int, str, int]], titulo: str) -> None:
    navegador = achar_navegador()
    with tempfile.TemporaryDirectory() as perfil, tempfile.TemporaryDirectory() as tmp:
        bruto = Path(tmp) / "bruto.pdf"
        cmd = [
            str(navegador), "--headless=new", "--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage", "--no-pdf-header-footer",
            f"--user-data-dir={perfil}", "--virtual-time-budget=20000",
            f"--print-to-pdf={bruto}", html_path.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True, timeout=300, capture_output=True)
        if not bruto.exists():
            raise RuntimeError("O navegador não gerou o PDF")
        with pymupdf.open(bruto) as doc:
            doc.set_toc([[nivel, t, pg] for nivel, t, pg in toc])
            doc.set_metadata({"title": titulo, "author": "Grupo Top – Comercial", "subject": titulo})
            doc.save(pdf_path, garbage=3, deflate=True)
