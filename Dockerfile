# Một image dùng chung cho mọi service; mỗi container chọn module qua "command" trong docker-compose.yml
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN mkdir -p /app/data

# Chạy dưới user không phải root
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

CMD ["uvicorn", "gateway.app:app", "--host", "0.0.0.0", "--port", "9100"]
