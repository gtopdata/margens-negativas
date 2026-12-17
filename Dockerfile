FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    DIM_DIR=/data/dimensao \
    FATO_DIR=/data/fato \
    OUTPUT_DIR=/data/output \
    REFERENCE_DIR=/data/reference

RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY assets ./assets
COPY main.py .

CMD ["python", "main.py"]
