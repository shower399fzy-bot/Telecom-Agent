FROM python:3.11-slim AS backend
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY vendor/NanoHarness ./vendor/NanoHarness
COPY app ./app
RUN uv sync --locked --no-dev
ENV PATH="/app/.venv/bin:$PATH"

FROM node:24-bookworm-slim AS frontend-build
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM nginx:stable-alpine AS web
COPY --from=frontend-build /web/dist/ /usr/share/nginx/html/
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf