#!/bin/bash
set -e

echo "[entrypoint] Starting Celesti Agent Docker for client: ${CLIENT_ID:-unknown}"

# Export API key as OPENAI_API_KEY for Hermes custom provider resolution
export OPENAI_API_KEY="${HERMES_API_KEY}"

# Step 1: Bootstrap the Hermes Agent profile and config
/app/scripts/bootstrap-agent.sh

# Step 2: Start the agent bridge (polls control plane) in background
python3 /app/scripts/agent-bridge.py &
BRIDGE_PID=$!
echo "[entrypoint] Agent bridge started (PID: $BRIDGE_PID)"

# Step 3: Start Hermes Agent in gateway mode (if enabled)
if [ "${GATEWAY_MODE}" = "true" ]; then
  echo "[entrypoint] Starting Hermes Agent in gateway mode..."
  hermes gateway start --profile "${HERMES_PROFILE}" &
  GATEWAY_PID=$!
  echo "[entrypoint] Hermes gateway started (PID: $GATEWAY_PID)"
fi

# Health check server on port 3001
python3 -c "
import http.server, json, os, time
start_time = time.time()
class HC(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/health':
            uptime = int(time.time() - start_time)
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.end_headers()
            self.wfile.write(json.dumps({
                'status': 'running',
                'client_id': os.environ.get('CLIENT_ID','unknown'),
                'uptime_seconds': uptime,
                'bridge_pid': $BRIDGE_PID,
            }).encode())
        else:
            self.send_response(404)
            self.end_headers()
    def log_message(self, *args): pass
http.server.HTTPServer(('0.0.0.0', 3001), HC).serve_forever()
" &
HC_PID=$!
echo "[entrypoint] Health check on :3001 (PID: $HC_PID)"

# Wait for any process to exit
wait -n 2>/dev/null || wait
echo "[entrypoint] A process exited, shutting down..."
kill $BRIDGE_PID $HC_PID 2>/dev/null
wait
