FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m tomato
RUN mkdir -p /app/tomato /app/web
COPY gateway.py /app/
COPY tomato/*.py /app/tomato/
COPY web/* /app/web/
RUN chmod 0755 /app /app/tomato /app/web && chmod 0644 /app/gateway.py /app/tomato/*.py /app/web/*
USER tomato
ENV FASTEMBED_CACHE_PATH=/home/tomato/models PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1
RUN DATABASE_URL=sqlite:// python -c "from pathlib import Path; from tomato.ledger import Cache; import gateway, tomato.worker; assert Path('web/index.html').read_bytes(); Cache().lookup('build','refund policy',.96)"
CMD ["uvicorn","gateway:app","--host","0.0.0.0","--port","8000"]
