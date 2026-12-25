FROM python:3.12-slim
WORKDIR /app
COPY frontend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY frontend ./frontend
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 5000
CMD ["sh","-c","exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 2 --threads 4 frontend.app:app"]
