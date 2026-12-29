# One image for every Python service; docker-compose.yml picks the command. The web app is built in stage 1.
FROM node:22-alpine AS web
WORKDIR /w
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
RUN python -c "import tomllib;print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > req.txt && pip install --no-cache-dir -r req.txt
COPY . .
COPY --from=web /w/dist apps/web/dist
RUN useradd -m app && mkdir -p var && chown -R app var
USER app
ENV PYTHONUNBUFFERED=1 MCP_HOST=0.0.0.0
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
