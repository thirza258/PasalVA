# The previous Dockerfile had two FROM lines — the pytorch base was silently
# discarded and only ollama/ollama survived, an image with no Python app server
# in it. Its CMD then pointed at `app.server:app`, but no `app` package exists.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    # Keep model weights on a mounted volume instead of re-downloading several
    # gigabytes on every container start.
    HF_HOME=/models

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential libsndfile1 ffmpeg curl gosu \
    && rm -rf /var/lib/apt/lists/*

ARG REQUIREMENTS=requirements-llm.txt

COPY requirements*.txt .

# CPU-only torch: only installed when full requirements.txt is explicitly targeted
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
RUN pip install --upgrade pip \
    && if [ "${REQUIREMENTS}" = "requirements.txt" ]; then \
         pip install --index-url "${TORCH_INDEX}" torch torchaudio; \
       fi \
    && pip install -r "${REQUIREMENTS}"

COPY backend/ /app/
COPY backend/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

RUN useradd --create-home --uid 1000 pasal \
    && mkdir -p /app/data /models \
    && chmod +x /usr/local/bin/docker-entrypoint.sh \
    && chown -R pasal:pasal /app /models
# The entrypoint starts as root only to fix named-volume ownership, then drops
# to the unprivileged `pasal` user via gosu.
ENTRYPOINT ["docker-entrypoint.sh"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
