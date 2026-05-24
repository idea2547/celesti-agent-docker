#!/usr/bin/env python3
"""
Celesti Agent Bridge — connects a per-user Hermes Agent to the Celesti control plane.

Runs as a background process inside the Docker container:
- POST /api/agent-bridge/status every N seconds (heartbeat)
- GET /api/agent-bridge/commands every N seconds (fetch pending commands)
- When commands arrive, runs them through Hermes Agent with STREAMING output
- Streams each chunk to agent_updates for real-time browser consumption

Env vars:
  CELESTI_API_URL  — Control plane URL (e.g., https://celesti.app)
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

def post_update(update_type: str, content: str, command_id: str = "", metadata: dict = None):
    """Post an update (stream chunk or final result) to canvas-updates."""
    try:
        payload = {
            "client_id": CLIENT_ID,
            "update_type": update_type,
            "content": content[:10000],
            "metadata": metadata or {},
            "timestamp": time.time(),
        }
        if command_id:
            payload["command_id"] = command_id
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
        log(f"Update post failed: {e}")

def execute_hermes_streaming(command_text: str, command_id: str):
    """
    Run a command through Hermes Agent CLI with streaming output.
    Each line of output is posted as a stream_delta update,
    and the full result is posted as agent_response when done.
    """
    log(f"Executing (streaming): {command_text[:80]}...")

    # Post "thinking" status
    post_update("stream_start", "", command_id, {"prompt": command_text[:200]})

    full_output = ""

    try:
        env = {**os.environ, "OPENAI_API_KEY": os.environ.get("HERMES_API_KEY", "")}
        proc = subprocess.Popen(
            ["hermes", "--profile", HERMES_PROFILE, "chat", "-q", command_text],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )

        # Read stdout line by line for streaming
        buffer = ""
        last_chunk_time = time.time()

        for line in proc.stdout:
            full_output += line
            buffer += line

            # Send chunks every ~200ms or when buffer gets big
            now = time.time()
            if now - last_chunk_time >= 0.2 or len(buffer) >= 500:
                post_update("stream_delta", buffer, command_id)
                buffer = ""
                last_chunk_time = now

        # Wait for process to finish
        proc.wait(timeout=120)

        # Send any remaining buffer
        if buffer:
            post_update("stream_delta", buffer, command_id)

        # Check stderr
        if not full_output and proc.stderr:
            stderr = proc.stderr.read()
            if stderr:
                full_output = f"Error: {stderr.strip()}"
                post_update("stream_delta", full_output, command_id)

    except subprocess.TimeoutExpired:
        full_output = "Error: Hermes Agent timed out (120s)"
        post_update("stream_delta", full_output, command_id)
        try:
            proc.kill()
        except:
            pass
    except Exception as e:
        full_output = f"Error: {e}"
        post_update("stream_delta", full_output, command_id)

    if not full_output.strip():
        full_output = "(no output)"

    # Post final result
    post_update("agent_response", full_output, command_id, {"model": "GLM-5.1", "provider": "wafer.ai"})
    log(f"Completed [{command_id}]: {full_output[:100]}...")

def process_command(cmd):
    """Execute a single command with streaming output."""
    cmd_id = cmd.get("id", "")
    cmd_type = cmd.get("command_type", "text")
    cmd_content = cmd.get("content", "")

    if cmd_id in processed_commands:
        return

    processed_commands.add(cmd_id)
    log(f"Processing command [{cmd_id}]: {cmd_content[:80]}...")

    # Update status to working
    try:
        requests.post(
            f"{API_URL}/api/agent-bridge/status",
            json={"client_id": CLIENT_ID, "status": "running", "is_working": True, "last_heartbeat": time.time(), "sessions_count": 0},
            headers={"X-Client-ID": CLIENT_ID, "X-Agent-Token": AGENT_TOKEN, "Content-Type": "application/json"},
            timeout=10,
        )
    except:
        pass

    # Execute with streaming
    execute_hermes_streaming(cmd_content, cmd_id)

    # Update status to idle
    try:
        requests.post(
            f"{API_URL}/api/agent-bridge/status",
            json={"client_id": CLIENT_ID, "status": "running", "is_working": False, "last_heartbeat": time.time(), "sessions_count": 0},
            headers={"X-Client-ID": CLIENT_ID, "X-Agent-Token": AGENT_TOKEN, "Content-Type": "application/json"},
            timeout=10,
        )
    except:
        pass

def main():
    log(f"Bridge starting — client: {CLIENT_ID}, api: {API_URL}")
    log(f"Polling every {POLL_INTERVAL}s, streaming output enabled")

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
