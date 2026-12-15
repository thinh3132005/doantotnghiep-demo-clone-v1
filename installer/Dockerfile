FROM node:22-bookworm-slim AS ui
WORKDIR /web
ARG FRONT=frontend
COPY ${FRONT}/package*.json ./
RUN npm ci --no-audit --no-fund
COPY ${FRONT}/ ./
ENV VITE_DEFAULT_SERVER_URL=http://127.0.0.1:15174
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=ui /web/dist ./static
COPY .martvi/ ./
RUN if [ -f manage.py ]; then sed -i 's|BASE_DIR.parent / ".local_github_db.sqlite3"|BASE_DIR.parent / "data" / "warehouse.sqlite3"|' config/settings.py; fi
EXPOSE 8000
CMD ["sh","start.sh"]
