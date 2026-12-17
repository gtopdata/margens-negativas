"""Monta o HTML do relatório replicando o PDF modelo (medidas em pt, A4).

Cada página é um bloco de tamanho fixo (A4 retrato; a matriz em A4 paisagem), com os elementos
posicionados nas mesmas coordenadas do modelo. Navegação e cliques usam âncoras internas,
que o Chrome converte em links do PDF.
"""
from __future__ import annotations

import html as _html
import math
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from PIL import ImageFont

from app.config import FONTS_DIR
from app.dados import LIMIAR_MARGEM_VERMELHA, Linha, Loja, Produto, Relatorio, nome_curto

# ---------------------------------------------------------------- paleta (do PDF modelo)
NAVY, TEXTO, MUTED, AZUL = "#0a2550", "#182f4a", "#51677f", "#195ed2"
VERMELHO, TEAL, MARROM, LARANJA = "#ae2940", "#006f78", "#975214", "#d18a23"

PW, PH = 595.28, 841.89          # retrato
LW, LH = 841.89, 595.28          # paisagem
MARG = 25.0
MATRIZ_POR_PAGINA_ALTURA = 436.0  # altura útil do corpo da matriz (pt)
MATRIZ_LINHA, MATRIZ_LINHA2 = 11.9, 18.2
LARGURA_NOME = 168.0             # largura da coluna de produto antes de quebrar linha (pt)

CSS = """
@font-face{font-family:'Lato';font-weight:400;src:url('%(fonts)s/Lato-Regular.ttf')}
@font-face{font-family:'Lato';font-weight:700;src:url('%(fonts)s/Lato-Bold.ttf')}
@font-face{font-family:'Manrope';font-weight:200 800;src:url('%(fonts)s/Manrope.ttf')}
@font-face{font-family:'Inter';font-weight:100 900;src:url('%(fonts)s/Inter.ttf')}
@page portrait{size:595.28pt 841.89pt;margin:0}
@page land{size:841.89pt 595.28pt;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#fff;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font-family:'Lato',sans-serif;color:%(texto)s;font-size:8pt}
a{color:inherit;text-decoration:none}
.page{position:relative;overflow:hidden;break-after:page;page:portrait;width:595.28pt;height:841.89pt}
.page.land{page:land;width:841.89pt;height:595.28pt}
.page:last-child{break-after:auto}
.a{position:absolute;white-space:nowrap}
.b{font-weight:700}
.r{text-align:right}.c{text-align:center}
.mx{font-family:'Manrope',sans-serif;font-weight:700;color:%(navy)s}
.topbar{left:0;top:0;height:3.3pt;background:%(azul)s}
.brand{left:25pt;top:14.5pt;font:700 8.7pt/12pt 'Inter',sans-serif;color:%(navy)s}
.sep{left:86pt;top:16pt;height:9pt;border-left:.8pt solid #d8e2ed}
.area{left:95pt;top:14.4pt;font:700 7.7pt/12pt 'Lato';color:%(muted)s}
.nav{top:12pt;display:flex;gap:23.5pt}
.nav a{display:block;height:16.8pt;border-bottom:1.55pt solid transparent;font:700 8.3pt/16.7pt 'Lato';color:%(muted)s}
.nav a.on{color:%(azul)s;border-bottom-color:%(azul)s}
.foot-line{left:25pt;height:0;border-top:.5pt solid #d8e2ed}
.foot-txt{left:25pt;font:400 7.3pt/10pt 'Lato';color:%(muted)s}
.foot-num{font:700 7.8pt/10pt 'Lato';color:%(navy)s}
.panel{background:#f0f5fc;border-radius:6pt}
.kl{font:700 8.1pt/10pt 'Lato';color:%(muted)s}
.kv{font-family:'Manrope';font-weight:700;color:%(navy)s;line-height:1}
.kdiv{border-left:.7pt solid #ccd9ec}
.th{background:%(navy)s;color:#fff;font-weight:700}
.row{position:relative;width:100%%}
.cell{position:absolute;top:0;white-space:nowrap}
.hl{background:#e8f1ff}.zb{background:#f6f9fc}
.bar{position:absolute;height:4pt;border-radius:2pt;background:#dee7f3}
.bar i{display:block;height:100%%;border-radius:2pt}
.lnk{color:%(azul)s;font-weight:700}
.red{color:%(vermelho)s;font-weight:700}
.cel{display:block;position:absolute;width:11.4pt;height:7.7pt;border-radius:2.4pt}
.dot{position:absolute;width:2.8pt;height:2.8pt;border-radius:50%%;background:#dce5ef}
.pg{position:absolute;width:17pt;height:16pt;border-radius:4pt;background:#f0f5fc;color:%(azul)s;font:700 8pt/16pt 'Lato';text-align:center}
.pg.on{background:%(azul)s;color:#fff}
""" % dict(fonts=FONTS_DIR.as_uri(), texto=TEXTO, navy=NAVY, azul=AZUL, muted=MUTED, vermelho=VERMELHO)


# ---------------------------------------------------------------- formatação pt-BR
def num(v: float, casas: int = 2) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def brl(v: float) -> str:
    return f"R$ {num(v)}"


def pct(v: float, casas: int = 1) -> str:
    return f"{num(v, casas)}%"


