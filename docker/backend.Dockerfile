# Fıratech backend: FastAPI + zamanlayıcı + kurum paneli (frontend/ statik olarak sunulur)
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    VERI_DIZINI=/veri FRONTEND_DIZINI=/app/frontend ASSETS_DIZINI=/app/assets
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ /app/backend/
COPY frontend/ /app/frontend/
COPY assets/ /app/assets/
RUN mkdir -p /veri
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/saglik')" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
