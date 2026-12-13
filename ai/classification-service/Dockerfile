FROM brained-runtime
WORKDIR /classifier
COPY ai/classification-service/app.py ai/classification-service/model.py ./
EXPOSE 8102
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8102"]