def esc(s: object) -> str:
    return _html.escape(str(s), quote=True)


def pg2(n: int) -> str:
    return f"{n:02d}"


# ---------------------------------------------------------------- medição de texto
@lru_cache(maxsize=None)
def _fonte(arquivo: str) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS_DIR / arquivo), 200)


def largura(texto: str, tamanho: float, arquivo: str = "Lato-Regular.ttf") -> float:
    return _fonte(arquivo).getlength(texto) * tamanho / 200


def quebra_linha(nome: str, tamanho: float, limite: float = LARGURA_NOME) -> int:
    """Quantas linhas o nome ocupa na coluna de produto (quebra por palavras)."""
    linhas, atual = 1, ""
    for palavra in nome.split():
        tentativa = f"{atual} {palavra}".strip()
        if largura(tentativa, tamanho) > limite and atual:
            linhas += 1
            atual = palavra
        else:
            atual = tentativa
    return linhas


# ---------------------------------------------------------------- blocos comuns
def _estilo(**kw: float | str) -> str:
    return ";".join(f"{k.replace('_', '-')}:{v:.2f}pt" if isinstance(v, (int, float)) else f"{k.replace('_', '-')}:{v}" for k, v in kw.items())


def el(cls: str, inner: str = "", tag: str = "div", href: str | None = None, id_: str | None = None, **kw: float | str) -> str:
    attrs = f' id="{id_}"' if id_ else ""
    if href:
        return f'<a class="{cls}" href="{href}"{attrs} style="{_estilo(**kw)}">{inner}</a>'
    return f'<{tag} class="{cls}"{attrs} style="{_estilo(**kw)}">{inner}</{tag}>'


NAV = [("Resumo", "#p-resumo", "resumo"), ("Produtos", "#p-produtos", "produtos"),
       ("Matriz", "#p-matriz-1", "matriz"), ("Lojas", "", "lojas")]
# Recortes sem produto em mais de uma loja (ex.: 1 loja) não têm as páginas Produtos/Matriz.
_NAV_SEM_MULTI = [n for n in NAV if n[2] in ("resumo", "lojas")]
_nav_atual = NAV


def pagina(id_: str, corpo: str, ativo: str, n: int, total: int, primeira_loja: str, data: str, land: bool = False) -> str:
    w, h = (LW, LH) if land else (PW, PH)
    nav = "".join(
        f'<a class="{"on" if chave == ativo else ""}" href="{href or "#loja-" + primeira_loja}">{rot}</a>'
        for rot, href, chave in _nav_atual
    )
    cab = (
        el("a topbar", width=w)
        + el("a brand", "GRUPO TOP") + el("a sep") + el("a area", "COMERCIAL")
        + f'<div class="a nav" style="right:{MARG}pt">{nav}</div>'
    )
    rodape = (
        el("a foot-line", width=w - 2 * MARG, top=h - 32)
        + el("a foot-txt", f"Relatório gerado em {data}   •   Período das vendas não informado", top=h - 25.8)
        + el("a foot-num r", f"{pg2(n)}  /  {pg2(total)}", top=h - 25.5, right=MARG)
    )
    cls = "page land" if land else "page"
    return f'<section class="{cls}" id="{id_}">{cab}{corpo}{rodape}</section>'


def kpis(topo: float, altura: float, dy_label: float, dy_valor: float, itens: list[tuple[str, str, bool]]) -> str:
    """Faixa de 5 indicadores. itens = (rótulo, valor, destaque_azul_menor)."""
    xs = [25.0, 184.0, 290.0, 386.0, 475.0, 570.28]
    out = el("a panel", left=25, top=topo, width=545.28, height=altura)
    for i, (rot, val, azul) in enumerate(itens):
        x = xs[i] + 11
        if i:
            out += el("a kdiv", left=xs[i], top=topo + 10, height=altura - 20)
        out += el("a kl", esc(rot), left=x, top=topo + dy_label)
        out += el("a kv", esc(val), left=x, top=topo + dy_valor, font_size=15.6 if azul else 16.6,
                  color=AZUL if azul else NAVY)
    return out


def tabela_cabecalho(topo: float, altura: float, x0: float, x1: float, colunas: list[tuple[str, str, float]], fs: float,
                     largura_pagina: float = PW) -> str:
    """Cabeçalho azul-marinho. colunas = (texto, alinhamento 'l'|'r'|'c', x em pt da página)."""
    out = el("a th", left=x0, top=topo, width=x1 - x0, height=altura)
    for texto, al, x in colunas:
        out += _cel_abs(texto, al, x, topo, altura, f"font:700 {fs}pt/{altura}pt 'Lato';color:#fff", base=(0.0, largura_pagina))
    return out


DY_TEXTO = 0.5      # ajuste vertical fino do texto das células (medido pela tinta, comparando com o modelo)
ROW = (25.0, 545.28)   # (esquerda, largura) do contêiner de uma linha de tabela retrato


def _cel_abs(texto: str, al: str, x: float, topo: float, altura: float, estilo: str, cls: str = "",
             base: tuple[float, float] = (0.0, PW)) -> str:
    """Célula posicionada por coordenada x da página, dentro de um contêiner em `base` = (esquerda, largura)."""
    esq, larg = base
    if al == "l":
        pos = f"left:{x - esq:.2f}pt"
    elif al == "r":
        pos = f"right:{esq + larg - x:.2f}pt"
    else:
        pos = f"left:{x - esq - 60:.2f}pt;width:120pt;text-align:center"
    return f'<div class="a {cls}" style="top:{topo + DY_TEXTO:.2f}pt;height:{altura:.2f}pt;{pos};{estilo}">{texto}</div>'


