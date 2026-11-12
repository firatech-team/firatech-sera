# Fıratech Telegram botu (long polling)
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY bot/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot/ .
CMD ["python", "bot.py"]
