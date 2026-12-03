# ---- Stage 1: build the React UI ----
FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: the Python app (serves the API and the built UI) ----
FROM python:3.12-slim
# Hugging Face Spaces runs containers as user 1000, so create it and own the app folder.
RUN useradd -m -u 1000 user
ENV HOME=/home/user PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PATH=/home/user/.local/bin:$PATH \
    RUNTIME_DIR=/home/user/runtime \
    PORT=7860
WORKDIR /home/user/app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=user app/ app/
COPY --chown=user config/ config/
COPY --chown=user data/seed/ data/seed/
COPY --chown=user samples/ samples/
COPY --chown=user --from=ui /ui/dist frontend/dist
USER user
EXPOSE 7860
# Hugging Face uses port 7860; Render/Railway set $PORT themselves.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
