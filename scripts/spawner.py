#!/usr/bin/env python3
"""
Celesti Agent Spawner — auto-manages Docker containers per agent client.

Watches the `agent_clients` collection in PocketBase:
- Active clients without a container → spawn one
- Stopped clients with a container → stop it
- Removed clients → remove container

Usage:
  python3 scripts/spawner.py                    # Watch mode (continuous)
  python3 scripts/spawner.py --once              # Single check
  python3 scripts/spawner.py --spawn <client_id> # Force spawn one client
"""

import os, sys, json, subprocess, time, requests

PB_URL = os.environ.get("POCKETBASE_URL", "https://pb.celesti.app")
PB_EMAIL = os.environ.get("POCKETBASE_ADMIN_EMAIL", "")
PB_PASS = os.environ.get("POCKETBASE_ADMIN_PASSWORD", "")
CELESTI_API = os.environ.get("CELESTI_API_URL", "http://host.docker.internal:3000")
CHECK_INTERVAL = int(os.environ.get("SPAWNER_INTERVAL", "15"))
IMAGE_NAME = os.environ.get("AGENT_IMAGE", "celesti-agent")

# Wafer.ai config (defaults, can be overridden per-client)
DEFAULT_MODEL = os.environ.get("HERMES_MODEL", "GLM-5.1")
DEFAULT_PROVIDER = os.environ.get("HERMES_PROVIDER", "custom")
DEFAULT_BASE_URL = os.environ.get("HERMES_BASE_URL", "https://pass.wafer.ai/v1")
DEFAULT_API_KEY = os.environ.get("HERMES_API_KEY", "")

pb_token = ""

def log(msg):
    ts = time.strftime("%H:%M:%S")
    print(f"[spawner {ts}] {msg}", flush=True)

def auth_pocketbase():
    global pb_token
    try:
        resp = requests.post(
            f"{PB_URL}/api/collections/_superusers/auth-with-password",
            json={"identity": PB_EMAIL, "password": PB_PASS},
            timeout=10,
        )
        if resp.ok:
            pb_token = resp.json().get("token", "")
            log(f"Authenticated to PocketBase")
        else:
            log(f"Auth failed: {resp.status_code}")
    except Exception as e:
        log(f"Auth error: {e}")

def get_active_clients():
    """Get list of active agent_clients from PocketBase."""
    try:
        resp = requests.get(
            f"{PB_URL}/api/collections/agent_clients/records",
            params={"filter": 'status="active"', "perPage": 100},
            headers={"Authorization": pb_token},
            timeout=10,
        )
        if resp.ok:
            items = resp.json().get("items", [])
            return items
    except Exception as e:
        log(f"Get clients error: {e}")
    return []

def get_running_containers():
    """Get set of running celesti-agent container names."""
    try:
        result = subprocess.run(
            ["docker", "ps", "--filter", f"ancestor={IMAGE_NAME}", "--format", "{{.Names}}"],
            capture_output=True, text=True, timeout=10,
        )
        return set(result.stdout.strip().split("\n")) if result.stdout.strip() else set()
    except Exception:
        return set()

def spawn_container(client):
    """Spawn a Docker container for a client."""
    client_id = client.get("client_id", client.get("id", "unknown"))
    container_name = f"celesti-agent-{client_id}"
    model = client.get("agent_model", DEFAULT_MODEL)
    provider = client.get("agent_provider", DEFAULT_PROVIDER)

    # Determine base URL based on provider
    if provider == "custom" or provider == "wafer":
        base_url = DEFAULT_BASE_URL
    elif provider == "openrouter":
        base_url = "https://openrouter.ai/api/v1"
    else:
        base_url = "https://api.groq.com/openai/v1"

    agent_token = client.get("agent_token", "")

    cmd = [
        "docker", "run", "-d",
        "--name", container_name,
        "--restart", "unless-stopped",
        "-e", f"CLIENT_ID={client_id}",
        "-e", f"HERMES_PROFILE={client_id}",
        "-e", f"HERMES_MODEL={model}",
        "-e", f"HERMES_PROVIDER={provider}",
        "-e", f"HERMES_BASE_URL={base_url}",
        "-e", f"HERMES_API_KEY={DEFAULT_API_KEY}",
        "-e", f"CELESTI_API_URL={CELESTI_API}",
        "-e", f"AGENT_TOKEN={agent_token}",
        "-e", "GATEWAY_MODE=false",
        IMAGE_NAME,
    ]

    log(f"Spawning container for {client_id} ({model} via {provider})")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            log(f"Container {container_name} started: {result.stdout.strip()[:12]}")
        else:
            log(f"Spawn failed: {result.stderr.strip()}")
    except Exception as e:
        log(f"Spawn error: {e}")

def stop_container(client_id):
    """Stop and remove a container for a client."""
    container_name = f"celesti-agent-{client_id}"
    log(f"Stopping container {container_name}")
    try:
        subprocess.run(["docker", "stop", container_name], capture_output=True, timeout=15)
        subprocess.run(["docker", "rm", container_name], capture_output=True, timeout=15)
        log(f"Container {container_name} removed")
    except Exception as e:
        log(f"Stop error: {e}")

def run_once():
    """Single check cycle."""
    auth_pocketbase()
    if not pb_token:
        log("No PocketBase auth, skipping")
        return

    clients = get_active_clients()
    running = get_running_containers()

    client_ids = {c.get("client_id", c.get("id", "unknown")) for c in clients}

    # Spawn containers for active clients that don't have one
    for client in clients:
        cid = client.get("client_id", client.get("id", "unknown"))
        container_name = f"celesti-agent-{cid}"
        if container_name not in running:
            spawn_container(client)

    # Stop containers for clients that are no longer active
    for container_name in running:
        if container_name.startswith("celesti-agent-"):
            cid = container_name.replace("celesti-agent-", "")
            if cid not in client_ids:
                stop_container(cid)

    log(f"Check done: {len(client_ids)} active clients, {len(running)} running containers")

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""

    if mode == "--once":
        run_once()
        return

    if mode == "--spawn" and len(sys.argv) > 2:
        # Force spawn a specific client
        auth_pocketbase()
        cid = sys.argv[2]
        clients = get_active_clients()
        client = next((c for c in clients if c.get("client_id") == cid or c.get("id") == cid), None)
        if client:
            spawn_container(client)
        else:
            log(f"Client {cid} not found in active clients")
        return

    log(f"Spawner starting — watching every {CHECK_INTERVAL}s")
    while True:
        try:
            run_once()
        except KeyboardInterrupt:
            log("Shutting down")
            break
        except Exception as e:
            log(f"Loop error: {e}")
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
