# SecretZero

**Give AI agents capabilities, not custody of credentials.**

SecretZero is an open-source, declarative credential lifecycle and bootstrap layer for AI
agents, applications, and infrastructure. It helps teams define credential requirements,
provision or synchronize values across supported providers, track provenance and drift, and
manage rotation through one auditable workflow.

SecretZero complements existing secret stores and infrastructure; it does not replace them.
It interoperates with AWS Secrets Manager, Azure Key Vault, HashiCorp Vault, GitHub and
GitLab, Kubernetes, local files, and other supported destinations.

## Try the agent workflow

```bash
uv tool install -U "secretzero[all]"

# 1. Validate the project manifest
secretzero validate

# 2. Ask the agent-safe workflow what is missing or pending
secretzero agent sync --json

# 3. Let a human enter missing values through a one-time localhost form
secretzero agent sync --web

# 4. Verify resulting state
secretzero status --format json
secretzero drift --format json
```

For MCP hosts, generate a metadata-only stdio configuration:

```bash
uv tool install -U "secretzero[mcp]"
secretzero mcp config generate --workspace . --format cursor -o .cursor/mcp.json
```

MCP tools expose names, hashes, rotation and target state, provider identity metadata,
and errors. They do not accept reveal parameters or return plaintext credentials.
Agent bootstrap and human seeding remain CLI/API workflows.

## Why SecretZero

- **Agent-first bootstrap** — Discover pending credential requirements and receive structured
  acquisition instructions instead of asking an agent to handle raw credentials.
- **Secret-zero lifecycle** — Generate, seed, synchronize, verify, and rotate credentials.
- **Declarative and auditable** — Model requirements in `Secretfile.yml`; track state and
  provenance in a lockfile.
- **Interoperable** — Integrate with existing providers and targets rather than becoming a
  second source of truth.
- **Metadata-only agent operations** — MCP responses, `status`, agent sync JSON, and drift
  reports avoid plaintext credential values.
- **Human control preserved** — Manual values can be collected by a temporary localhost
  form or persistent web dashboard, outside model context.
- **Schema-driven** — Pydantic models and JSON Schema validate configuration across CLI,
  API, skills, and examples.

## How it works

```mermaid
flowchart LR
  A[Secretfile.yml] --> B[Schema validation]
  B --> C[Generators and providers]
  C --> D[Authorized targets]
  C --> E[.gitsecrets.lock metadata]
  F[CLI / API / MCP / Web] --> C
  D --> G[Status, drift, and rotation]
  G --> E
```

The architecture above represents the existing CLI/API/MCP orchestration surfaces. It does
not imply that SecretZero stores plaintext values itself or that MCP has a plaintext input
channel.

## Installation

```bash
# Full feature set
uv tool install -U "secretzero[all]"

# Minimal installation
uv tool install -U "secretzero"

# Targeted providers
uv tool install -U "secretzero[aws]"
uv tool install -U "secretzero[azure]"
uv tool install -U "secretzero[vault]"
uv tool install -U "secretzero[kubernetes]"
uv tool install -U "secretzero[mcp]"
```

## Quick start

```bash
# Create or add a manifest entry
secretzero create --template-type basic
secretzero add api_key --kind random_string \
  --target provider=local,kind=file,path=.env,format=dotenv

# Validate before mutation
secretzero validate
secretzero sync --dry-run

# Apply and verify
secretzero sync
secretzero status --format json
```

For an existing project, prefer `secretzero detect` or `secretzero discover --dry-run`
to inventory secret names and paths without placing plaintext values into agent context.

## Agent integration

Use one loop across CLI, API, and MCP:

1. Validate and inspect: `secretzero validate`, `secretzero status --format json`.
2. Detect pending work: `secretzero agent sync --json`.
3. For a human value, use `secretzero agent sync --web`; never paste the plaintext into chat.
4. For ongoing operations, use MCP `sz_status`, `sz_sync`, `sz_drift_check`, and `sz_rotate`.
5. Re-run status and drift checks after changes.

Framework support:

| Host | Recommended integration |
|---|---|
| Cursor | MCP config plus `AGENTS.md` / SecretZero skills |
| Claude Code / Claude Desktop | MCP config for metadata operations; CLI/API for bootstrap |
| Codex | Generic MCP or CLI commands plus repository instructions |
| VS Code / GitHub Copilot | Generic MCP config or CLI |
| Hermes / OpenClaw | Bundled adopt and agent skills |

See [Agent Onboarding](docs/agent-onboarding.md), [MCP Setup](docs/mcp-setup.md), and
[Agent Sync](docs/user-guide/agent-sync.md).

## Supported integrations

SecretZero has provider bundles for AWS, Azure, HashiCorp Vault, GitHub, GitLab, Jenkins,
Azure DevOps, Kubernetes, Vercel, Terraform Cloud, Infisical, Keeper, SOPS, git-crypt,
Ansible Vault, local files, and Entra Agent ID.

Use `secretzero catalog --format json` as the authoritative capability inventory.

## Security model

SecretZero separates model-visible metadata from plaintext credential handling:

- MCP tools are metadata-only and reject reveal parameters.
- `SZ_AGENT_MODE=true` blocks reveal and secret-bearing output paths in CLI operation.
- Lockfiles store fingerprints or provider revision metadata, not plaintext values.
- `SZ_SANDBOX=true` protects selected retrieval and mutation operations; overrides are explicit.
- Provider authentication, external provider authorization, and host-process isolation remain
  configuration and infrastructure responsibilities.

Read the complete [Security Model](docs/advanced/security/model.md). It explicitly distinguishes
guaranteed behavior, configuration-dependent behavior, and operational recommendations.

## Documentation

- [Installation and quick start](docs/getting-started/index.md)
- [Agent onboarding](docs/agent-onboarding.md)
- [MCP setup](docs/mcp-setup.md)
- [Secretfile reference](docs/user-guide/configuration/secretfile.md)
- [Provider catalog](docs/user-guide/providers/index.md)
- [Security model](docs/advanced/security/model.md)
- [Lockfile policy](docs/user-guide/lockfile-version-control-policy.md)

## Contributing

Read [development documentation](docs/contributing/index.md), use the repository's existing
`Taskfile.yml` workflows, and run the fast validation gate before handoff:

```bash
./scripts/agent.pre-commit.sh --mode fast --quiet
```

## License

Apache-2.0. See [LICENSE](LICENSE).
