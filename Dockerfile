FROM python:3.14-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

ENV PYTHONPATH=/app/src
ENV PYTHONUNBUFFERED=1
ENV STATE_FILE=/data/state.json

VOLUME ["/data"]

CMD ["python", "-m", "coolify_dockflare_sync"]
