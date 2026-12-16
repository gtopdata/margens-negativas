"""Envio do PDF por e-mail via webhook do n8n."""
from __future__ import annotations

import os
from pathlib import Path

import requests


def webhook_configurado() -> bool:
    return bool(os.getenv("N8N_WEBHOOK_URL", "").strip())


def enviar_pdf(pdf_path: Path, para: list[str], bcc: list[str], assunto: str, corpo: str, modo_teste: bool) -> None:
    """POST multipart ao n8n. O n8n monta o e-mail (To, BCC, assunto, corpo, anexo 'arquivo')."""
    url = os.environ["N8N_WEBHOOK_URL"].strip()
    headers = {}
    if token := os.getenv("N8N_WEBHOOK_TOKEN", "").strip():
        headers["Authorization"] = f"Bearer {token}"

    dados = {
        "para": ";".join(para),
        "bcc": ";".join(bcc),
        "assunto": assunto,
        "corpo": corpo,
        "modo_teste": "true" if modo_teste else "false",
    }
    with pdf_path.open("rb") as f:
        resp = requests.post(
            url, data=dados, headers=headers, timeout=120,
            files={"arquivo": (pdf_path.name, f, "application/pdf")},
        )
    resp.raise_for_status()
