'''imports'''
import os
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

def data_referencia() -> date:
    """Data a que os números se referem: o parquet chega sempre com o dia anterior (D-1)."""
    return date.today() - timedelta(days=1)


SCRIPT_DIR = Path(__file__).resolve().parent

PROJECT_ROOT = SCRIPT_DIR.parent

# Pastas podem ser sobrescritas por variável de ambiente (usado no Docker)
INPUT_DIR = Path(os.getenv("INPUT_DIR", PROJECT_ROOT / "data" / "input"))
# Dimensões e fato podem estar em pastas diferentes; sem variável, usam INPUT_DIR.
DIM_DIR = Path(os.getenv("DIM_DIR", INPUT_DIR))
FATO_DIR = Path(os.getenv("FATO_DIR", INPUT_DIR))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", PROJECT_ROOT / "data" / "output"))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print(PROJECT_ROOT)

# --- Relatório (PDF) ---
FONTS_DIR = PROJECT_ROOT / "assets" / "fonts"
ARQUIVO_FATO = FATO_DIR / "fato_margem_negativa.parquet"
ARQUIVO_DIM_UNIDADE = DIM_DIR / "dim_unidade.parquet"
ARQUIVO_DIM_EMAIL = DIM_DIR / "dim_email_relatorio.parquet"
RELATORIO_EMAIL = "ACOMPANHAMENTO MARGEM"  # valor da coluna RELATORIO que interessa a este projeto
# Opcional: dimensão de produtos ('%IdProduto' + coluna com o nome)
ARQUIVO_DIM_PRODUTO = DIM_DIR / "dim_produto.parquet"
CHROME_CANDIDATOS = [
    Path("/usr/bin/chromium"),
    Path("/usr/bin/chromium-browser"),
    Path("/usr/bin/google-chrome"),
    Path("/usr/bin/google-chrome-stable"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]
