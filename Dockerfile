FROM node:24-bookworm-slim AS web
WORKDIR /src
RUN npm install -g pnpm@11.25.0
COPY frontend/ ./
RUN pnpm install --frozen-lockfile && pnpm build

FROM python:3.13-slim
WORKDIR /srv
ENV PYTHONPATH=/srv/backend PYTHONUNBUFFERED=1
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m radar && mkdir data && chown radar data
COPY backend/ backend/
COPY migrations/ migrations/
COPY alembic.ini .
COPY --from=web /src/dist frontend/dist
USER radar
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
