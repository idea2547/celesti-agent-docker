#!/usr/bin/env python3
"""
Celesti Agent Bridge — connects a per-user Hermes Agent to the Celesti control plane.

Runs as a background process inside the Docker container:
- POST /api/agent-bridge/status every N seconds (heartbeat)
- GET /api/agent-bridge/commands every N seconds (fetch pending commands)
- When commands arrive, runs them through Hermes Agent and posts results

Env vars:
  CELESTI_API_URL  — Control plane URL (e.g., https://celesti.app or http://host.docker.internal:3000)
  CLIENT_ID        — This container's client identifier
  AGENT_TOKEN      — Auth token (matches agent_clients.agent_token in PocketBase)
  BRIDGE_POLL_INTERVAL — Seconds between polls (default: 5)
  HERMES_PROFILE   — Hermes profile name (default: default)
"""

import os, sys, json, time, subprocess, threading, requests

API_URL = os.environ.get("CELESTI_API_URL", "http://host.docker.internal:3000")
CLIENT_ID = os.environ.get("CLIENT_ID", "unknown")
AGENT_TOKEN = os.environ.get("AGENT_TOKEN", "")
POLL_INTERVAL = int(os.environ.get("BRIDGE_POLL_INTERVAL", "5"))
HERMES_PROFILE = os.environ.get("HERMES_PROFILE", "default")

# Track processed command IDs to avoid re-executing
processed_commands = set()

def log(msg):
    ts = time.strftime("%H:%M:%S")
    print(f"[bridge {ts}] {msg}", flush=True)

def post_status():
    """Send heartbeat + status to control plane."""
    try:
        payload = {
            "client_id": CLIENT_ID,
            "status": "running",
            "is_working": False,
            "last_heartbeat": time.time(),
            "sessions_count": 0,
        }
        requests.post(
            f"{API_URL}/api/agent-bridge/status",
            json=payload,
            headers={
                "X-Client-ID": CLIENT_ID,
                "X-Agent-Token": AGENT_TOKEN,
                "Content-Type": "application/json",
            },
            timeout=10,
        )
    except Exception as e:
        log(f"Status post failed: {e}")

def get_commands():
    """Fetch pending commands from control plane."""
    try:
        resp = requests.get(
            f"{API_URL}/api/agent-bridge/commands",
            headers={
                "X-Client-ID": CLIENT_ID,
                "X-Agent-Token": AGENT_TOKEN,
                "Content-Type": "application/json",
            },
            timeout=10,
        )
        if resp.ok:
            data = resp.json()
            return data.get("commands", [])
    except Exception as e:
        log(f"Get commands failed: {e}")
    return []

def execute_hermes(command_text: str) -> str:
    """Run a command through Hermes Agent CLI and return the output."""
    try:
        result = subprocess.run(
            ["hermes", "--profile", HERMES_PROFILE, "chat", "-q", command_text],
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "OPENAI_API_KEY": os.environ.get("HERMES_API_KEY", "")},
        )
        output = result.stdout.strip()
        if not output and result.stderr:
            output = f"Error: {result.stderr.strip()}"
        return output or "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Hermes Agent timed out (120s)"
    except Exception as e:
        return f"Error: {e}"

def post_result(command_id: str, result: str):
    """Post command execution result back to control plane."""
    try:
        payload = {
            "client_id": CLIENT_ID,
            "update_type": "agent_response",
            "content": result[:5000],
            "metadata": {"command_id": command_id},
            "timestamp": time.time(),
        }
        requests.post(
            f"{API_URL}/api/agent-bridge/canvas-updates",
            json=payload,
            headers={
                "X-Client-ID": CLIENT_ID,
                "X-Agent-Token": AGENT_TOKEN,
                "Content-Type": "application/json",
            },
            timeout=10,
        )
    except Exception as e:
        log(f"Result post failed: {e}")

def process_command(cmd):
    """Execute a single command and post the result."""
    cmd_id = cmd.get("id", "")
    cmd_type = cmd.get("command_type", "text")
    cmd_content = cmd.get("content", "")

    if cmd_id in processed_commands:
        return

    processed_commands.add(cmd_id)
    log(f"Processing command [{cmd_id}]: {cmd_content[:80]}...")

    # Execute through Hermes Agent
    result = execute_hermes(cmd_content)
    log(f"Result [{cmd_id}]: {result[:100]}...")

    # Post result back
    post_result(cmd_id, result)

def main():
    log(f"Bridge starting — client: {CLIENT_ID}, api: {API_URL}")
    log(f"Polling every {POLL_INTERVAL}s")

    tick = 0
    while True:
        try:
            # Send heartbeat every 3rd tick
            if tick % 3 == 0:
                post_status()

            # Check for commands
            commands = get_commands()
            if commands:
                for cmd in commands:
                    threading.Thread(
                        target=process_command, args=(cmd,), daemon=True
                    ).start()

            tick += 1
        except KeyboardInterrupt:
            log("Shutting down...")
            break
        except Exception as e:
            log(f"Main loop error: {e}")

        time.sleep(POLL_INTERVAL)

if __name__ == "__main__":
    main()
