"""Gera os relatórios localmente (sem enviar nada) e mostra o manifesto de envios.

Produção: o n8n chama o serviço (servidor.py) e envia os e-mails. Este script serve para testar.
"""
import sys

from app.envios import gerar_envios


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    resultado = gerar_envios()
    return 1 if resultado["alertas"] else 0


if __name__ == "__main__":
    sys.exit(main())
