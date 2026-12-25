FROM python:3.12-slim
WORKDIR /app
RUN mkdir -p /app/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
ENV BOT_DB_PATH=/app/data/bot.db
EXPOSE 8000
CMD ["sh","-c","exec uvicorn app.api:app --host 0.0.0.0 --port ${PORT:-8000}"]