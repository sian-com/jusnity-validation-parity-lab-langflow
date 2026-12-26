FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY recorder.py ./
USER nobody
CMD ["python", "recorder.py"]
