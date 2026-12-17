"""Corpo do e-mail (HTML com estilos inline, compatível com Outlook/Gmail).

Segue o mesmo padrão visual do e-mail do projeto de acompanhamento (cores, selo de mensagem
automática no topo e assinatura da IA no fim).
"""
from __future__ import annotations

from datetime import date, datetime
from html import escape

from app.assinatura import bloco_assinatura, etiqueta_topo
from app.config import data_referencia
from app.dados import LIMIAR_MARGEM_VERMELHA, Linha, Loja, Relatorio, nome_curto

NAVY, MUTED, LINE, SOFT = "#08254f", "#5f6f89", "#dde4f0", "#f3f6fb"
NEG, AMBAR_TX, BG_NEG, BG_AMBAR = "#b83a47", "#8a5a00", "#fbe3e5", "#fff1d6"
LEGENDA_OFERTA = (
    "% vendido em oferta: parte do valor vendido (R$) que estava marcada como oferta; o restante foi vendido fora de "
    "oferta. Ex.: 25% = um quarto do valor vendido foi em oferta. Estornos e devoluções não entram nessa conta."
)
TD = "padding:7px 8px;border-bottom:1px solid #e8edf6;font-size:12px;"


def _num(v: float, casas: int = 2) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _brl(v: float) -> str:
    return f"R$ {_num(v)}"


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{_num(v, 1)}%"


def _cell(texto: str, estilo: str = "", align: str = "right") -> str:
    nowrap = "white-space:nowrap;" if align == "right" else ""
    return f'<td style="{TD}text-align:{align};{nowrap}{estilo}">{texto}</td>'


def _margem(m: float | None) -> str:
    """Vermelho quando a margem é de -20% ou menos (mesmo critério do PDF)."""
    if m is None:
        return _cell("-")
    if m <= LIMIAR_MARGEM_VERMELHA:
        return _cell(_pct(m), f"background:{BG_NEG};color:{NEG};font-weight:700;")
    return _cell(_pct(m), f"color:{NAVY};font-weight:700;")


def _tabela(titulo: str, cabecalho: list[str], linhas: list[str], legenda: str = "", w0: str = "42%") -> str:
    ths = "".join(
        f'<th style="padding:8px;font-size:11px;color:#fff;background:{NAVY};text-align:'
        f'{"left" if i == 0 else "right"};{"width:" + w0 + ";" if i == 0 else ""}">{h}</th>'
        for i, h in enumerate(cabecalho)
    )
    leg = f'<div style="font-size:11px;color:{MUTED};margin-top:6px">{legenda}</div>' if legenda else ""
    return (
        f'<div style="margin-top:22px;font-size:13px;font-weight:700;color:{NAVY}">{titulo}</div>'
        f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        f'style="margin-top:8px;border-collapse:collapse;background:#fff;border:1px solid {LINE}">'
        f"<tr>{ths}</tr>{''.join(linhas)}</table>{leg}"
    )


# ------------------------------------------------------------------- blocos
def _indicadores(rel: Relatorio, unica: bool) -> str:
    cab = ["Vendas com margem negativa", "Produtos distintos"]
    val = [_cell(f"<b>{_brl(rel.venda_total)}</b>", f"color:{NAVY};"), _cell(str(rel.n_produtos))]
    if not unica:
        cab.append("Em várias lojas")
        val.append(_cell(str(rel.n_varias)))
    cab.append("% vendido em oferta")
    val.append(_cell(_pct(rel.pct_oferta)))
    return _tabela("Resumo", cab, [f"<tr>{''.join(val)}</tr>"], LEGENDA_OFERTA, w0="34%")


def _tabela_lojas(rel: Relatorio) -> str:
    top = sorted(rel.lojas, key=lambda x: -x.venda)[:5]
    linhas = [
        f"<tr>{_cell(escape(f'{x.codigo} - {x.nome}'), '', 'left')}{_cell(str(x.n_produtos))}"
        f"{_cell(_brl(x.venda), f'color:{NAVY};font-weight:700;')}{_cell(_pct(x.pct_oferta))}</tr>"
        for x in top
    ]
    return _tabela(
        f"Lojas com maior venda com margem negativa ({len(top)} de {len(rel.lojas)})",
        ["Unidade", "Produtos", "Vendas (R$)", "% vendido em oferta"], linhas, LEGENDA_OFERTA,
    )


def _tabela_repetidos(rel: Relatorio) -> str:
    linhas = []
    for p in rel.multi[:5]:
        linhas.append(
            f"<tr>{_cell(escape(f'{p.codigo} - {nome_curto(p.nome, 34)}'), '', 'left')}{_cell(str(p.n_lojas))}"
            f"{_cell(_brl(p.venda), f'color:{NAVY};font-weight:700;')}{_margem(p.margem_min)}</tr>"
        )
    return _tabela(
        "Produtos com margem negativa em mais lojas",
        ["Produto", "Lojas", "Vendas (R$)", "Menor margem"], linhas,
        "A lista completa de produtos e lojas está na matriz do relatório em anexo.",
    )


