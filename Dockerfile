FROM node:24-trixie-slim AS node_runtime
FROM python:3.12-slim-trixie

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libstdc++6 curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=node_runtime /usr/local/bin/node /usr/local/bin/node
RUN node -e "if (process.versions.node.split('.')[0] !== '24') process.exit(1)"

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY templates/ ./templates/
COPY static/ ./static/
COPY run.py .

RUN mkdir -p /app/data /app/downloads

ENV PYTHONUNBUFFERED=1 \
    SITE_NAME=PuroClip \
    SITE_BADGE=HD \
    SITE_URL=

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
