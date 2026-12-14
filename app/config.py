'''imports'''
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

PROJECT_ROOT = SCRIPT_DIR.parent

INPUT_DIR = PROJECT_ROOT / "data" / "input"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print(PROJECT_ROOT)

# --- Relatório (PDF) ---
REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"
FONTS_DIR = PROJECT_ROOT / "assets" / "fonts"
ARQUIVO_FATO = INPUT_DIR / "fato_margem_negativa.parquet"
ARQUIVO_DIM_UNIDADE = INPUT_DIR / "dim_unidade.parquet"
# Opcional: dimensão de produtos ('%IdProduto' + coluna com o nome)
ARQUIVO_DIM_PRODUTO = INPUT_DIR / "dim_produto.parquet"
ARQUIVO_NOMES_PDF = REFERENCE_DIR / "nomes_produto_pdf.csv"
CHROME_CANDIDATOS = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]
