"""Gera o relatório 'Margem negativa por loja' e envia a cada destinatário o recorte das suas lojas.

Fonte dos destinatários: data/input/dim_email_relatorio.parquet (RELATORIO = 'ACOMPANHAMENTO MARGEM').
Trava de segurança: com EMAIL_TESTE preenchido no .env, TUDO vai só para esse e-mail.
"""
import hashlib
import sys

from app.config import OUTPUT_DIR
from app.dados import carregar
from app.destinatarios import Grupo, carregar_grupos, email_oculto, email_teste
from app.email_envio import enviar_pdf, webhook_configurado
from app.pdf import html_para_pdf
from app.relatorio import gerar_html

TITULO = "Margem negativa por loja"


def _escopo(g: Grupo, rel) -> tuple[str, str]:
    """(rótulo para assunto/corpo, trecho do nome do arquivo)."""
    if g.lojas is None:
        return "Todas as lojas", "todas_as_lojas"
    if len(rel.lojas) == 1:
        l = rel.lojas[0]
        return f"Loja {l.codigo} {l.nome}", f"loja_{l.codigo}"
    cods = "_".join(l.codigo for l in rel.lojas)
    if len(cods) > 40:
        cods = f"{len(rel.lojas)}_lojas_" + hashlib.md5(cods.encode()).hexdigest()[:8]
    return f"{len(rel.lojas)} lojas", f"lojas_{cods}"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    grupos, invalidos = carregar_grupos()
    teste, oculto = email_teste(), email_oculto()
    modo_teste = bool(teste)
    enviar = webhook_configurado()

    print("=" * 70)
    print(f"MODO: {'TESTE -> tudo vai somente para ' + ', '.join(teste) if modo_teste else 'PRODUÇÃO'}")
    print(f"BCC (oculto): {', '.join(oculto) if oculto and not modo_teste else '-'}")
    print(f"Envio ao n8n: {'ativo' if enviar else 'DESLIGADO (N8N_WEBHOOK_URL vazio): só gera os PDFs'}")
    print(f"Recortes de relatório a gerar: {len(grupos)}")
    for a in invalidos:
        print(f"  ALERTA: {a}")
    print("=" * 70)

    alertas: list[str] = list(invalidos)
    nomes_ausentes = 0
    for g in grupos:
        rel = carregar(None if g.lojas is None else set(g.lojas))
        pedido = "todas" if g.lojas is None else ",".join(sorted(g.lojas))
        if rel is None:
            print(f"[{pedido}] sem vendas com margem negativa nas lojas válidas (Rede Top/Preceiro): nada enviado a {', '.join(g.emails)}")
            continue
        if g.lojas is not None:
            sem = sorted(g.lojas - {l.codigo for l in rel.lojas})
            if sem:
                print(f"[{pedido}] lojas sem margem negativa ou fora das bandeiras: {', '.join(sem)}")

        escopo, slug = _escopo(g, rel)
        html, toc = gerar_html(rel)
        html_path = OUTPUT_DIR / f"Margem_negativa_{slug}.html"
        pdf_path = OUTPUT_DIR / f"Margem_negativa_{slug}.pdf"
        html_path.write_text(html, encoding="utf-8")
        html_para_pdf(html_path, pdf_path, toc, f"{TITULO} - {escopo}")
        html_path.unlink(missing_ok=True)
        nomes_ausentes = max(nomes_ausentes, rel.nomes_ausentes)

        assunto = f"{TITULO} - {escopo}"
        corpo = f"Segue em anexo o relatório \"{TITULO}\" ({escopo})."
        if modo_teste:
            assunto = f"[TESTE] {assunto}"
            corpo += f"\n\nENVIO DE TESTE. Em produção iria para: {', '.join(g.emails)}"
            para, bcc = teste, []
        else:
            para, bcc = g.emails, oculto

        print(f"[{pedido}] {escopo}: {toc[-1][2]} págs -> {pdf_path.name} | para: {', '.join(para)}")
        if not enviar:
            continue
        try:
            enviar_pdf(pdf_path, para, bcc, assunto, corpo, modo_teste)
        except Exception as e:  # um recorte com falha não impede os demais
            msg = f"Falha ao enviar '{escopo}' para {', '.join(para)}: {e}"
            alertas.append(msg)
            print(f"   ALERTA: {msg}")

    if nomes_ausentes:
        print(f"Atenção: {nomes_ausentes} produtos sem nome (exibidos como 'Produto <código>'). "
              f"Verifique o dim_produto.parquet na pasta de dimensões.")
    print(f"Concluído. Alertas: {len(alertas)}")
    if alertas:  # o n8n lê o código de saída 1 e este bloco para avisar por e-mail
        print("=== ALERTAS ===")
        for a in alertas:
            print(f"- {a}")
    return 1 if alertas else 0


if __name__ == "__main__":
    sys.exit(main())
