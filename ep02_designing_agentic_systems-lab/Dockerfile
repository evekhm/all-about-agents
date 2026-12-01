FROM python:3.13-slim

# Install docker CLI so sandbox-runner can launch ephemeral --network=none containers
# against the mounted /var/run/docker.sock (never mounted into worker containers).
RUN apt-get update && apt-get install -y --no-install-recommends docker-cli \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY config ./config
COPY services ./services
COPY chaos ./chaos
COPY fixtures ./fixtures

RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir . pytest>=8.3.0