def _tabela_produtos_loja(loja: Loja) -> str:
    """Maiores produtos da loja (as linhas já vêm ordenadas por venda; soma oferta + fora de oferta)."""
    por_cod: dict[int, list[Linha]] = {}
    for ln in loja.linhas:
        por_cod.setdefault(ln.codigo, []).append(ln)
    linhas = []
    for cod, lns in list(por_cod.items())[:5]:
        venda = sum(x.venda for x in lns)
        mc = sum(x.mc for x in lns)
        marg = mc / venda * 100 if venda > 0 else None
        linhas.append(
            f"<tr>{_cell(escape(f'{cod} - {nome_curto(lns[0].nome, 34)}'), '', 'left')}"
            f"{_cell(_brl(venda), f'color:{NAVY};font-weight:700;')}{_margem(marg)}</tr>"
        )
    return _tabela(
        "Produtos com maior venda com margem negativa na loja",
        ["Produto", "Vendas (R$)", "Margem"], linhas,
        "Todos os produtos, preços e margens da loja estão no relatório em anexo.",
    )


def montar_email(rel: Relatorio, escopo: str, modo: str, aviso_teste: str | None = None,
                 data_ref: date | None = None) -> str:
    """modo: 'unica' (uma loja), 'varias' (conjunto de lojas) ou 'todas' (rede inteira)."""
    d = (data_ref or data_referencia()).strftime("%d/%m/%Y")  # dado é sempre do dia anterior
    n = len(rel.lojas)
    if modo == "unica":
        unidade = escape(escopo.removeprefix("Loja ").replace(" ", " - ", 1))  # '007 - Bela Vista'
        alvo = f"da unidade <b>{unidade}</b>"
        sub = f"Unidade: {unidade}"
    elif modo == "varias":
        alvo = f"das <b>{n} unidades</b> sob sua responsabilidade, com os resultados somados"
        sub = f"{n} unidades"
    else:
        alvo = f"de <b>todas as lojas</b> ({n} unidades)"
        sub = f"Todas as lojas ({n} unidades)"
    resumo = (
        f'<div style="font-size:14px;color:#33415c;line-height:1.55;margin-top:16px">'
        f"Bom dia. Segue o relatório de margem negativa {alvo}, com as vendas de {d}: {rel.n_produtos} produtos vendidos com "
        f"margem negativa, somando <b>{_brl(rel.venda_total)}</b> em vendas "
        f"({_pct(rel.pct_oferta)} em oferta).</div>"
    )
    teste = (
        f'<div style="margin-top:16px;padding:10px 14px;border-radius:8px;background:{BG_AMBAR};'
        f'font-size:12.5px;color:{AMBAR_TX};line-height:1.5"><b>ENVIO DE TESTE.</b> {escape(aviso_teste)}</div>'
        if aviso_teste else ""
    )
    corpo = f"{teste}{resumo}{_indicadores(rel, modo == 'unica')}"
    if modo == "unica":
        corpo += _tabela_produtos_loja(rel.lojas[0])
    else:
        corpo += _tabela_lojas(rel)
        if rel.multi:
            corpo += _tabela_repetidos(rel)
    rodape = "O relatório completo segue em anexo em PDF."
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Margem negativa por loja - {d}</title></head>
<body style="margin:0;background:{SOFT};font-family:'Segoe UI',Arial,sans-serif">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center" style="padding:20px 12px">
<table role="presentation" width="640" cellspacing="0" cellpadding="0" style="max-width:640px;width:100%">
<tr><td style="background:{NAVY};border-radius:12px 12px 0 0;padding:20px 24px">
{etiqueta_topo()}
<div style="font-size:11px;font-weight:700;color:#c3cfeb;letter-spacing:.4px">GRUPO GTOP / ACOMPANHAMENTO DE MARGEM</div>
<div style="font-size:22px;font-weight:700;color:#fff;margin-top:4px">Margem negativa por loja · {d}</div>
<div style="font-size:12.5px;color:#c3cfeb;margin-top:6px">{sub}</div></td></tr>
<tr><td style="padding:6px 24px 24px;background:{SOFT}">
{corpo}
<div style="margin-top:22px;padding-top:12px;border-top:1px solid {LINE};font-size:11px;color:{MUTED};line-height:1.5">
{rodape}</div>
{bloco_assinatura(origem="da base de margem negativa (gestão diária)", complemento="Os números completos estão no relatório em anexo.", gerado_em=datetime.now())}
</td></tr></table></td></tr></table></body></html>"""