# ---------------------------------------------------------------- plano de páginas
@dataclass
class Plano:
    matriz: list[list[Produto]]
    pagina_matriz: dict[int, int]   # código do produto -> nº da página da matriz (1..n)
    total: int
    p_matriz0: int
    p_loja0: int


def planejar(rel: Relatorio) -> Plano:
    if len(rel.lojas) == 1:  # uma loja só: o resumo repetiria a própria página da loja
        return Plano([], {}, total=1, p_matriz0=1, p_loja0=1)
    if not rel.multi:  # só Resumo + páginas das lojas
        return Plano([], {}, total=1 + len(rel.lojas), p_matriz0=2, p_loja0=2)
    paginas: list[list[Produto]] = [[]]
    usado = 0.0
    for p in rel.multi:
        h = MATRIZ_LINHA2 if quebra_linha(p.nome, 7.2) > 1 else MATRIZ_LINHA
        if usado + h > MATRIZ_POR_PAGINA_ALTURA and paginas[-1]:
            paginas.append([])
            usado = 0.0
        paginas[-1].append(p)
        usado += h
    mapa = {p.codigo: i + 1 for i, pg in enumerate(paginas) for p in pg}
    return Plano(paginas, mapa, total=2 + len(paginas) + len(rel.lojas), p_matriz0=3, p_loja0=3 + len(paginas))


# ---------------------------------------------------------------- página 1: resumo
def pg_resumo(rel: Relatorio, pl: Plano, data: str) -> str:
    lojas = sorted(rel.lojas, key=lambda l: -l.venda)
    maxv = max(l.venda for l in lojas)
    c = el("a mx", "Margem negativa por loja", left=25, top=33.5, font_size=23, line_height="28pt")
    if rel.multi:
        sub_resumo = f"Os {rel.n_varias} produtos com margem negativa em mais de uma loja concentram {pct(rel.pct_multi)} das vendas listadas."
    else:
        sub_resumo = f"{rel.n_produtos} produtos com margem negativa, somando {brl(rel.venda_total)} em vendas."
    c += el("a", sub_resumo, left=25, top=64.3, font="400 10pt/14pt 'Lato'")
    c += kpis(88, 51, 7.2, 26.6, [
        ("Vendas com margem negativa", brl(rel.venda_total), True), ("Produtos distintos", str(rel.n_produtos), False),
        ("Em uma só loja", str(rel.n_so_uma), False), ("Em várias lojas", str(rel.n_varias), False),
        ("Vendas em oferta", pct(rel.pct_oferta), False)])
    c += el("a mx", f"{len(lojas)} {'loja' if len(lojas) == 1 else 'lojas'} por valor de venda", left=25, top=149.5, font_size=12.5, line_height="17pt")
    c += el("a b r", "Clique na loja para abrir o detalhamento", right=MARG, top=152.7, font=f"700 8.1pt/12pt 'Lato'", color=MUTED)

    top, rh = 172.0, 16.7
    c += tabela_cabecalho(top, 21, 25, PW - MARG, [
        ("Loja", "l", 30), ("Produtos", "r", 185), ("Só nesta", "r", 232), ("Em várias", "r", 280),
        ("Vendas (R$)", "r", 376), ("Em oferta", "r", 428), ("Maior venda", "l", 438), ("Pág.", "r", 564)], 7.7)
    y = top + 21
    for i, l in enumerate(lojas):
        fundo = "hl" if i == 0 else ("zb" if i % 2 == 0 else "")
        cor_barra = AZUL if i < 3 else "#6897df"
        larg = max(l.venda / maxv * 35, 2)
        bold_nome = "700" if i == 0 else "400"
        cels = [
            _cel_abs(f'<span class="lnk" style="display:inline-block;width:21pt;font-size:8.3pt;color:{AZUL}">{l.codigo}</span><span style="font-weight:{bold_nome};'
                     f'color:{NAVY if i == 0 else TEXTO}">{esc(l.nome)}</span>', "l", 30, 0, rh, f"font:400 8.3pt/{rh}pt 'Lato'", base=ROW),
            _cel_abs(str(l.n_produtos), "r", 185, 0, rh, f"font:700 8.5pt/{rh}pt 'Lato'", base=ROW),
            _cel_abs(str(l.so_nesta), "r", 232, 0, rh, f"font:400 8.5pt/{rh}pt 'Lato'", base=ROW),
            _cel_abs(str(l.em_varias), "r", 280, 0, rh, f"font:700 8.5pt/{rh}pt 'Lato';color:{AZUL}", base=ROW),
            f'<div class="bar" style="left:{292 - 25}pt;top:{(rh - 4) / 2:.2f}pt;width:35pt"><i style="width:{larg / 35 * 100:.1f}%;background:{cor_barra}"></i></div>',
            _cel_abs(num(l.venda), "r", 376, 0, rh, f"font:700 8.4pt/{rh}pt 'Lato';color:{NAVY}", base=ROW),
            _cel_abs(pct(l.pct_oferta), "r", 428, 0, rh, f"font:400 8.3pt/{rh}pt 'Lato'", base=ROW),
            _cel_abs(esc(l.maior_venda), "l", 438, 0, rh, f"font:400 8.3pt/{rh}pt 'Lato'", base=ROW),
            _cel_abs(pg2(l.pagina), "r", 564, 0, rh, f"font:700 8pt/{rh}pt 'Lato';color:{AZUL}", base=ROW),
        ]
        c += _linha_abs(fundo, y, rh, cels, href=f"#loja-{l.codigo}")
        y += rh
    c += el("a", "", left=25, top=y, width=545.28, border_top=".5pt solid #d8e2ed", height=0)
    y += 9.5
    c += el("a b", "Como ler o resumo", left=25, top=y, font="700 8.8pt/12pt 'Lato'", color=NAVY)
    c += el("a", "“Só nesta” conta produtos com margem negativa apenas na loja da linha. “Em várias” conta os que também aparecem em outra loja.<br>"
            "“Em oferta” indica a parcela das vendas da loja marcada como oferta. “Maior venda” identifica o produto com maior valor vendido.",
            left=25, top=y + 13, font="400 8.1pt/12.3pt 'Lato'", white_space="normal")
    c += el("a panel", "", left=25, top=y + 42.7, width=545.28, height=27)
    c += el("a b", "Somamos a coluna Total R$ para mostrar as vendas com margem negativa. Para medir o prejuízo, valide a margem em reais no Qlik.",
            left=34, top=y + 42.7, font="700 8.1pt/27pt 'Lato'", color=NAVY)
    return pagina("p-resumo", c, "resumo", 1, pl.total, rel.lojas[0].codigo, data)


