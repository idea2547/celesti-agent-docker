#!/bin/bash
set -e

echo "[bootstrap] Setting up Hermes Agent profile: ${HERMES_PROFILE:-default}"

# Create profile if it doesn't exist
if ! hermes profile list 2>/dev/null | grep -q "${HERMES_PROFILE:-default}"; then
  hermes profile create "${HERMES_PROFILE:-default}"
  echo "[bootstrap] Created profile: ${HERMES_PROFILE:-default}"
fi

hermes profile use "${HERMES_PROFILE:-default}"

# ── Configure model and provider ──────────────────────────────────────
hermes config set model.default "${HERMES_MODEL:-GLM-5.1}"

if [ "${HERMES_PROVIDER}" = "custom" ] || [ "${HERMES_PROVIDER}" = "wafer" ]; then
  hermes config set model.provider "custom"
  hermes config set model.base_url "${HERMES_BASE_URL:-https://pass.wafer.ai/v1}"
  
  # CRITICAL: Write API key under model: section in config.yaml
  # Insert api_key line right after base_url line (which is under model:)
  CONFIG_FILE="${HERMES_HOME}/profiles/${HERMES_PROFILE}/config.yaml"
  
  # Use sed to insert api_key after the base_url line
  # Pattern: "  base_url: https://..." -> add "  api_key: wfr_..." on next line
  sed -i "/^  base_url:/a\\  api_key: ${HERMES_API_KEY}" "$CONFIG_FILE"
  
  # Verify it was written
  if grep -q "api_key: ${HERMES_API_KEY}" "$CONFIG_FILE"; then
    echo "[bootstrap] API key written to config.yaml under model:"
  else
    echo "[bootstrap] WARNING: Failed to write API key to config.yaml"
  fi
  
  echo "[bootstrap] Configured custom provider: ${HERMES_BASE_URL:-https://pass.wafer.ai/v1}"
else
  hermes config set model.provider "${HERMES_PROVIDER:-openrouter}"
  echo "[bootstrap] Configured provider: ${HERMES_PROVIDER:-openrouter}"
fi

# Also export OPENAI_API_KEY (Hermes reads this for custom providers as fallback)
export OPENAI_API_KEY="${HERMES_API_KEY}"

# Enable core toolsets
hermes tools enable terminal 2>/dev/null || true
hermes tools enable file 2>/dev/null || true
hermes tools enable web 2>/dev/null || true
hermes tools enable code_execution 2>/dev/null || true
hermes tools enable browser 2>/dev/null || true

echo "[bootstrap] Hermes Agent configured: ${HERMES_MODEL:-GLM-5.1} via ${HERMES_PROVIDER:-custom}"
echo "[bootstrap] Profile: ${HERMES_PROFILE:-default}"
echo "[bootstrap] Tools: terminal, file, web, code_execution, browser"
