FROM python:3.12-slim
ENV OMP_THREAD_LIMIT=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HOME=/tmp
WORKDIR /service
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
COPY deploy/private/ocr/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && pip install --no-cache-dir --no-deps rapidocr-onnxruntime==1.4.4 && useradd --uid 10001 --create-home sport && mkdir /data && chown sport:sport /data
COPY --chown=sport:sport deploy/private/ocr/ ./
USER sport
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8787", "--workers", "1", "--no-access-log"]