def _linha_abs(fundo: str, y: float, rh: float, cels: list[str], href: str | None = None) -> str:
    """Linha de tabela retrato (x = 25..570,28); as células são relativas a esse contêiner (ver ROW)."""
    estilo = f"left:{ROW[0]}pt;top:{y:.2f}pt;width:{ROW[1]}pt;height:{rh:.2f}pt"
    tag = "a" if href else "div"
    href_attr = f' href="{href}"' if href else ""
    return f'<{tag} class="a {fundo}" style="{estilo}"{href_attr}>{"".join(cels)}</{tag}>'


# ---------------------------------------------------------------- página 2: produtos em várias lojas
def pg_produtos(rel: Relatorio, pl: Plano, data: str) -> str:
    multi = rel.multi
    top_lojas = max(multi, key=lambda p: (p.n_lojas, p.venda))
    top_valor = max(multi, key=lambda p: p.venda)
    if top_lojas.codigo == top_valor.codigo:
        sub = f"{top_lojas.nome} aparece em {top_lojas.n_lojas} lojas e lidera em valor, com {brl(top_valor.venda)} em vendas com margem negativa."
    else:
        sub = (f"{top_lojas.nome} aparece em {top_lojas.n_lojas} lojas. {top_valor.nome} lidera em valor, "
               f"com {brl(top_valor.venda)} em vendas com margem negativa.")
    c = el("a mx", "Produtos em várias lojas", left=25, top=34.5, font_size=22, line_height="27pt")
    c += el("a", esc(sub), left=25, top=64.8, font="400 9.6pt/14pt 'Lato'")

    # painel das faixas
    n10 = next(f for f in rel.faixas if f["rotulo"].startswith("10"))
    c += el("a panel", "", left=25, top=92, width=545.28, height=94)
    if n10["n"]:
        manchete = f"{n10['n']} produtos aparecem em pelo menos 10 lojas e somam {pct(n10['venda'] / rel.venda_total * 100)} das vendas listadas."
    else:
        manchete = f"{rel.n_varias} produtos aparecem em mais de uma loja e somam {pct(rel.pct_multi)} das vendas listadas."
    c += el("a b", manchete,
            left=37, top=100.7, font="700 10.8pt/15pt 'Lato'", color=NAVY)
    cores = ["#91a5bd", "#519ab6", "#117883", AZUL]
    x, larg_total = 37.0, 520.28
    for f, cor in zip(rel.faixas, cores):
        w = max(f["venda"] / rel.venda_total * larg_total, 0)
        if w > 0:
            c += el("a", "", left=x, top=123, width=max(w - 0.9, 0.5), height=9, background=cor)
        x += w
    for i, (f, cor) in enumerate(zip(rel.faixas, cores)):
        x0 = 37 + i * 132.5
        c += el("a", "", left=x0, top=145, width=6.5, height=6.5, border_radius="1.8pt", background=cor)
        c += el("a b", esc(f["rotulo"].replace("10 ou mais lojas", "10 ou mais lojas")), left=x0 + 11, top=143.8, font="700 8.7pt/12pt 'Lato'", color=NAVY)
        c += el("a", f"{f['n']} produtos", left=x0 + 11, top=156.8, font="400 8pt/11pt 'Lato'", color=MUTED)
        c += el("a b", brl(f["venda"]), left=x0 + 11, top=168.8, font="700 8.6pt/11pt 'Lato'")

    # tabela dos presentes em muitas lojas
    limiar = max(2, math.ceil(len(rel.lojas) / 2))
    lista = [p for p in multi if p.n_lojas >= limiar][:12]
    c += el("a mx", f"Produtos presentes em {limiar} lojas ou mais", left=25, top=197.5, font_size=12.5, line_height="17pt")
    c += el("a lnk r", f"Ver todos os {rel.n_varias} produtos na matriz ›", right=MARG, top=200.7, font="700 8.1pt/12pt 'Lato'", href="#p-matriz-1")
    top, rh = 220.0, 16.8
    c += tabela_cabecalho(top, 21, 25, PW - MARG, [
        ("Código", "l", 31), ("Produto", "l", 78), ("Lojas", "r", 331), ("Vendas (R$)", "r", 398),
        ("Menor margem", "r", 479), ("Maior margem", "r", 561)], 8.0)
    y = top + 21
    maxl = max(p.n_lojas for p in lista) if lista else 1
    for i, p in enumerate(lista):
        fundo = "zb" if i % 2 == 1 else ""
        mi = _margem_html(p.margem_min, 8.3)
        ma = _margem_html(p.margem_max, 8.3)
        cels = [
            _cel_abs(f'<a href="#m{p.codigo}">{p.codigo}</a>', "l", 31, 0, rh, f"font:700 8.4pt/{rh}pt 'Lato';color:{AZUL}", base=ROW),
            _cel_abs(esc(p.nome), "l", 78, 0, rh, f"font:400 8.4pt/{rh}pt 'Lato';max-width:184pt;overflow:hidden;text-overflow:ellipsis", base=ROW),
            f'<div class="bar" style="left:{267 - 25}pt;top:{(rh - 5) / 2:.2f}pt;width:44pt;height:5pt"><i style="width:{p.n_lojas / maxl * 100:.1f}%;background:{AZUL}"></i></div>',
            _cel_abs(str(p.n_lojas), "r", 331, 0, rh, f"font:700 8.4pt/{rh}pt 'Lato';color:{NAVY}", base=ROW),
            _cel_abs(num(p.venda), "r", 398, 0, rh, f"font:700 8.6pt/{rh}pt 'Lato';color:{NAVY}", base=ROW),
            _cel_abs(mi, "r", 479, 0, rh, f"font:400 8.3pt/{rh}pt 'Lato'", base=ROW),
            _cel_abs(ma, "r", 561, 0, rh, f"font:400 8.3pt/{rh}pt 'Lato'", base=ROW),
        ]
        c += _linha_abs(fundo, y, rh, cels)
        y += rh
    c += el("a", "", left=25, top=y, width=545.28, border_top=".5pt solid #d8e2ed", height=0)
    c += el("a", "Cada loja conta uma vez por produto, mesmo com vários preços. O vermelho destaca a menor margem quando ela é de -20% ou menos.",
            left=25, top=y + 4.5, font="400 7.8pt/11pt 'Lato'", color=MUTED)

    # por onde começar
    c += el("a mx", "Por onde começar a revisão", left=25, top=y + 31.0, font_size=12.5, line_height="17pt")
    y += 59.3
    cor_tag = {"oferta": AZUL, "preco": TEAL, "loja": MARROM}
    cor_barra = {"oferta": AZUL, "preco": TEAL, "loja": "#b26019"}
    lojas_por_id = {l.id: l for l in rel.lojas}
    for ins in rel.insights:
        t = ins["texto"].format(**_fmt_insight(ins))
        c += el("a", "", left=25, top=y - 2.9, width=2.5, height=54, background=cor_barra[ins["tipo"]])
        c += el("a", ins["tag"], left=35, top=y - 0.3, font="700 7.2pt/10pt 'Inter'", color=cor_tag[ins["tipo"]], letter_spacing=".04em")
        c += el("a b", f'{esc(nome_curto(ins["produto"], 40))}&nbsp;&nbsp;/&nbsp;&nbsp;{ins["codigo"]}', left=87, top=y - 2.7,
                font="700 9.5pt/13pt 'Lato'", color=NAVY)
        rot, alvo = ins["link"]
        if alvo is not None:
            href, txt = f"#loja-{lojas_por_id[alvo].codigo}", f"{rot} {lojas_por_id[alvo].codigo} ›"
        else:
            href, txt = f"#m{ins['codigo']}", f"{rot} ›"
        c += el("a lnk r", txt, right=MARG, top=y - 2.7, font="700 8.4pt/13pt 'Lato'", href=href)
        c += el("a", esc(t), left=35, top=y + 12.7, width=470, font="400 8.9pt/13.8pt 'Lato'", white_space="normal")
        y += 71
    # rodapé de ajustes
    base = 717.0
    c += el("a panel", "", left=25, top=base, width=545.28, height=76)
    c += el("a b", "O que ajustar no próximo relatório", left=37, top=base + 9.5, font="700 10.1pt/14pt 'Lato'", color=NAVY)
    ajustes = (
        f"O Sellout está preenchido em {num(rel.sellout_linhas, 0)} das {num(rel.n_linhas, 0)} linhas e aparece como traço nas demais. "
        f"A base já traz a margem de contribuição em reais ({brl(rel.mc_total)} no total): use-a para priorizar os maiores prejuízos.<br>"
        "O Comercial pode revisar as ofertas comuns e cada loja pode conferir seus descontos locais. "
        "Inclua também o período das vendas para separar ocorrências do dia de problemas que se repetem ao longo da semana."
    )
    c += el("a", ajustes, left=37, top=base + 26.8, width=520, font="400 8.3pt/12.4pt 'Lato'", white_space="normal")
    return pagina("p-produtos", c, "produtos", 2, pl.total, rel.lojas[0].codigo, data)


