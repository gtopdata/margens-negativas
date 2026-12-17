"""Gera os PDFs por destinatário e devolve o manifesto de envios (quem recebe o quê).

O n8n lê o manifesto, baixa cada PDF e envia o e-mail; este módulo NÃO envia nada.
Trava de segurança: com EMAIL_TESTE preenchido no .env, TUDO vai só para esse e-mail (sem BCC).
"""
from __future__ import annotations

import hashlib

from app.config import OUTPUT_DIR
from app.dados import carregar
from app.email_html import montar_email
from app.destinatarios import Grupo, carregar_grupos, email_oculto, email_teste
from app.pdf import html_para_pdf
from app.relatorio import gerar_html

TITULO = "Margem negativa por loja"


def _escopo(g: Grupo, rel) -> tuple[str, str]:
    """(rótulo para assunto/corpo, trecho do nome do arquivo)."""
    if g.lojas is None:
        return "Todas as lojas", "todas_as_lojas"
    if len(rel.lojas) == 1:
        loja = rel.lojas[0]
        return f"Loja {loja.codigo} {loja.nome}", f"loja_{loja.codigo}"
    cods = "_".join(loja.codigo for loja in rel.lojas)
    if len(cods) > 40:
        cods = f"{len(rel.lojas)}_lojas_" + hashlib.md5(cods.encode()).hexdigest()[:8]
    return f"{len(rel.lojas)} lojas", f"lojas_{cods}"


def gerar_envios() -> dict:
    """Devolve {"modo_teste", "envios": [...], "alertas": [...], "log": str}."""
    linhas: list[str] = []

    def log(msg: str) -> None:
        print(msg, flush=True)
        linhas.append(msg)

    for antigo in OUTPUT_DIR.glob("Margem_negativa_*.pdf"):  # nunca devolver PDF de execução anterior
        antigo.unlink(missing_ok=True)

    grupos, invalidos = carregar_grupos()
    teste, oculto = email_teste(), email_oculto()
    modo_teste = bool(teste)

    log(f"MODO: {'TESTE -> tudo vai somente para ' + ', '.join(teste) if modo_teste else 'PRODUÇÃO'}")
    log(f"BCC (oculto): {', '.join(oculto) if oculto and not modo_teste else '-'}")
    log(f"Recortes de relatório a gerar: {len(grupos)}")
    alertas: list[str] = list(invalidos)
    for a in invalidos:
        log(f"ALERTA: {a}")

    envios: list[dict] = []
    nomes_ausentes = 0
    for g in grupos:
        rel = carregar(None if g.lojas is None else set(g.lojas))
        pedido = "todas" if g.lojas is None else ",".join(sorted(g.lojas))
        if rel is None:
            log(f"[{pedido}] sem vendas com margem negativa nas lojas válidas (Rede Top/Preceiro): "
                f"nada enviado a {', '.join(g.emails)}")
            continue
        if g.lojas is not None:
            sem = sorted(g.lojas - {loja.codigo for loja in rel.lojas})
            if sem:
                log(f"[{pedido}] lojas sem margem negativa ou fora das bandeiras: {', '.join(sem)}")

        escopo, slug = _escopo(g, rel)
        html, toc = gerar_html(rel)
        html_path = OUTPUT_DIR / f"Margem_negativa_{slug}.html"
        pdf_path = OUTPUT_DIR / f"Margem_negativa_{slug}.pdf"
        html_path.write_text(html, encoding="utf-8")
        html_para_pdf(html_path, pdf_path, toc, f"{TITULO} - {escopo}")
        html_path.unlink(missing_ok=True)
        nomes_ausentes = max(nomes_ausentes, rel.nomes_ausentes)

        assunto = f"{TITULO} - {escopo}"
        modo = "todas" if g.lojas is None else ("unica" if len(rel.lojas) == 1 else "varias")
        aviso = None
        if modo_teste:
            assunto = f"[TESTE] {assunto}"
            aviso = f"Em produção este e-mail iria para: {', '.join(g.emails)}."
            para, bcc = teste, []
        else:
            para, bcc = g.emails, oculto
        corpo_html = montar_email(rel, escopo, modo, aviso)
        corpo = f'Segue em anexo o relatório "{TITULO}" ({escopo}).' + (f"\n\nENVIO DE TESTE. {aviso}" if aviso else "")

        log(f"[{pedido}] {escopo}: {toc[-1][2]} págs -> {pdf_path.name} | para: {', '.join(para)}")
        envios.append({
            "escopo": escopo, "para": para, "bcc": bcc, "assunto": assunto, "corpo": corpo, "corpo_html": corpo_html,
            "anexos": [str(pdf_path)], "modo_teste": modo_teste, "para_original": g.emails,
        })

    if nomes_ausentes:
        aviso = (f"{nomes_ausentes} produtos sem nome (exibidos como 'Produto <código>'). "
                 "Verifique o dim_produto.parquet na pasta de dimensões.")
        alertas.append(aviso)
        log(f"ALERTA: {aviso}")
    log(f"Concluído. {len(envios)} envios, {len(alertas)} alertas.")
    return {"modo_teste": modo_teste, "envios": envios, "alertas": alertas, "log": "\n".join(linhas)}
