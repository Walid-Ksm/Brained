FROM python:3.11-slim

WORKDIR /app
COPY services/mock-api/requirements.txt services/mock-api/requirements.txt
COPY ai/requirements-phase1.txt ai/requirements-phase1.txt
RUN pip install --no-cache-dir -r services/mock-api/requirements.txt
COPY services/mock-api/mock_api/ ./mock_api/
COPY ai/geometry.py ai/geometry.py
COPY ai/measures/ ai/measures/

ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "mock_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
