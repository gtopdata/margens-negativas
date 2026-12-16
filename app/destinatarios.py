"""Quem recebe o quê: lê dim_email_relatorio.parquet e agrupa por recorte de lojas."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import pandas as pd

from app.config import ARQUIVO_DIM_EMAIL, RELATORIO_EMAIL

TODAS = None  # recorte "somatório de todas as lojas"
_EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")


@dataclass
class Grupo:
    """Conjunto de pessoas que recebe exatamente o mesmo relatório."""
    lojas: frozenset[int] | None    # None = todas as lojas
    emails: list[str]


def _lista(valor: str | None) -> list[str]:
    """Aceita separadores ',' ';' ou quebra de linha; ignora vazios."""
    return [e.strip().lower() for e in re.split(r"[,;\n]", valor or "") if e.strip()]


def email_teste() -> list[str]:
    return _lista(os.getenv("EMAIL_TESTE"))


def email_oculto() -> list[str]:
    return _lista(os.getenv("EMAIL_OCULTO"))


def _limpa_email(bruto: object) -> str | None:
    """Minúsculas, tira espaços e lixo nas pontas (ex.: 'fulano@x.com.br]'); None se inválido."""
    e = re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", str(bruto).strip().lower())
    return e if _EMAIL_RE.match(e) else None


def _lojas_da_pessoa(filtros: list[str]) -> frozenset[int] | None:
    """'F007' -> 7. Qualquer 'F' sem número = todas as lojas (vale mais que os códigos específicos)."""
    lojas: set[int] = set()
    for f in filtros:
        dig = re.sub(r"\D", "", str(f))
        if not dig:
            return TODAS
        lojas.add(int(dig))
    return frozenset(lojas)


def carregar_grupos() -> tuple[list[Grupo], list[str]]:
    """Devolve (grupos, avisos). Só linhas com RELATORIO = 'ACOMPANHAMENTO MARGEM'."""
    df = pd.read_parquet(ARQUIVO_DIM_EMAIL)
    df = df[df["RELATORIO"].astype(str).str.strip().str.upper() == RELATORIO_EMAIL]

    avisos: list[str] = []
    por_pessoa: dict[str, list[str]] = {}
    for bruto, filtro in zip(df["EMAIL"], df["FILTRO"]):
        email = _limpa_email(bruto)
        if email is None:
            avisos.append(f"E-mail inválido ignorado: {bruto!r}")
            continue
        if str(bruto).strip().lower() != email:
            avisos.append(f"E-mail corrigido: {str(bruto).strip()!r} -> {email!r}")
        por_pessoa.setdefault(email, []).append(str(filtro))

    # Quem está no oculto já recebe tudo em BCC: não entra como destinatário.
    ocultos = set(email_oculto())
    por_recorte: dict[frozenset[int] | None, list[str]] = {}
    for email, filtros in por_pessoa.items():
        if email in ocultos:
            continue
        por_recorte.setdefault(_lojas_da_pessoa(filtros), []).append(email)

    grupos = [Grupo(lojas=k, emails=sorted(v)) for k, v in por_recorte.items()]
    # todas as lojas primeiro, depois por menor código de loja
    grupos.sort(key=lambda g: (g.lojas is not None, sorted(g.lojas or [])))
    return grupos, avisos