def _margem_html(m: float | None, fs: float) -> str:
    if m is None:
        return "–"
    txt = pct(m, 2)
    return f'<span class="red">{txt}</span>' if m <= LIMIAR_MARGEM_VERMELHA else txt


def _fmt_insight(ins: dict) -> dict:
    out = {}
    for k in ("moda", "preco", "p1", "p2", "venda"):
        if k in ins:
            out[k] = brl(ins[k])
    for k in ("margem", "m1", "m2"):
        if k in ins:
            out[k] = pct(ins[k], 2)
    if "qtd" in ins:
        out["qtd"] = num(ins["qtd"])
    return out


# ---------------------------------------------------------------- matriz
def pg_matriz(rel: Relatorio, pl: Plano, idx: int, data: str) -> str:
    produtos = pl.matriz[idx]
    lojas = rel.lojas
    n = len(lojas)
    x_lojas0, x_fim = 351.0, LW - MARG
    pitch = (x_fim - x_lojas0) / n
    primeiro = sum(len(pg) for pg in pl.matriz[:idx]) + 1
    ultimo = primeiro + len(produtos) - 1

    c = el("a mx", "Matriz de produtos e lojas", left=25, top=31.8, font_size=19.5, line_height="24pt")
    c += el("a b r", f"Produtos {primeiro} a {ultimo} de {rel.n_varias}", right=MARG, top=38.5, font="700 10.6pt/14pt 'Lato'", color=NAVY)
    c += el("a", "Cada marca indica uma loja com margem negativa para aquele código. Clique na marca para abrir os preços e as margens da loja.",
            left=25, top=58.3, font="400 8.8pt/12pt 'Lato'")
    for x, cor, txt in [(616.9, AZUL, "Em oferta"), (679.8, LARANJA, "Fora de oferta"), (758.7, "#e3eaf3", "Sem registro")]:
        c += el("a", "", left=x, top=61.1, width=7, height=7, border_radius="2pt", background=cor)
        c += el("a b", txt, left=x + 12, top=58.7, font="700 8.2pt/12pt 'Lato'", color=MUTED)

    top = 81.0
    c += el("a th", "", left=25, top=top, width=x_fim - 25, height=19)
    hdr = [("Código", "l", 29), ("Produto", "l", 68), ("Lojas", "r", 271), ("Vendas (R$)", "r", 345)]
    for t, al, x in hdr:
        c += _cel_abs(t, al, x, top, 19, "font:700 7.7pt/19pt 'Lato';color:#fff", base=(0.0, LW))
    for i, l in enumerate(lojas):
        cx = x_lojas0 + pitch * (i + 0.5)
        c += el("a c", l.codigo, left=cx - 10, top=top, width=20, height=19, font="700 6.6pt/19pt 'Lato'", color="#fff")

    y = top + 19
    corpo_ini = y
    for i, p in enumerate(produtos):
        duas = quebra_linha(p.nome, 7.2) > 1
        rh = MATRIZ_LINHA2 if duas else MATRIZ_LINHA
        fundo = "zb" if i % 2 == 0 else ""
        cels = [
            f'<div class="cell" style="left:4pt;height:{rh}pt;font:700 7.1pt/{rh}pt \'Lato\';color:{MUTED}">{p.codigo}</div>',
            f'<div class="cell" style="left:43pt;height:{rh}pt;width:{LARGURA_NOME}pt;font:400 7.2pt/{rh}pt \'Lato\'">'
            f'<div style="white-space:normal;line-height:7.6pt;position:absolute;top:calc(50% + {DY_TEXTO}pt);transform:translateY(-50%);width:{LARGURA_NOME}pt">{esc(p.nome)}</div></div>',
            f'<div class="cell r" style="right:{x_fim - 275 + 0:.2f}pt;width:30pt;height:{rh}pt;font:700 7.7pt/{rh}pt \'Lato\';color:{AZUL}">'
            f'{p.n_lojas}</div>',
            f'<div class="cell r" style="right:{x_fim - 346:.2f}pt;height:{rh}pt;font:700 7.4pt/{rh}pt \'Lato\';color:{NAVY}">{num(p.venda)}</div>',
        ]
        marcas = ""
        for j, l in enumerate(lojas):
            cx = x_lojas0 + pitch * (j + 0.5) - 25
            estado = p.lojas.get(l.id)
            if estado is None:
                marcas += f'<span class="dot" style="left:{cx - 1.4:.2f}pt;top:{rh / 2 - 1.4:.2f}pt"></span>'
            else:
                fundo_cel = {"oferta": AZUL, "fora": LARANJA,
                             "ambos": f"linear-gradient(135deg,{AZUL} 50%,{LARANJA} 50%)"}[estado]
                marcas += (f'<a class="cel" href="#loja-{l.codigo}" style="left:{cx - 5.7:.2f}pt;top:{(rh - 7.7) / 2:.2f}pt;background:{fundo_cel}"></a>')
        c += (f'<div class="a {fundo}" id="m{p.codigo}" style="left:25pt;top:{y:.2f}pt;width:{x_fim - 25:.2f}pt;height:{rh}pt;'
              f'">{"".join(cels)}{marcas}</div>')
        y += rh

    # rodapé da matriz
    c += el("a", "", left=25, top=535, width=x_fim - 25, border_top=".5pt solid #d8e2ed", height=0)
    c += el("a", "Ordem por quantidade de lojas e, em caso de empate, por valor de venda. Uma célula sem registro indica apenas a ausência do produto nesta relação de margem negativa.",
            left=25, top=541.6, font="400 7.8pt/12pt 'Lato'", color=MUTED)
    npg = len(pl.matriz)
    for k in range(npg):
        x = x_fim - 17 - (npg - 1 - k) * 22
        c += el(f"a pg{' on' if k == idx else ''}", str(k + 1), left=x, top=540, href=f"#p-matriz-{k + 1}")
    return pagina(f"p-matriz-{idx + 1}", c, "matriz", pl.p_matriz0 + idx, pl.total, rel.lojas[0].codigo, data, land=True)


