# Fıratech Telegram botu (long polling)
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY bot/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot/ .
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin uygulama
USER uygulama
CMD ["python", "bot.py"]
