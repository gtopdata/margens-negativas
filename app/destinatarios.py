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
    lojas: frozenset[str] | None    # códigos com 3 dígitos ('007'); None = todas as lojas
    emails: list[str]


def _lista(valor: str | None) -> list[str]:
    """Aceita separadores ',' ';' ou quebra de linha; ignora vazios."""
    return [e.strip().lower() for e in re.split(r"[,;\n]", valor or "") if e.strip()]


def email_teste() -> list[str]:
    return _lista(os.getenv("EMAIL_TESTE"))


def email_oculto() -> list[str]:
    return _lista(os.getenv("EMAIL_OCULTO"))


def _email_valido(bruto: object) -> str | None:
    """Minúsculas e sem espaços nas pontas. NÃO corrige lixo no meio/fim: inválido devolve None."""
    e = str(bruto).strip().lower()
    return e if _EMAIL_RE.match(e) else None


def _lojas_da_pessoa(filtros: list[str]) -> frozenset[str] | None:
    """'F007' -> '007' (tira só a letra, mantém os zeros). 'F' sem número = todas as lojas."""
    lojas: set[str] = set()
    for f in filtros:
        dig = re.sub(r"\D", "", str(f))
        if not dig:
            return TODAS
        lojas.add(dig.zfill(3))
    return frozenset(lojas)


def carregar_grupos() -> tuple[list[Grupo], list[str]]:
    """Devolve (grupos, invalidos). Só linhas com RELATORIO = 'ACOMPANHAMENTO MARGEM'.
    `invalidos` descreve cada e-mail malformado, que fica de fora (sem quebrar os demais)."""
    df = pd.read_parquet(ARQUIVO_DIM_EMAIL)
    df = df[df["RELATORIO"].astype(str).str.strip().str.upper() == RELATORIO_EMAIL]

    invalidos: list[str] = []
    por_pessoa: dict[str, list[str]] = {}
    for bruto, filtro in zip(df["EMAIL"], df["FILTRO"]):
        email = _email_valido(bruto)
        if email is None:
            lojas = _lojas_da_pessoa([filtro])
            alvo = "todas as lojas" if lojas is None else "loja(s) " + ", ".join(sorted(lojas))
            invalidos.append(f"E-mail inválido {str(bruto).strip()!r} (FILTRO {str(filtro).strip()}): "
                             f"não receberá o relatório de {alvo}")
            continue
        por_pessoa.setdefault(email, []).append(str(filtro))

    # Quem está no oculto já recebe tudo em BCC: não entra como destinatário.
    ocultos = set(email_oculto())
    por_recorte: dict[frozenset[str] | None, list[str]] = {}
    for email, filtros in por_pessoa.items():
        if email in ocultos:
            continue
        por_recorte.setdefault(_lojas_da_pessoa(filtros), []).append(email)

    grupos = [Grupo(lojas=k, emails=sorted(v)) for k, v in por_recorte.items()]
    # todas as lojas primeiro, depois por menor código de loja
    grupos.sort(key=lambda g: (g.lojas is not None, sorted(g.lojas or [])))
    return grupos, invalidos
