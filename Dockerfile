FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    FLIPSCOPE_HOST=0.0.0.0 \
    FLIPSCOPE_DATA_DIR=/data

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /data

VOLUME ["/data"]
EXPOSE 8765

CMD ["python", "server.py"]
