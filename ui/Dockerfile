FROM node:22-bookworm-slim AS build
WORKDIR /src
COPY package.json tsconfig.json index.html ./
COPY src ./src
RUN npm install --no-audit --no-fund && npm run build
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend.py .
COPY --from=build /src/dist ./dist
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8080
CMD ["uvicorn","backend:app","--host","0.0.0.0","--port","8080"]
