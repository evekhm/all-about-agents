FROM gcr.io/cloud-sql-connectors/cloud-sql-proxy:2.14.3 AS proxy

FROM python:3.13-slim
WORKDIR /app
COPY --from=proxy /cloud-sql-proxy /usr/local/bin/cloud-sql-proxy
RUN pip install --no-cache-dir pg8000==1.31.2
COPY db/postgres /app/db/postgres
COPY services/db_setup/run_setup.py /app/run_setup.py
ENTRYPOINT ["python3", "-u", "/app/run_setup.py"]