# ---------------------------------------------------------------- páginas das lojas
def pg_loja(rel: Relatorio, pl: Plano, i: int, data: str) -> str:
    loja = rel.lojas[i]
    n = len(rel.lojas)
    linhas = loja.linhas
    c = el("a mx", f"{loja.codigo}&nbsp;&nbsp;&nbsp;/&nbsp;&nbsp;&nbsp;{esc(loja.nome)}", left=25, top=35.0, font_size=20.5, line_height="26pt")
    if n > 1:
        c += el("a b r", f"Loja {i + 1} de {n}", right=MARG, top=45.2, font="700 9pt/12pt 'Lato'", color=MUTED)
    c += kpis(68, 47, 7.0, 22.5, [
        ("Vendas com margem negativa", brl(loja.venda), True), ("Produtos distintos", str(loja.n_produtos), False),
        ("Só nesta loja", str(loja.so_nesta), False), ("Em várias lojas", str(loja.em_varias), False),
        ("Vendas em oferta", pct(loja.pct_oferta), False)])

    # manchete
    top_cod = linhas[0].codigo
    soma = sum(l.venda for l in linhas if l.codigo == top_cod)
    prod = rel.produtos[top_cod]
    c += el("a b", f"{esc(nome_curto(prod.nome, 40))} soma {brl(soma)} e representa {pct(soma / loja.venda * 100 if loja.venda else 0)} das vendas listadas na loja.",
            left=25, top=123.7, font="700 10.4pt/14pt 'Lato'", color=NAVY)
    outras = [f"{x:03d}" for x in sorted(prod.lojas) if x != loja.id]
    if not outras:
        sub = "Este produto só aparece com margem negativa nesta loja. Confira o preço praticado e o custo local."
    elif len(outras) == 1:
        sub = f"O mesmo código também aparece com margem negativa na loja {outras[0]}."
    elif len(outras) <= 4:
        sub = f"O mesmo código também aparece com margem negativa nas lojas {', '.join(outras[:-1])} e {outras[-1]}."
    else:
        sub = f"O mesmo código também aparece com margem negativa em outras {len(outras)} lojas."
    c += el("a", sub, left=25, top=139, font="400 8.6pt/12pt 'Lato'", color=MUTED)
    if outras:
        c += el("a lnk r", "Comparar na matriz ›", right=MARG, top=139, font="700 8.4pt/12pt 'Lato'", href=f"#m{top_cod}")

    # tabela: altura fixa de 177→755 e linhas que encolhem quando há muitas
    top, th = 160.0, 18.0
    area = 755.0 - (top + th)
    unidades = sum(1.0 + 0.62 * (quebra_linha(l.nome, 7.4) > 1) for l in linhas)
    rh = min(13.9, area / unidades)
    fs = min(7.6, rh * 0.78)
    fs_nome = min(7.4, fs - 0.1)
    c += tabela_cabecalho(top, th, 25, PW - MARG, [
        ("Código", "l", 29), ("Produto", "l", 68), ("Lojas", "c", 263), ("Oferta", "c", 292), ("Unit. R$", "r", 375),
        ("Qtd.", "r", 420), ("Venda R$", "r", 472), ("Margem", "r", 521), ("Sellout R$", "r", 565)], 7.2)
    y = top + th
    grupo, anterior = -1, None
    for ln in linhas:
        if ln.codigo != anterior:
            grupo += 1
            anterior = ln.codigo
        fundo = "hl" if grupo == 0 else ("zb" if grupo % 2 == 0 else "")
        fundo = {"hl": "hl", "zb": "zb", "": ""}[fundo]
        duas = quebra_linha(ln.nome, fs_nome) > 1
        h = rh * 1.62 if duas else rh
        n_lojas = rel.produtos[ln.codigo].n_lojas
        c += _linha_loja(ln, n_lojas, y, h, fs, fs_nome, fundo)
        y += h
    c += el("a", "", left=25, top=755, width=545.28, border_top=".5pt solid #d8e2ed", height=0)
    c += el("a", "“Lojas” inclui esta unidade. Clique nos números em azul para ver a matriz. Os produtos estão em ordem decrescente de valor vendido.<br>"
            "Margens de -20% ou menos aparecem em vermelho. O traço indica valor zerado ou não informado. Margem = margem de contribuição ÷ venda.",
            left=25, top=760.8, font="400 7.8pt/12pt 'Lato'", color=MUTED, white_space="normal")
    # navegação
    if i > 0:
        ant = rel.lojas[i - 1].codigo
        c += el("a lnk", f"‹ Loja {ant}", left=39, top=791.1, font="700 8.1pt/14pt 'Lato'", href=f"#loja-{ant}")
    if n > 1:
        c += el("a lnk c", "Voltar ao resumo", left=PW / 2 - 60, top=791.1, width=120, font="700 8.1pt/14pt 'Lato'", href="#p-resumo")
    if i < n - 1:
        prox = rel.lojas[i + 1].codigo
        c += el("a lnk r", f"Loja {prox} ›", right=MARG, top=791.1, font="700 8.1pt/14pt 'Lato'", href=f"#loja-{prox}")
    return pagina(f"loja-{loja.codigo}", c, "lojas", loja.pagina, pl.total, rel.lojas[0].codigo, data)


