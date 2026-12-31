# Agent Workflow for SecretZero (Monorepo)

This document guides AI coding agents and human contributors when working on **SecretZero** or using it within any repository.  
SecretZero is a **schema-driven** secrets-as-code tool with multiple integrated components: CLI, REST API (`secretzero-api`), skills framework, Pydantic models, lockfile engine, provider registry, Terraform modules, and documentation.

**Start every session** by reading `.mex/ROUTER.md` for current project state and active patterns.

## Core Principles (Apply Across All Sub-Projects)

- **Schema-driven development is mandatory**: All changes to configuration, validation, or behavior must flow through the Pydantic models in `src/secretzero/models.py` (or equivalent). Run `task schema:update` after any model changes to regenerate `Secretfile.schema.json` and keep CLI, API, skills, and examples in parity.
- **Absolute rule — SecretZero only, never secrets in context**: Agents must not consume secret values in LLM/tool context (no paste in chat, no reading `.env`/credential files into context, no `get --reveal` / `render` / value dumps). Use SecretZero end-to-end for discovery (metadata-only), authoring (placeholders), seeding (`agent sync --web`, `secretzero web`), sync, and audit. Canonical wording: `skills/secretzero/SKILL.md`.
- **Zero-leakage rule** (same mandate): Never request, receive, log, store, or allow plaintext secret values into any agent/LLM context, history, logs, or responses.
- **Feature parity**: Ensure new features (especially agentic capabilities) are implemented consistently in the CLI (`secretzero` command), the FastAPI REST API, the skills system, and any related sub-projects (Terraform, docs, .mex patterns).
- Prefer JSON output (`--json` for CLI, appropriate API endpoints) for machine-readable results.
- After model/schema changes, always update:
  - CLI handlers
  - API routers/endpoints
  - Skills documentation
  - Examples (`Secretfile.example.yml`, tests)
  - `.mex/` patterns and `ROUTER.md`

## Unified Agentic Secret-Zero Workflow

The project provides **one primary unified entrypoint** for secure secret bootstrapping that covers the **three agentic vectors** while maintaining full compatibility with all other SecretZero workflows (sync, rotate, drift, policy enforcement, audit, etc.).

**Primary command (CLI):**
```bash
secretzero agent sync --json [--web] [--dry-run] [--verbose]
```

Equivalent API usage (when the REST API is deployed):
- `POST /agent/sync` with JSON body `{ "dry_run", "web", "lockfile?", "sz_agent?" }` (same semantics as the CLI); poll `GET /agent/sync/web/{session_id}` after Vector 2.

### The Three Agentic Vectors

**Vector 1 – Agent instructs human (CLI-guided / human-seeded)**  
Agent receives rendered instructions and relays them to the human. Human performs actions and confirms.  
Best for environments where the human has direct access to consoles or local tools.

**Vector 2 – Secure human input via temporary local web UI**  
Agent triggers `--web` (or API equivalent). A localhost-only, one-time form collects values that are fed directly into the sync engine. Values never enter agent context or logs.

**Vector 3 – Fully automated**  
Provider authentication is sufficient (or `SZ_AGENT=true` is set). The workflow completes end-to-end with no human intervention. Failures are reported clearly in structured output.

**Universal Agent Loop (recommended for all three vectors):**
1. Call `secretzero agent sync --json` (or API equivalent).
2. Act on structured results (`pending_secrets`, `failed_secrets`, status).
3. For Vector 1: Present templated instructions.
4. For Vector 2: Trigger web UI and guide user safely.
5. For Vector 3: Proceed automatically.
6. Re-run until clean.
7. Only continue with downstream tasks once secret-zero state is resolved.

Full details now live in focused skills:
- `./skills/secretzero-agent/SKILL.md` for unified agentic/runtime workflows and vector handling.
- `./skills/secretzero-author/SKILL.md` for schema-compliant `Secretfile.yml` authoring and safe discovery-driven policy authoring.

### Entra Agent ID workflow extension

When authoring or syncing `kind: entra-agent-blueprint` secrets:
- Prefer `secretzero agent sync --json` first, then escalate to `--web` for sponsor/manual approval paths.
- Never expose Graph-generated client secret plaintext in agent output.
- Ensure Graph permissions are present before retry loops:
  - `AgentIdentityBlueprint.Create`
  - `AgentIdentityBlueprint.AddRemoveCreds.All`
  - `AgentIdentityBlueprint.UpdateAuthProperties.All`
  - `Application.ReadWrite.All`
  - `Directory.ReadWrite.All`

## Schema-Driven Development Mandate

- All configuration, validation rules, and agent behavior are defined in Pydantic models.
- After any model change → run `task schema:update`.
- This automatically keeps:
  - CLI argument parsing and output
  - FastAPI endpoints and OpenAPI spec
  - JSON Schema for IDEs and validation
  - Skills and example files
  - Tests and Terraform modules (where applicable)
- in sync. Never implement behavior directly in CLI or API without updating the core models first.

## Pre-Push / Pre-Merge Checklist (Monorepo-Wide)

Run these from the repository root **before any push or merge request**:

```bash
./scripts/agent.pre-commit.sh --mode full
```

