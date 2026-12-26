FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    INSTANCE_NAME=web-01
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY demo/ ./demo/
COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY monitoring/ ./monitoring/
USER 10001:10001
EXPOSE 8001
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8001/health',timeout=2).close()"]
ENTRYPOINT ["python", "-m", "uvicorn"]
CMD ["demo.main:app", "--host", "0.0.0.0", "--port", "8001"]
