# Fıratech backend: FastAPI + zamanlayıcı + model çıkarımı + kurum paneli (frontend/ statik olarak sunulur)
FROM python:3.11-slim

# LightGBM için OpenMP çalışma zamanı
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    VERI_DIZINI=/veri MODEL_DIZINI=/veri/modeller \
    FRONTEND_DIZINI=/app/frontend ASSETS_DIZINI=/app/assets
WORKDIR /app/backend

COPY backend/requirements.txt backend/requirements-ml.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# 1D-CNN gerekiyorsa:  docker compose build --build-arg ML_TORCH=1 backend
ARG ML_TORCH=0
RUN if [ "$ML_TORCH" = "1" ]; then \
      pip install --no-cache-dir -r requirements-ml.txt \
        --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple; \
    fi

COPY backend/ /app/backend/
COPY frontend/ /app/frontend/
COPY assets/ /app/assets/
RUN mkdir -p /veri/modeller
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/saglik')" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
