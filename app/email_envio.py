"""Envio do PDF por e-mail via webhook do n8n."""
from __future__ import annotations

import os
from pathlib import Path

import requests
import urllib3


def _verificacao_ssl() -> bool | str:
    """N8N_CA_BUNDLE = caminho de um .pem com a CA que assina o certificado do n8n (recomendado).
    N8N_VERIFY_SSL=false desliga a verificação (último recurso, só em rede interna)."""
    if os.getenv("N8N_VERIFY_SSL", "true").strip().lower() in ("0", "false", "no", "nao", "não"):
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        return False
    return os.getenv("N8N_CA_BUNDLE", "").strip() or True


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
            url, data=dados, headers=headers, timeout=120, verify=_verificacao_ssl(),
            files={"arquivo": (pdf_path.name, f, "application/pdf")},
        )
    resp.raise_for_status()
