FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    TZ=America/Sao_Paulo \
    DIM_DIR=/data/dimensao \
    FATO_DIR=/data/fato \
    OUTPUT_DIR=/data/output

RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium curl tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY assets ./assets
COPY main.py servidor.py ./

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -fs http://localhost:8000/saude || exit 1

CMD ["uvicorn", "servidor:app", "--host", "0.0.0.0", "--port", "8000"]
