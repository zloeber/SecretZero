# Agent Onboarding

This guide gives AI agents a common, executable path for discovering, configuring,
validating, and operating SecretZero. It applies to Codex, Claude Code, Cursor,
Hermes, OpenClaw, VS Code, and generic MCP-compatible hosts.

## Common loop

1. **Discover the project**

   ```bash
   secretzero catalog --format json
   secretzero validate
   secretzero status --format json
   ```

2. **Identify credential requirements**

   Use manifest metadata and lockfile status. Do not read `.env`, `.szvar`, or credential
   files through an agent filesystem tool.

   ```bash
   secretzero list secrets --format json
   secretzero agent instructions --format json
   ```

3. **Generate or propose configuration**

   Add entries with `secretzero add` or edit `Secretfile.yml` according to
   `Secretfile.schema.json`. Use placeholders or `${VAR}` references, not plaintext literals.

   ```bash
   secretzero add api_key --kind random_string \
     --target provider=local,kind=file,path=.env,format=dotenv
   ```

4. **Validate before applying**

   ```bash
   secretzero validate
   secretzero sync --dry-run --plan --format json
   ```

5. **Request human involvement when required**

   ```bash
   secretzero agent sync --json
   secretzero agent sync --web
   ```

   Relay only instructions or the localhost URL. Never request that the user paste a secret
   value into chat.

6. **Execute permitted operations**

   The agent may use JSON status, dry-run, sync, rotate, and drift commands within its host
   permissions. MCP maintenance tools are available where configured.

7. **Verify**

   ```bash
   secretzero status --format json
   secretzero drift --format json
   ```

## Framework integration

| Host | Discovery | Bootstrap | Ongoing maintenance |
|---|---|---|---|
| Cursor | Repository instructions, `AGENTS.md`, CLI | CLI or API | MCP: `sz_status`, `sz_sync`, `sz_drift_check`, `sz_rotate` |
| Claude Code | Repository instructions, CLI | CLI or API | Generic MCP or CLI |
| Claude Desktop | Generated MCP config | CLI/API because MCP does not collect bootstrap values | MCP metadata tools |
| Codex | Repository instructions or generic MCP | CLI or API | Generic MCP or CLI |
| VS Code / GitHub Copilot | Generic MCP config or CLI | CLI or API | MCP or CLI |
| Hermes | Bundled SecretZero skills | `secretzero agent adopt` and `secretzero agent sync` | Agent or MCP tools |
| OpenClaw | Bundled SecretZero skills | `secretzero agent adopt` and `secretzero agent sync` | Agent or MCP tools |

These are integration options supported by current repository surfaces. This guide does not
claim a unique native integration when only generic MCP or CLI support exists.

### Cursor

```bash
secretzero mcp config generate --workspace . --format cursor -o .cursor/mcp.json
```

### Claude Desktop

Generate the Claude config shape and merge the `mcpServers.secretzero` block into the host
configuration described in [MCP Setup](mcp-setup.md).

### Hermes and OpenClaw

```bash
secretzero agent list --format json
secretzero agent adopt --dry-run --format json
secretzero agent adopt --preseed-lockfile --format json
```

Use the bundled [agent adopt skill](https://github.com/zloeber/SecretZero/blob/main/skills/secretzero-agent-adopt/SKILL.md).

## Authorization profiles

SecretZero does not currently enforce named authorization profiles. The mapping below
describes existing capabilities and should be used as an operational contract, not a security
boundary by itself.

| Profile | Intended authority | Existing operations |
|---|---|---|
| Inspect | Discover and validate metadata | `list`, `status`, `drift --dry-run`, `catalog`, `validate`, MCP status/discovery |
| Propose | Generate configuration and preview changes | `add`, manifest editing, `sync --dry-run`, `rotate --dry-run` |
| Apply | Execute authorized provisioning | `sync`, target writes, `agent sync` in authorized contexts |
| Maintain | Synchronize and rotate | `sync`, `rotate`, `drift`, lockfile refresh |

Actual enforcement comes from host process permissions, provider credentials, API keys,
network controls, `SZ_SANDBOX`, and provider identity policies. Adding a named profile as
documentation-only RBAC would provide no additional protection.

## MCP boundary

MCP is useful for discovery and ongoing metadata-only operations. It intentionally does not
collect plaintext bootstrap values or expose `agent sync` as a tool.

Use:

- MCP or CLI for `status`, `sync` dry-run or authorized reconcile, drift, and rotation.
- CLI or API for human-assisted bootstrap and `--web` seeding.
- `SZ_AGENT_MODE=true` in MCP and other agent processes.

