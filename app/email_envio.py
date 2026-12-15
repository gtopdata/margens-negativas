"""Envio do PDF por e-mail via webhook do n8n, com trava de teste (EMAIL_TESTE)."""
from __future__ import annotations

import os
import re
from pathlib import Path

import requests


def _lista(valor: str | None) -> list[str]:
    """Aceita separadores ',' ';' ou quebra de linha; ignora vazios."""
    return [e.strip() for e in re.split(r"[,;\n]", valor or "") if e.strip()]


def destinatarios() -> tuple[list[str], bool]:
    """EMAIL_TESTE preenchido -> envia SÓ para ele. Vazio -> envia para EMAIL_ENVIO."""
    teste = _lista(os.getenv("EMAIL_TESTE"))
    if teste:
        return teste, True
    return _lista(os.getenv("EMAIL_ENVIO")), False


def enviar_pdf(pdf_path: Path, assunto: str, corpo: str) -> None:
    para, modo_teste = destinatarios()
    if not para:
        print("E-mail não enviado: defina EMAIL_ENVIO (ou EMAIL_TESTE) no .env.")
        return

    url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    if not url:
        print("E-mail não enviado: defina N8N_WEBHOOK_URL no .env.")
        return

    headers = {}
    if token := os.getenv("N8N_WEBHOOK_TOKEN", "").strip():
        headers["Authorization"] = f"Bearer {token}"

    dados = {
        "para": ";".join(para),
        "assunto": f"[TESTE] {assunto}" if modo_teste else assunto,
        "corpo": corpo,
        "modo_teste": "true" if modo_teste else "false",
    }
    with pdf_path.open("rb") as f:
        resp = requests.post(
            url, data=dados, headers=headers, timeout=120,
            files={"arquivo": (pdf_path.name, f, "application/pdf")},
        )
    resp.raise_for_status()
    print(f"Enviado ao n8n ({'MODO TESTE' if modo_teste else 'produção'}) para: {', '.join(para)}")
