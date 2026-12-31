# Agent Ecosystem Demo

This reproducible walkthrough demonstrates an agent-safe SecretZero bootstrap.

## Scenario

A project has a `database_password` that can be generated, plus an external API key that
requires human acquisition. The agent must discover the pending work, propose configuration,
request human input outside chat, synchronize approved destinations, and verify state.

## Walkthrough

1. Show the manifest and validate it:

   ```bash
   secretzero validate
   secretzero list secrets --format json
   ```

2. Run the metadata-only agent workflow:

   ```bash
   secretzero agent sync --json
   ```

   Inspect `synced_secrets`, `pending_secrets`, `failed_secrets`, and `sync_results`.
   Do not print or reveal plaintext values.

3. Start human-assisted capture for manual values:

   ```bash
   secretzero agent sync --web
   ```

   Relay the complete `127.0.0.1` URL, but not any secret value.

4. Validate and preview the resulting targets:

   ```bash
   secretzero validate
   secretzero sync --dry-run --plan --format json
   ```

5. Reconcile only after approval:

   ```bash
   secretzero sync --format json
   secretzero status --format json
   secretzero drift --format json
   ```

6. Optionally demonstrate MCP with a metadata-only host:

   ```bash
   secretzero mcp config generate --workspace . --format generic
   ```

   MCP calls can inspect status, dry-run sync, rotate, discover, and check drift. They cannot
   collect plaintext bootstrap values.

## MCP response demonstration

Show that a status response contains names and state metadata but no secret values:

```bash
SZ_AGENT_MODE=true secretzero status --format json
```

Do not run `secretzero get --reveal` or `secretzero render` in the agent recording.

## Short video script

1. "A project needs credentials."
2. "The agent discovers dependencies and validates the manifest."
3. "SecretZero returns only pending names and acquisition instructions."
4. "The human enters any missing value in a local browser form."
5. "The agent previews the sync and applies only with authorization."
6. "Status and drift verify the result."
7. "The MCP host sees metadata, never plaintext."

