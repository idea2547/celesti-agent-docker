#!/usr/bin/env python3
"""
Migrate agent-related PocketBase collections.
Run: python3 scripts/pb-migrate.py

Creates:
  - agent_clients  — tracks per-user Hermes Agent containers
  - agent_commands — pending commands for agents to execute
  - agent_updates  — results and canvas updates from agents
"""

import os, sys, json, requests

PB_URL = os.environ.get("POCKETBASE_URL", "https://pb.celesti.app")
PB_EMAIL = os.environ.get("POCKETBASE_ADMIN_EMAIL", "")
PB_PASS = os.environ.get("POCKETBASE_ADMIN_PASSWORD", "")

def auth():
    r = requests.post(f"{PB_URL}/api/collections/_superusers/auth-with-password",
        json={"identity": PB_EMAIL, "password": PB_PASS}, timeout=15)
    r.raise_for_status()
    return r.json()["token"]

def collection_exists(token, name):
    r = requests.get(f"{PB_URL}/api/collections", headers={"Authorization": f"Bearer {token}"}, timeout=15)
    data = r.json()
    items = data.get("items", data) if isinstance(data, dict) else data
    return any(c["name"] == name for c in items)

def create_collection(token, data):
    r = requests.post(f"{PB_URL}/api/collections",
        json=data, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, timeout=15)
    if r.ok:
        print(f"  Created: {data['name']}")
    else:
        print(f"  Failed ({data['name']}): {r.status_code} {r.text[:200]}")

def main():
    if not PB_EMAIL or not PB_PASS:
        print("Set POCKETBASE_ADMIN_EMAIL and POCKETBASE_ADMIN_PASSWORD env vars")
        sys.exit(1)

    print("Authenticating...")
    token = auth()
    print("Authenticated!")

    # ── agent_clients ──────────────────────────────────
    if not collection_exists(token, "agent_clients"):
        create_collection(token, {
            "name": "agent_clients", "type": "base",
            "fields": [
                {"name": "client_id", "type": "text", "required": True, "min": 1, "max": 100},
                {"name": "agent_token", "type": "text", "required": True, "min": 8, "max": 200},
                {"name": "status", "type": "select", "required": True, "values": ["active", "stopped", "error"], "maxSelect": 1},
                {"name": "agent_model", "type": "text", "max": 100},
                {"name": "agent_provider", "type": "text", "max": 50},
                {"name": "container_name", "type": "text", "max": 200},
                {"name": "container_id", "type": "text", "max": 200},
                {"name": "last_heartbeat", "type": "date"},
                {"name": "owner", "type": "relation", "collectionId": "_pb_users_auth_", "maxSelect": 1},
            ],
            "listRule": '@request.auth.id != ""',
            "viewRule": '@request.auth.id != ""',
            "createRule": '@request.auth.id != ""',
            "updateRule": "@request.auth.id = owner",
            "deleteRule": "@request.auth.id = owner",
        })
    else:
        print("  agent_clients already exists, skipping")

    # ── agent_commands ─────────────────────────────────
    if not collection_exists(token, "agent_commands"):
        create_collection(token, {
            "name": "agent_commands", "type": "base",
            "fields": [
                {"name": "client_id", "type": "text", "required": True, "max": 100, "presentable": True},
                {"name": "command_type", "type": "select", "maxSelect": 1, "values": ["text", "voice", "canvas", "automation"]},
                {"name": "content", "type": "text", "required": True, "max": 10000},
                {"name": "metadata", "type": "json"},
                {"name": "status", "type": "select", "maxSelect": 1, "values": ["pending", "processing", "completed", "failed"]},
                {"name": "result", "type": "text", "max": 10000},
                {"name": "completed", "type": "date"},
            ],
            "listRule": '@request.auth.id != ""',
            "viewRule": '@request.auth.id != ""',
            "createRule": '@request.auth.id != ""',
            "updateRule": '@request.auth.id != ""',
            "deleteRule": '@request.auth.id != ""',
        })
    else:
        print("  agent_commands already exists, skipping")

    # ── agent_updates ──────────────────────────────────
    if not collection_exists(token, "agent_updates"):
        create_collection(token, {
            "name": "agent_updates", "type": "base",
            "fields": [
                {"name": "client_id", "type": "text", "required": True, "max": 100},
                {"name": "update_type", "type": "select", "maxSelect": 1, "values": ["response", "thinking", "tool_use", "tool_result", "error", "heartbeat"]},
                {"name": "content", "type": "text", "max": 10000},
                {"name": "metadata", "type": "json"},
            ],
            "listRule": '@request.auth.id != ""',
            "viewRule": '@request.auth.id != ""',
            "createRule": '@request.auth.id != ""',
            "updateRule": '@request.auth.id != ""',
            "deleteRule": '@request.auth.id != ""',
        })
    else:
        print("  agent_updates already exists, skipping")

    # ── Create demo client record ─────────────────────
    print("\nCreating demo client...")
    r = requests.post(f"{PB_URL}/api/collections/agent_clients/records",
        json={
            "client_id": "demo-client",
            "agent_token": "demo-agent-token-change-me",
            "status": "active",
            "agent_model": "GLM-5.1",
            "agent_provider": "custom",
            "container_name": "celesti-agent-demo-client",
        },
        headers={"Authorization": token, "Content-Type": "application/json"}, timeout=15)
    if r.ok:
        print("  Demo client created")
    else:
        print(f"  Demo client: {r.status_code} (may already exist)")

    print("\nMigration complete!")

if __name__ == "__main__":
    main()