- If `schema:update`, `lint:fix`, or `format` modifies files, the script exits with guidance. Commit those changes and re-run at least `task test` and `task security:scan`.
- Verify feature parity: Test changes through both CLI and API (if the API sub-component is active).
- Update `.mex/ROUTER.md` and any affected patterns in `.mex/patterns/`.

## End-of-Work Prompt

At the end of any coding work, run a fast local gate:

```bash
./scripts/agent.pre-commit.sh --mode fast --quiet
```

The gate runs `task docs:links` (lychee hyperlink check on `README.md` and `docs/`). For doc-only edits: `task docs:links`.

Before any push/merge, run the full gate:

```bash
./scripts/agent.pre-commit.sh --mode full
```

## Other Workflows (Beyond the Three Agentic Vectors)

SecretZero supports many additional workflows that agents should use when appropriate:
- Standard sync/rotate/drift/policy checks
- Provider-specific operations
- Audit log querying
- Graph visualization of secret dependencies
- Terraform integration for infrastructure secrets
- CI/CD secret injection

Always choose the most appropriate workflow; fall back to the unified `agent sync` only for secret-zero bootstrapping scenarios.

## Merge Requests / Pull Requests

- Include a clear description noting impacts on schema, CLI, API, skills, and any other sub-projects.
- Confirm schema-driven changes were validated with `task schema:update` and full tests.
- Reference updated documentation (`AGENTS.md`, `CLAUDE.md`, `SKILL.md`, docs/).

This ensures SecretZero remains secure, consistent, and maintainable across its entire monorepo surface.

<!-- codebase-memory:start -->
# codebase-memory-mcp — Code Intelligence

This project uses [codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp) for local code intelligence. Prefer its MCP tools, or the CLI (`codebase-memory-mcp cli …` / `secretzero cbm …`), to understand code, assess impact, and navigate safely.

Install (macOS / Linux):

```bash
curl -fsSL https://raw.githubusercontent.com/DeusData/codebase-memory-mcp/main/install.sh | bash
```

Index this repository after install, and again when the graph looks stale:

```bash
codebase-memory-mcp cli index_repository --repo-path "$(pwd)"
# or
secretzero cbm index
```

Use the project `name` from `codebase-memory-mcp cli list_projects` in later queries.

If the CBM MCP server or CLI is unavailable, say so and continue with source inspection. Do not block the task solely because the graph is missing.

## Always Do

- Before modifying a function, class, or method, run inbound `trace_path` (or `secretzero cbm blast-radius --symbol <name>`) and report callers / likely blast radius.
- Before committing, run `detect_changes` to see which symbols the current diff affects.
- Warn the user if impact analysis shows high fan-in or a risky public surface before proceeding with edits.
- When exploring unfamiliar code, use `search_graph` (and `semantic_query` when useful) instead of grepping first.
- When you need callers, callees, or a source snippet for one symbol, use `trace_path` and `get_code_snippet`.

## When Debugging

1. `search_graph` / `search_code` for the error, symptom, or symbol name
2. `trace_path` for callers and callees of the suspect function
3. `get_code_snippet` / `get_file_outline` to read the relevant source
4. For regressions: `detect_changes` against the working tree or `compare_graphs` between indexed snapshots

## When Refactoring

- CBM has no graph rename tool. Preview a rename with `search_graph` / `trace_path`, then edit source and tests; do not rely on a graph rewrite.
- Extracting or splitting: `trace_path` inbound and outbound, then `detect_changes` after the edit.
- After any refactor: `detect_changes` to verify only expected symbols moved.

## Never Do

- Never treat a missing CBM edge as proof that a caller does not exist; check coverage and source.
- Never ignore high-risk impact results.
- Never commit graph artifacts from `.codebase-memory/` unless the team has explicitly opted into sharing that snapshot.

## Tools Quick Reference

| Tool | When to use | CLI |
|------|-------------|-----|
| `search_graph` | Find symbols by name, semantics, or structure | `codebase-memory-mcp cli search_graph --project <name> --name-pattern '.*Handler.*'` |
| `trace_path` | Callers, callees, data flow, blast radius | `secretzero cbm blast-radius --symbol <name>` |
| `detect_changes` | Map the current git diff to affected symbols | `codebase-memory-mcp cli detect_changes --project <name>` |
| `query_graph` | Read-only Cypher-like graph queries | `codebase-memory-mcp cli query_graph --project <name> --query 'MATCH (f:Function) RETURN f.name LIMIT 5'` |
| `get_architecture` | Codebase overview | `codebase-memory-mcp cli get_architecture --project <name>` |
| `index_repository` | Build or refresh the graph | `secretzero cbm index` |

## Self-Check Before Finishing

Before completing any code modification task, verify:
1. Impact / inbound traces were checked for modified symbols when CBM was available
2. High-risk callers were updated or called out
3. `detect_changes` matches the expected edit scope when CBM was available
4. Direct dependents were updated

## CLI

| Task | Read this skill file |
|------|---------------------|
| Understand architecture / "How does X work?" | `.agents/skills/codebase-memory/cbm-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.agents/skills/codebase-memory/cbm-impact/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.agents/skills/codebase-memory/cbm-debugging/SKILL.md` |
| Tools, schema, and CLI reference | `.agents/skills/codebase-memory/cbm-guide/SKILL.md` |

<!-- codebase-memory:end -->
