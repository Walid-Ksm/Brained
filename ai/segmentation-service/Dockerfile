FROM python:3.11-slim
WORKDIR /app
COPY ai/requirements-phase*.txt ai/
COPY ai/segmentation-service/requirements.txt ai/segmentation-service/
COPY services/mock-api/requirements.txt services/mock-api/
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r ai/segmentation-service/requirements.txt
COPY ai/brats.py ai/geometry.py ai/segmentation.py ai/
COPY ai/measures/ ai/measures/
COPY ai/segmentation-service/app.py ai/segmentation-service/
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8101
CMD ["python", "-m", "uvicorn", "app:app", "--app-dir", "ai/segmentation-service", "--host", "0.0.0.0", "--port", "8101"]
