FROM python:3.11-slim

# xz-utils is REQUIRED — Hermes installer downloads Node.js as .tar.xz
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl git bash ca-certificates procps xz-utils nodejs npm \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps for agent bridge
RUN pip install --no-cache-dir requests pyyaml

# Install Hermes Agent via official script
RUN curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash

ENV HERMES_HOME=/app/.hermes
ENV PATH="/root/.local/bin:${PATH}"

RUN mkdir -p /app/.hermes /app/workdir /app/skills /app/scripts

WORKDIR /app

COPY scripts/entrypoint.sh /app/scripts/entrypoint.sh
COPY scripts/bootstrap-agent.sh /app/scripts/bootstrap-agent.sh
COPY scripts/agent-bridge.py /app/scripts/agent-bridge.py

RUN chmod +x /app/scripts/*.sh /app/scripts/*.py

# Health check port
EXPOSE 3001

ENTRYPOINT ["/app/scripts/entrypoint.sh"]
