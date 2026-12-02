# Outsea 生产镜像：Node 构建前端 -> Python 运行时托管 API + SPA
# 构建（仓库根目录执行）：docker build -f deploy/Dockerfile -t outsea .

FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/tsconfig.json frontend/vite.config.ts frontend/index.html ./
COPY frontend/src ./src
COPY frontend/public ./public
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OUTSEA_ENVIRONMENT=production \
    OUTSEA_HOST=0.0.0.0 \
    OUTSEA_PORT=8000 \
    OUTSEA_STATIC_DIR=/app/frontend-dist \
    OUTSEA_DATABASE_URL=sqlite:////data/outsea.db

WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt "psycopg[binary]>=3.2"

COPY backend/ ./
COPY --from=web /web/dist /app/frontend-dist

RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"

CMD ["python", "main.py"]