def _linha_loja(ln: Linha, n_lojas: int, y: float, h: float, fs: float, fs_nome: float, fundo: str) -> str:
    red = ln.margem_pct is not None and ln.margem_pct <= LIMIAR_MARGEM_VERMELHA

    def cel(txt: str, al: str, x: float, estilo: str) -> str:
        return _cel_abs(txt, al, x, 0, h, estilo, base=ROW)

    dash = f'<span style="color:#8395a8">–</span>'
    unit = num(ln.unit) if ln.unit is not None else dash
    marg = dash if ln.margem_pct is None else (f'<span class="red">{pct(ln.margem_pct, 2)}</span>' if red else pct(ln.margem_pct, 2))
    sell = num(ln.sellout) if ln.sellout else dash
    nome = (f'<div style="position:absolute;left:43pt;top:calc(50% + {DY_TEXTO}pt);transform:translateY(-50%);width:{LARGURA_NOME + 2}pt;white-space:normal;'
            f'font:400 {fs_nome:.2f}pt/{fs_nome * 1.04:.2f}pt \'Lato\'">{esc(ln.nome)}</div>')
    lojas_html = (f'<a href="#m{ln.codigo}">{n_lojas}</a>' if n_lojas > 1 else str(n_lojas))
    lojas_cor = f"color:{AZUL};font-weight:700" if n_lojas > 1 else f"color:{MUTED}"
    cels = [
        cel(str(ln.codigo), "l", 29, f"font:700 {fs - 0.2:.2f}pt/{h:.2f}pt 'Lato';color:{MUTED}"),
        nome,
        cel(lojas_html, "c", 263, f"font:400 {fs:.2f}pt/{h:.2f}pt 'Lato';{lojas_cor}"),
        cel("Sim" if ln.oferta else "Não", "c", 292, f"font:400 {fs - 0.1:.2f}pt/{h:.2f}pt 'Lato';color:{TEAL if ln.oferta else MUTED}"),
        cel(unit, "r", 375, f"font:400 {fs:.2f}pt/{h:.2f}pt 'Lato'"),
        cel(num(ln.qtd), "r", 420, f"font:400 {fs:.2f}pt/{h:.2f}pt 'Lato'"),
        cel(num(ln.venda), "r", 472, f"font:700 {fs:.2f}pt/{h:.2f}pt 'Lato';color:{NAVY}"),
        cel(marg, "r", 521, f"font:400 {fs:.2f}pt/{h:.2f}pt 'Lato'"),
        cel(sell, "r", 565, f"font:400 {fs:.2f}pt/{h:.2f}pt 'Lato'"),
    ]
    return _linha_abs(fundo, y, h, cels)


