/**
 * migrate-agent-collections.js
 * 
 * Creates the `agent_clients` collection in PocketBase for tracking
 * per-user Hermes Agent containers.
 * 
 * Usage: node scripts/migrate-agent-collections.js
 * 
 * Fields:
 *   client_id       — Unique client identifier (matches store profile or user)
 *   agent_token     — Auth token for the agent bridge
 *   status          — active | stopped | error
 *   agent_model     — LLM model (default: GLM-5.1)
 *   agent_provider  — Provider: custom (wafer.ai), openrouter, groq
 *   container_name  — Docker container name
 *   container_id    — Docker container ID
 *   last_heartbeat  — Last heartbeat timestamp from bridge
 *   owner           — Relation to users collection
 *   store           — Relation to store_profiles collection
 */

const PB_URL = process.env.POCKETBASE_URL || 'https://pb.celesti.app';
const PB_EMAIL = process.env.POCKETBASE_ADMIN_EMAIL || 'ideapakpaphon@gmail.com';
const PB_PASS = process.env.POCKETBASE_ADMIN_PASSWORD || '';

async function main() {
  // Auth as admin
  const authRes = await fetch(`${PB_URL}/api/collections/_superusers/auth-with-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ identity: PB_EMAIL, password: PB_PASS }),
  });
  
  if (!authRes.ok) {
    console.error('Auth failed:', authRes.status, await authRes.text());
    process.exit(1);
  }
  
  const { token } = await authRes.json();
  console.log('Authenticated to PocketBase');
  
  // Check if collection already exists
  const listRes = await fetch(`${PB_URL}/api/collections`, {
    headers: { Authorization: token },
  });
  const collections = await listRes.json();
  
  if (collections.some(c => c.name === 'agent_clients')) {
    console.log('agent_clients collection already exists, skipping');
    return;
  }
  
  // Create the collection
  const createRes = await fetch(`${PB_URL}/api/collections`, {
    method: 'POST',
    headers: {
      Authorization: token,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      name: 'agent_clients',
      type: 'base',
      fields: [
        { name: 'client_id', type: 'text', required: true, min: 1, max: 100 },
        { name: 'agent_token', type: 'text', required: true, min: 8, max: 200 },
        { name: 'status', type: 'select', required: true, values: ['active', 'stopped', 'error'], maxSelect: 1 },
        { name: 'agent_model', type: 'text', max: 100 },
        { name: 'agent_provider', type: 'text', max: 50 },
        { name: 'container_name', type: 'text', max: 200 },
        { name: 'container_id', type: 'text', max: 200 },
        { name: 'last_heartbeat', type: 'date' },
        { name: 'owner', type: 'relation', collectionId: '_pb_users_auth_', maxSelect: 1 },
        { name: 'store', type: 'relation', collectionId: 'pbc_2460782429', maxSelect: 1 },
      ],
      listRule: '@request.auth.id != ""',
      viewRule: '@request.auth.id != ""',
      createRule: '@request.auth.id != ""',
      updateRule: '@request.auth.id = owner',
      deleteRule: '@request.auth.id = owner',
    }),
  });
  
  if (createRes.ok) {
    console.log('Created agent_clients collection');
  } else {
    console.error('Create failed:', createRes.status, await createRes.text());
    process.exit(1);
  }
  
  // Create a demo record
  const demoRes = await fetch(`${PB_URL}/api/collections/agent_clients/records`, {
    method: 'POST',
    headers: {
      Authorization: token,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      client_id: 'demo-client',
      agent_token: 'demo-agent-token-change-me',
      status: 'active',
      agent_model: 'GLM-5.1',
      agent_provider: 'custom',
      container_name: 'celesti-agent-demo-client',
    }),
  });
  
  if (demoRes.ok) {
    console.log('Created demo client record');
  } else {
    console.warn('Demo record failed (may already exist):', demoRes.status);
  }
  
  console.log('\nMigration complete!');
  console.log('Run the spawner to start containers: python3 scripts/spawner.py --once');
}

main().catch(console.error);
