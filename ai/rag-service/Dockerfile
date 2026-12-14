FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir "fastapi>=0.115,<1" "uvicorn>=0.34,<1" "PyJWT[crypto]>=2.10,<3"
COPY ai/rag-service/app.py ai/rag-service/pipeline.py ai/rag-service/corpus.json ./
USER 10001:10001
EXPOSE 8103
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8103"]
