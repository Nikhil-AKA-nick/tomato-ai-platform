FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m tomato
COPY --chmod=0644 gateway.py ./
COPY --chmod=0644 tomato/*.py ./tomato/
COPY --chmod=0644 web/* ./web/
USER tomato
ENV FASTEMBED_CACHE_PATH=/home/tomato/models
RUN python -c "from tomato.ledger import Cache; Cache().lookup('build','refund policy',.96)"
CMD ["uvicorn","gateway:app","--host","0.0.0.0","--port","8000"]
