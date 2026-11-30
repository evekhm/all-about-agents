FROM python:3.13-slim
WORKDIR /app
COPY services/governed_app/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY services/agent services/agent
COPY services/governed_app services/governed_app
ENV PORT=8080
CMD ["uvicorn", "services.governed_app.main:app", "--host", "0.0.0.0", "--port", "8080"]