# ---------------------------------------------------------------- documento
def gerar_html(rel: Relatorio, hoje: date | None = None) -> tuple[str, list[tuple[int, str, int]]]:
    """Retorna (html, sumário para os marcadores do PDF: (nível, título, página))."""
    data = (hoje or date.today()).strftime("%d/%m/%Y")
    global _nav_atual
    unica = len(rel.lojas) == 1
    _nav_atual = [] if unica else (NAV if rel.multi else _NAV_SEM_MULTI)
    pl = planejar(rel)
    for k, loja in enumerate(rel.lojas):
        loja.pagina = pl.p_loja0 + k

    paginas = [] if unica else [pg_resumo(rel, pl, data)]
    toc = [] if unica else [(1, "Resumo por loja", 1)]
    if rel.multi:
        paginas.append(pg_produtos(rel, pl, data))
        paginas += [pg_matriz(rel, pl, k, data) for k in range(len(pl.matriz))]
        toc += [(1, "Produtos em várias lojas", 2), (1, "Matriz de produtos e lojas", 3)]
        toc += [(2, f"Matriz  –  Parte {k + 1}", 3 + k) for k in range(1, len(pl.matriz))]
    paginas += [pg_loja(rel, pl, k, data) for k in range(len(rel.lojas))]
    toc += [(1, f"{l.codigo}  {l.nome}", l.pagina) for l in rel.lojas]
    doc = (f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Margem negativa por loja</title>'
           f"<style>{CSS}</style></head><body>{''.join(paginas)}</body></html>")
    return doc, toc
