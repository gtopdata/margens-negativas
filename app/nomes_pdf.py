"""Extrai o par código -> nome de produto do PDF modelo.

A base fato não traz o nome do produto (só o código). Enquanto não existir uma
dimensão de produtos, os nomes do PDF de referência cobrem parte dos códigos.
Gera data/reference/nomes_produto_pdf.csv, que o relatório usa como fallback.

Uso: python -m app.nomes_pdf
"""
import csv
import re

import pymupdf

from app.config import INPUT_DIR, REFERENCE_DIR

PDF_MODELO = INPUT_DIR / "Margem_negativa_por_loja.pdf"
CSV_NOMES = REFERENCE_DIR / "nomes_produto_pdf.csv"


def extrair_nomes() -> dict[int, str]:
    """Lê as páginas de loja do PDF (código na coluna x≈29, nome em x≈68)."""
    nomes: dict[int, str] = {}
    with pymupdf.open(PDF_MODELO) as doc:
        for pagina in doc:
            spans = [
                (s["bbox"][0], s["bbox"][1], s["text"])
                for b in pagina.get_text("dict")["blocks"]
                for ln in b.get("lines", [])
                for s in ln["spans"]
            ]
            codigos = [
                (y, int(t)) for x, y, t in spans if x < 35 and re.fullmatch(r"\d{5,7}", t.strip())
            ]
            # Cada linha de nome pertence ao código mais próximo na vertical (nomes de 2 linhas
            # ficam centrados no código: uma linha acima, outra abaixo).
            partes: dict[int, list[tuple[float, str]]] = {}
            for x, y, t in spans:
                if 60 < x < 75 and codigos:
                    y_cod, cod = min(codigos, key=lambda c: abs(c[0] - y))
                    if abs(y_cod - y) <= 8:
                        partes.setdefault(cod, []).append((y, t))
            for cod, linhas in partes.items():
                nome = " ".join(t for _, t in sorted(linhas)).strip()
                if nome:
                    nomes.setdefault(cod, nome)
    return nomes


def main() -> None:
    nomes = extrair_nomes()
    REFERENCE_DIR.mkdir(parents=True, exist_ok=True)
    with open(CSV_NOMES, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["codigo", "nome"])
        for codigo, nome in sorted(nomes.items()):
            w.writerow([codigo, nome])
    print(f"{len(nomes)} nomes gravados em {CSV_NOMES}")


if __name__ == "__main__":
    main()
