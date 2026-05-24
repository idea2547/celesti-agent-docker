# Celesti Agent Docker — Per-User Hermes Agent Containers

Run isolated Hermes Agent instances per client, connected to Celesti.app control plane.

## Architecture

```
┌─────────────────────────────────────┐
│  Docker Container (per client)      │
│                                     │
│  ┌──────────┐  ┌─────────────────┐  │
│  │Bootstrap │→│  Hermes Agent   │  │
│  │(profile) │  │  (GLM-5.1      │  │
│  └──────────┘  │  via wafer.ai) │  │
│                └────────┬────────┘  │
│  ┌──────────────────────┘         │  │
│  │  Agent Bridge (Python)         │  │
│  │  polls control plane ↔        │  │
│  └────────────────┬──────────────┘  │
└───────────────────┼─────────────────┘
                    │ HTTP
                    ▼
        ┌───────────────────┐
        │  Celesti.app      │
        │  /api/agent-bridge│
        │  + PocketBase     │
        └───────────────────┘
```

## Quick Start

### 1. Build the image

```bash
docker build -t celesti-agent .
```

### 2. Create an agent client in PocketBase

```bash
# Run the migration script to set up collections
node scripts/migrate-agent-collections.js
```

### 3. Run a single agent container

```bash
docker run -d \
  --name celesti-agent-demo \
  -e CLIENT_ID=demo-client \
  -e HERMES_PROFILE=demo-client \
  -e HERMES_MODEL=GLM-5.1 \
  -e HERMES_PROVIDER=custom \
  -e HERMES_BASE_URL=https://pass.wafer.ai/v1 \
  -e HERMES_API_KEY=wfr_your_key_here \
  -e CELESTI_API_URL=http://host.docker.internal:3000 \
  -e AGENT_TOKEN=your_agent_token \
  -e GATEWAY_MODE=false \
  celesti-agent
```

### 4. Or use Docker Compose

```bash
cp .env.example .env
# Edit .env with your keys
docker compose up -d
```

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `CLIENT_ID` | Yes | Unique client identifier |
| `HERMES_PROFILE` | Yes | Hermes profile name (per-client) |
| `HERMES_MODEL` | Yes | Model name (default: `GLM-5.1`) |
| `HERMES_PROVIDER` | Yes | `custom` (wafer.ai), `openrouter`, or `groq` |
| `HERMES_BASE_URL` | If custom | API base URL (e.g., `https://pass.wafer.ai/v1`) |
| `HERMES_API_KEY` | Yes | API key for the LLM provider |
| `CELESTI_API_URL` | Yes | Celesti control plane URL |
| `AGENT_TOKEN` | Yes | Auth token for agent bridge |
| `GATEWAY_MODE` | No | `true` to start Hermes gateway (default: `false`) |
| `BRIDGE_POLL_INTERVAL` | No | Seconds between bridge polls (default: `5`) |

## Multiple Clients (Scaling)

Use the spawner script to auto-manage containers per client:

```bash
# Auto-spawn: watches PocketBase agent_clients and manages containers
python3 scripts/spawner.py

# Or manually spawn a single container
./scripts/spawn-agent.sh <client_id> "Client Name" "GLM-5.1" "Your prompt"
```

## Deploying to a New Server

```bash
# Clone the repo
git clone https://github.com/your-org/celesti-agent-docker.git
cd celesti-agent-docker

# Copy and edit env file
cp .env.example .env
# Fill in your keys

# Build and run
docker compose up -d

# Check health
curl http://localhost:3001/health
```

## Connecting to Celesti Voice Agent

When a Celesti user enables "Agent Mode" in the voice widget:

1. Celesti API checks if a container exists for this client
2. If not, the spawner creates one
3. Voice commands are sent to `/api/agent-bridge/commands`
4. The container's bridge picks up commands, runs them through Hermes
5. Results are posted back and the voice agent reads them to the user

## Troubleshooting

- **Container restarts immediately**: Check `docker logs celesti-agent-demo` — usually API key issue
- **"Provider resolver returned empty API key"**: Key written to wrong .env location (must be profile .env)
- **Bridge can't reach API**: Use `host.docker.internal` not `localhost` for local dev on Mac
- **xz-utils missing**: Hermes installer needs it — already in Dockerfile
