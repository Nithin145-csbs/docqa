# ---- DocQA backend (FastAPI) ----
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/app

WORKDIR /app
# Run as a non-root user; it owns /app/data where SQLite + Chroma live.
RUN useradd --create-home --home-dir /home/app app && mkdir -p /app/data && chown app:app /app/data

COPY requirements.txt .
RUN pip install -r requirements.txt

# Hosted ONNX builds can cache the model in the image; the local hash demo does not need it.
ARG PRELOAD_ONNX_MODEL=true
USER app
RUN if [ "$PRELOAD_ONNX_MODEL" = "true" ]; then \
      python -c "from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2; ONNXMiniLM_L6_V2()(['warm up'])"; \
    fi

COPY --chown=app:app app ./app

EXPOSE 8000
# Render (and most PaaS) tell us which port to use via $PORT.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
