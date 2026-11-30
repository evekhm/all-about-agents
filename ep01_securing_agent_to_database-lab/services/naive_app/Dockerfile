# Build context: the lab root (see cloudbuild.yaml)
FROM python:3.12-slim
WORKDIR /app
COPY services/naive_app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/agent/__init__.py services/agent/naive_agent.py services/agent/
COPY services/naive_app/ services/naive_app/
COPY db/postgres/01_schema_and_seed.sql db/postgres/
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1
CMD exec uvicorn services.naive_app.main:app --host 0.0.0.0 --port ${PORT:-8080}
