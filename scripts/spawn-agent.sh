#!/bin/bash
# spawn-agent.sh — Manually spawn a single agent container
# Usage: ./scripts/spawn-agent.sh <client_id> "Client Name" "Model" "Optional prompt"
#
# Example:
#   ./scripts/spawn-agent.sh demo-client "Demo Client" "GLM-5.1"

set -e

CLIENT_ID="${1:?Usage: spawn-agent.sh <client_id> <name> <model> [prompt]}"
CLIENT_NAME="${2:-$CLIENT_ID}"
MODEL="${3:-GLM-5.1}"
PROMPT="${4:-}"

# Load .env if exists
if [ -f .env ]; then
  set -a; source .env; set +a
fi

API_KEY="${HERMES_API_KEY:?HERMES_API_KEY not set — check .env}"
API_URL="${CELESTI_API_URL:-http://host.docker.internal:3000}"
AGENT_TOKEN="${AGENT_TOKEN:-$CLIENT_ID-token}"

CONTAINER="celesti-agent-$CLIENT_ID"

# Check if already running
if docker ps --format '{{.Names}}' | grep -q "^${CONTAINER}$"; then
  echo "Container ${CONTAINER} already running"
  exit 0
fi

# Remove old stopped container if any
docker rm -f "$CONTAINER" 2>/dev/null || true

echo "Spawning agent container: ${CONTAINER}"
echo "  Model: ${MODEL}"
echo "  API:   ${API_URL}"

docker run -d \
  --name "$CONTAINER" \
  --restart unless-stopped \
  -e CLIENT_ID="$CLIENT_ID" \
  -e HERMES_PROFILE="$CLIENT_ID" \
  -e HERMES_MODEL="$MODEL" \
  -e HERMES_PROVIDER="${HERMES_PROVIDER:-custom}" \
  -e HERMES_BASE_URL="${HERMES_BASE_URL:-https://pass.wafer.ai/v1}" \
  -e HERMES_API_KEY="$API_KEY" \
  -e CELESTI_API_URL="$API_URL" \
  -e AGENT_TOKEN="$AGENT_TOKEN" \
  -e GATEWAY_MODE=false \
  celesti-agent

echo "Container started: ${CONTAINER}"
echo "Health check: curl http://localhost:3001/health"
echo ""
echo "View logs: docker logs -f ${CONTAINER}"
echo "Stop:      docker stop ${CONTAINER}"
