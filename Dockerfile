# Étape 1 : compiler l'interface React
FROM node:22-alpine AS interface
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Étape 2 : le serveur FastAPI, qui sert aussi l'interface compilée
FROM python:3.12-slim
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=interface /frontend/dist /app/frontend/dist
ENV MEDTWIN_DB=/data/medtwin.db PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8000
# La base de démonstration est créée au premier démarrage, avec des dates qui finissent ce jour-là.
CMD ["sh", "-c", "[ -f \"$MEDTWIN_DB\" ] || python -m app.init_demo; exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
