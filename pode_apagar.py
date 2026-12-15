from pathlib import Path
import pandas as pd
from app import config

def load_dataa(
    path: Path
)-> pd.DataFrame:
    '''load'''
    return pd.read_parquet(path)


def save_data(
    path: Path,
    df: pd.DataFrame
) -> pd.DataFrame:
    '''salva'''
    return df.to_excel(path)


# df_nielsen = load_dataa(config.INPUT_DIR / "dim_produto_nielsen.parquet")
dim_unidade = load_dataa(config.INPUT_DIR / "dim_unidade.parquet")
dim_dpto = load_dataa(config.INPUT_DIR / "dim_departamento.parquet")
f_margem_negativa = load_dataa(config.INPUT_DIR / "fato_margem_negativa.parquet")

# save_data(config.OUTPUT_DIR / "df-nielsen.xlsx", df_nielsen)
save_data(config.OUTPUT_DIR / "dim-unidade.xlsx", dim_unidade)
save_data(config.OUTPUT_DIR / "dim-dpto.xlsx", dim_dpto)
save_data(config.OUTPUT_DIR / "f-margem.xlsx", f_margem_negativa)
