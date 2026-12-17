"""Serviço HTTP que o n8n chama para gerar os relatórios e baixar os PDFs.

Endpoints
    GET  /saude              -> {"status": "ok"}
    POST /gerar              -> gera um PDF por destinatário e devolve o manifesto de envios
    GET  /arquivo?caminho=.. -> baixa um PDF gerado (somente dentro de OUTPUT_DIR)

Segurança: defina API_TOKEN no ambiente; o n8n envia o mesmo valor no cabeçalho X-API-Token.
Executar:  uvicorn servidor:app --host 0.0.0.0 --port 8000
"""
import os
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse

from app import config
from app.envios import gerar_envios

TOKEN = os.environ.get("API_TOKEN", "")

app = FastAPI(title="Margens negativas", docs_url=None, redoc_url=None)
_trava = threading.Lock()  # uma geração por vez


def autenticar(x_api_token: str = Header(default="")) -> None:
    if TOKEN and x_api_token != TOKEN:
        raise HTTPException(status_code=401, detail="Token inválido")


@app.get("/saude")
def saude() -> dict:
    return {"status": "ok"}


@app.post("/gerar", dependencies=[Depends(autenticar)])
def gerar() -> dict:
    if not _trava.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Já existe uma geração em andamento")
    try:
        resultado = gerar_envios()
    except Exception as e:
        raise HTTPException(status_code=500, detail={"erro": "falha ao gerar os relatórios", "log": str(e)[-3500:]})
    finally:
        _trava.release()
    resultado["log"] = resultado["log"][-3500:]
    return resultado


@app.get("/arquivo", dependencies=[Depends(autenticar)])
def arquivo(caminho: str = Query(...)) -> FileResponse:
    destino = Path(caminho).resolve()
    if config.OUTPUT_DIR.resolve() not in destino.parents or not destino.is_file():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")
    return FileResponse(destino, filename=destino.name)
