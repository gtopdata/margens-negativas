"""Gera o relatório 'Margem negativa por loja' em PDF a partir dos parquets de data/input."""
from app.config import OUTPUT_DIR
from app.dados import carregar
from app.email_envio import enviar_pdf
from app.pdf import html_para_pdf
from app.relatorio import gerar_html

TITULO = "Margem negativa por loja"


def main() -> None:
    rel = carregar()
    html, toc = gerar_html(rel)
    html_path = OUTPUT_DIR / "Margem_negativa_por_loja.html"
    pdf_path = OUTPUT_DIR / "Margem_negativa_por_loja.pdf"
    html_path.write_text(html, encoding="utf-8")
    html_para_pdf(html_path, pdf_path, toc, TITULO)
    print(f"PDF gerado: {pdf_path} ({toc[-1][2]} páginas)")
    enviar_pdf(pdf_path, TITULO, f"Segue em anexo o relatório \"{TITULO}\".")
    if rel.nomes_ausentes:
        print(f"Atenção: {rel.nomes_ausentes} de {rel.n_produtos} produtos sem nome "
              f"(exibidos como 'Produto <código>'). Coloque data/input/dim_produto.parquet para resolver.")


if __name__ == "__main__":
    main()
