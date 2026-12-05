FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir "httpx>=0.28"
COPY services/vpc_verify/run_verify.py /app/run_verify.py
CMD ["python", "/app/run_verify.py"]
