# Dockerfile - the backend API. Same Python as CI; Node runs the shared game engine (sim/engine.mjs).
# Build: docker build -t proofstrike .
# Run:   docker run -p 127.0.0.1:8000:8000 --env-file .env -v "$PWD/models:/app/models" -v "$PWD/store:/app/store" proofstrike
# (model weights and the ledger store are not baked into the image: see .dockerignore)
FROM python:3.13-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 nodejs     && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
COPY . .
RUN useradd -m appuser && chown -R appuser /app
USER appuser
EXPOSE 8000
# 0.0.0.0 inside the container; publish it on 127.0.0.1 only (see the run line above): the API is meant for localhost
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
