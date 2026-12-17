"""Leitura dos parquets e cálculo de todos os números do relatório."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import pandas as pd

from app.config import (
    ARQUIVO_DIM_PRODUTO,
    ARQUIVO_DIM_UNIDADE,
    ARQUIVO_FATO,
)

LIMIAR_MARGEM_VERMELHA = -20.0  # margens <= -20% aparecem em vermelho
FAIXAS = [(1, 1, "1 loja"), (2, 4, "2 a 4 lojas"), (5, 9, "5 a 9 lojas"), (10, 10**6, "10 ou mais lojas")]

# Nomes de loja que a dimensão traz sem acento ou com caixa diferente do relatório.
_AJUSTE_NOME_LOJA = {
    "General Osorio": "General Osório",
    "Escola Agricola": "Escola Agrícola",
    "Tapajos": "Tapajós",
    "Camboriu Rio Pequeno": "Camboriú Rio Pequeno",
    "Marg.Esq.Bnu": "Marg. Esq. Bnu",
    "Marg.Esq.Gaspar": "Marg. Esq. Gaspar",
    "Rio Dos Cedros": "Rio dos Cedros",
    "Br 470": "BR 470",
    "São Francisco Do Sul": "São Francisco do Sul",
}


@dataclass
class Linha:
    """Uma linha da tabela da loja: produto x loja x (oferta | fora de oferta)."""
    codigo: int
    nome: str
    oferta: bool
    unit: float | None
    qtd: float
    venda: float
    margem_pct: float | None
    mc: float
    sellout: float


@dataclass
class Loja:
    codigo: str            # '007'
    id: int                # 7
    nome: str              # 'Bela Vista'
    linhas: list[Linha] = field(default_factory=list)
    venda: float = 0.0
    n_produtos: int = 0
    so_nesta: int = 0
    em_varias: int = 0
    pct_oferta: float = 0.0
    maior_venda: str = ""
    pagina: int = 0


@dataclass
class Produto:
    codigo: int
    nome: str
    lojas: dict[int, str]  # id da loja -> 'oferta' | 'fora' | 'ambos'
    venda: float
    margem_min: float | None
    margem_max: float | None

    @property
    def n_lojas(self) -> int:
        return len(self.lojas)


@dataclass
class Relatorio:
    lojas: list[Loja]
    produtos: dict[int, Produto]
    multi: list[Produto]               # produtos em mais de uma loja (ordem da matriz)
    venda_total: float
    mc_total: float
    n_linhas: int
    n_produtos: int
    n_so_uma: int
    n_varias: int
    pct_oferta: float
    pct_multi: float
    faixas: list[dict]
    insights: list[dict]
    nomes_ausentes: int
    sellout_linhas: int


# ----------------------------------------------------------------- utilitários
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


BANDEIRAS_PERMITIDAS = {"Rede Top", "Preceiro"}


def _col(df: pd.DataFrame, *candidatos: str) -> str:
    """Acha uma coluna ignorando acento/pontuação (o parquet traz 'Cód.', 'Região'...)."""
    import unicodedata
    mapa = {
        re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode().lower()): c
        for c in df.columns
    }
    for cand in candidatos:
        k = re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", cand).encode("ascii", "ignore").decode().lower())
        if k in mapa:
            return mapa[k]
    raise KeyError(f"Coluna não encontrada: {candidatos} em {list(df.columns)}")


def pct_oferta(df: pd.DataFrame) -> float:
    """Parcela (%) do valor vendido que estava marcada como oferta.
    Considera só vendas positivas: estornos/devoluções (venda negativa) reduziriam o total e poderiam
    levar a parcela acima de 100%."""
    pos = df[df["venda"] > 0]
    total = float(pos["venda"].sum())
    return float(pos.loc[pos["oferta"] == 1, "venda"].sum()) / total * 100 if total > 0 else 0.0


def nome_curto(nome: str, limite: int = 24) -> str:
    """Versão enxuta do nome do produto para títulos e para a coluna 'Maior venda'."""
    if re.fullmatch(r"Produto \d+", nome):
        return nome
    ruido = {"kg", "un", "un.", "resfriado", "resfriada", "congelado", "congelada", "lt", "pct",
             "c/", "s/", "sc", "cx", "pt", "embalagem", "economica", "tp1", "tipo", "gf", "und"}
    toks = [
        t for t in nome.split()
        if t.lower() not in ruido and "/" not in t
        and not re.fullmatch(r"\d+([.,]\d+)?(g|gr|kg|ml|l|lt|un|m|cm)?", t, flags=re.I)
    ]
    if len(toks) > 2 and toks[0].lower() == "carne":
        toks = toks[1:]
        if toks and toks[0].lower() == "bovina" and len(toks) > 2:
            toks = toks[1:]
    curto = " ".join(toks[:3]) or nome
    if len(curto) > limite:
        curto = curto[: limite - 1].rstrip() + "…"
    return curto


def _nomes_produto(codigos: list[int]) -> dict[int, str]:
    """Nome por código, vindo da dimensão de produtos; sem ela, 'Produto <código>'."""
    nomes: dict[int, str] = {}
    if ARQUIVO_DIM_PRODUTO.exists():
        dp = pd.read_parquet(ARQUIVO_DIM_PRODUTO)
        c_id = _col(dp, "%IdProduto", "IdProduto", "Código Produto")
        c_nome = next(
            (c for c in dp.columns if _norm(c) in {"produto", "nomeproduto", "descricaoproduto", "descricao"}),
            dp.columns[1],
        )
        nomes.update(dict(zip(dp[c_id].astype(int), dp[c_nome].astype(str))))
    return {c: nomes.get(c, f"Produto {c}") for c in codigos}


def _nome_loja(resumo: str) -> str:
    nome = re.sub(r"^\s*\d+\s*-\s*", "", resumo).strip()
    return _AJUSTE_NOME_LOJA.get(nome, nome)


# ------------------------------------------------------------------ carga
def carregar(lojas: set[str] | None = None) -> Relatorio | None:
    """Monta o relatório. `lojas` restringe às unidades informadas, como códigos de 3 dígitos ('007'); None = todas.
    Devolve None se não sobrar nenhuma linha de margem negativa para esse recorte."""
    fato = pd.read_parquet(ARQUIVO_FATO)
    dim = pd.read_parquet(ARQUIVO_DIM_UNIDADE)

    fato = fato.rename(columns={
        _col(fato, "%IdProduto"): "codigo",
        _col(fato, "%IdUnidade"): "loja",
        _col(fato, "FlagVendaOferta"): "oferta",
        _col(fato, "Margem Contribuição"): "mc",
        _col(fato, "Quantidade Venda"): "qtd",
        _col(fato, "Valor Venda"): "venda",
        _col(fato, "Sellout"): "sellout",
    })
    fato["loja"] = pd.to_numeric(fato["loja"], errors="raise").astype(int)
    fato = (
        fato.groupby(["codigo", "loja", "oferta"], as_index=False)[["mc", "qtd", "venda", "sellout"]].sum()
    )

    c_cod = _col(dim, "Cód. Unidade")
    c_res = _col(dim, "Unidade Resumo")
    dim = dim.assign(_id=pd.to_numeric(dim[c_cod], errors="coerce")).dropna(subset=["_id"])
    dim = dim.drop_duplicates("_id").set_index(dim.drop_duplicates("_id")["_id"].astype(int))
    ausentes = set(fato["loja"].unique()) - set(dim.index)
    if ausentes:
        raise ValueError(f"Lojas do fato sem cadastro na dim_unidade: {sorted(ausentes)}")

    # Mantém apenas as bandeiras Rede Top e Preceiro (exclui CDs / demais)
    c_band = _col(dim, "Bandeira")
    lojas_ok = dim.index[dim[c_band].astype(str).str.strip().isin(BANDEIRAS_PERMITIDAS)]
    fato = fato[fato["loja"].isin(lojas_ok)].copy()
    if lojas is not None:
        fato = fato[fato["loja"].map(lambda x: f"{x:03d}").isin(lojas)].copy()
    if fato.empty:
        return None

    nomes = _nomes_produto(sorted(fato["codigo"].unique().tolist()))
    fato["nome"] = fato["codigo"].map(nomes)
    fato["margem_pct"] = fato.apply(
        lambda r: r["mc"] / r["venda"] * 100 if r["venda"] > 0 else None, axis=1
    )
    fato["unit"] = fato.apply(lambda r: r["venda"] / r["qtd"] if r["qtd"] > 0 else None, axis=1)

    # ---- produtos
    produtos: dict[int, Produto] = {}
    for codigo, g in fato.groupby("codigo"):
        estados: dict[int, str] = {}
        for loja, gl in g.groupby("loja"):
            flags = set(gl["oferta"].astype(int))
            estados[int(loja)] = "ambos" if flags == {0, 1} else ("oferta" if flags == {1} else "fora")
        m = g["margem_pct"].dropna()
        produtos[int(codigo)] = Produto(
            codigo=int(codigo), nome=nomes[int(codigo)], lojas=estados, venda=float(g["venda"].sum()),
            margem_min=float(m.min()) if len(m) else None, margem_max=float(m.max()) if len(m) else None,
        )
    multi = sorted(
        (p for p in produtos.values() if p.n_lojas > 1), key=lambda p: (-p.n_lojas, -p.venda, p.codigo)
    )

    # ---- lojas
    lojas: list[Loja] = []
    for id_loja in sorted(fato["loja"].unique()):
        g = fato[fato["loja"] == id_loja]
        loja = Loja(
            codigo=f"{int(id_loja):03d}", id=int(id_loja), nome=_nome_loja(str(dim.loc[int(id_loja), c_res])),
        )
        por_prod = g.groupby("codigo")["venda"].sum().sort_values(ascending=False, kind="stable")
        ordem = por_prod.index.tolist()
        for codigo in ordem:
            gp = g[g["codigo"] == codigo].sort_values("venda", ascending=False)
            for r in gp.itertuples():
                loja.linhas.append(Linha(
                    codigo=int(codigo), nome=nomes[int(codigo)], oferta=bool(r.oferta),
                    unit=None if pd.isna(r.unit) else float(r.unit), qtd=float(r.qtd), venda=float(r.venda),
                    margem_pct=None if pd.isna(r.margem_pct) else float(r.margem_pct),
                    mc=float(r.mc), sellout=float(r.sellout),
                ))
        loja.venda = float(g["venda"].sum())
        loja.n_produtos = len(ordem)
        loja.so_nesta = sum(1 for c in ordem if produtos[int(c)].n_lojas == 1)
        loja.em_varias = loja.n_produtos - loja.so_nesta
        loja.pct_oferta = pct_oferta(g)
        loja.maior_venda = nome_curto(nomes[int(ordem[0])]) if ordem else "–"
        lojas.append(loja)

    venda_total = float(fato["venda"].sum())
    n_varias = len(multi)
    n_so_uma = len(produtos) - n_varias
    venda_multi = sum(p.venda for p in multi)

    faixas = []
    for lo, hi, rotulo in FAIXAS:
        ps = [p for p in produtos.values() if lo <= p.n_lojas <= hi]
        faixas.append({"rotulo": rotulo, "n": len(ps), "venda": sum(p.venda for p in ps)})

    rel = Relatorio(
        lojas=lojas, produtos=produtos, multi=multi, venda_total=venda_total, mc_total=float(fato["mc"].sum()),
        n_linhas=len(fato), n_produtos=len(produtos), n_so_uma=n_so_uma, n_varias=n_varias,
        pct_oferta=pct_oferta(fato),
        pct_multi=venda_multi / venda_total * 100, faixas=faixas, insights=[],
        nomes_ausentes=sum(1 for c, n in nomes.items() if n.startswith("Produto ")),
        sellout_linhas=int((fato["sellout"] != 0).sum()),
    )
    rel.insights = _insights(fato, rel)
    return rel


# --------------------------------------------------------------- insights
def _mediana(xs: list[float]) -> float:
    xs = sorted(xs)
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def _insights(fato: pd.DataFrame, rel: Relatorio) -> list[dict]:
    """Três pontos de partida para a revisão (oferta, preço, loja), calculados dos dados."""
    codigo_loja = {l.id: l.codigo for l in rel.lojas}
    nome_loja = {l.id: l.nome for l in rel.lojas}
    saida: list[dict] = []

    # OFERTA: produto presente em muitas lojas com um preço dominante e uma loja destoando com margem muito ruim.
    melhor = None
    for p in rel.multi:
        if p.n_lojas < 6:
            break
        g = fato[(fato["codigo"] == p.codigo) & fato["unit"].notna() & (fato["venda"] > 0)]
        if g["loja"].nunique() < 6:
            continue
        precos = g["unit"].round(2)
        moda = precos.mode().iloc[0]
        n_moda = int(g.loc[precos == moda, "loja"].nunique())
        if n_moda < 0.4 * p.n_lojas:
            continue
        fora = g[(precos - moda).abs() > 0.05 * moda].dropna(subset=["margem_pct"])
        if fora.empty:
            continue
        pior = fora.sort_values("margem_pct").iloc[0]
        if pior["margem_pct"] > -30:
            continue
        chave = (-pior["margem_pct"]) * math.log10(p.venda + 10)
        if melhor is None or chave > melhor[0]:
            melhor = (chave, p, moda, n_moda, pior)
    if melhor:
        _, p, moda, n_moda, pior = melhor
        saida.append({
            "tag": "OFERTA", "tipo": "oferta", "produto": p.nome, "codigo": p.codigo,
            "loja": int(pior["loja"]), "texto": (
                f"{n_moda} das {p.n_lojas} lojas registram o preço de {{moda}}. A loja {codigo_loja[int(pior['loja'])]} "
                f"registra {{preco}}, com margem de {{margem}}. Confira a oferta da rede e o preço praticado nessa linha."
            ), "moda": moda, "preco": float(pior["unit"]), "margem": float(pior["margem_pct"]),
            "link": ("Abrir loja", int(pior["loja"])),
        })

    # PREÇO: mesmo código em oferta numa loja e fora de oferta noutra, com a maior distância de margem.
    melhor = None
    for p in rel.multi:
        g = fato[(fato["codigo"] == p.codigo) & fato["unit"].notna() & (fato["venda"] > 20)].dropna(subset=["margem_pct"])
        of, fo = g[g["oferta"] == 1], g[g["oferta"] == 0]
        if of.empty or fo.empty:
            continue
        a = of.sort_values("margem_pct").iloc[0]
        b = fo.sort_values("margem_pct", ascending=False).iloc[0]
        if a["loja"] == b["loja"] or a["margem_pct"] > -20:
            continue
        chave = (b["margem_pct"] - a["margem_pct"]) * math.log10(a["venda"] + 10)
        if melhor is None or chave > melhor[0]:
            melhor = (chave, p, a, b)
    if melhor:
        _, p, a, b = melhor
        saida.append({
            "tag": "PREÇO", "tipo": "preco", "produto": p.nome, "codigo": p.codigo, "loja": None,
            "texto": (
                f"Na loja {codigo_loja[int(a['loja'])]} ({nome_loja[int(a['loja'])]}), o preço em oferta foi de {{p1}}, "
                f"com margem de {{m1}}. Em {nome_loja[int(b['loja'])]}, fora de oferta, foi de {{p2}}, com margem de {{m2}}. "
                f"Confira a condição comercial e o custo em cada loja."
            ), "p1": float(a["unit"]), "m1": float(a["margem_pct"]), "p2": float(b["unit"]), "m2": float(b["margem_pct"]),
            "link": ("Comparar lojas", None),
        })

    # LOJA: código que só aparece numa loja, com a margem percentual mais extrema (em geral venda pequena).
    unicos = {p.codigo for p in rel.produtos.values() if p.n_lojas == 1}
    g = fato[fato["codigo"].isin(unicos) & (fato["venda"] > 0)].dropna(subset=["margem_pct"])
    if not g.empty:
        r = g.sort_values("margem_pct").iloc[0]
        saida.append({
            "tag": "LOJA", "tipo": "loja", "produto": r["nome"], "codigo": int(r["codigo"]), "loja": int(r["loja"]),
            "texto": (
                f"Só {nome_loja[int(r['loja'])]} registra este código. A margem de {{margem}} corresponde a uma venda de "
                f"{{venda}}. Confira a quantidade {{qtd}} e a unidade de medida antes de priorizar o caso pelo percentual."
            ), "margem": float(r["margem_pct"]), "venda": float(r["venda"]), "qtd": float(r["qtd"]),
            "link": ("Abrir loja", int(r["loja"])),
        })
    return saida
