---
name: codebase-memory-metagit-integration
description: codebase-memory-mcp indexing, SecretZero overlays, MetaGit registry, discovery bindings, blast-radius CLI.
triggers:
  - "codebase-memory"
  - "cbm"
  - "secrets_overlay"
  - "metagit"
  - "discovery_bindings"
  - "blast-radius"
last_updated: 2026-12-31
---

# codebase-memory-mcp / MetaGit Integration

## Artifacts

| Path | Producer |
|------|----------|
| `.secretzero/discovery_bindings.json` | `secretzero discover` (non–dry-run with candidates) |
| `.secretzero/secrets_overlay.json` | `secretzero sync` and `secretzero get`, only when a `.secretzero` directory already exists (git work-tree sidecar preferred). `SZ_SECRETS_OVERLAY=1` creates it. `SZ_NO_SECRETS_OVERLAY=1` skips the write. |
| `~/.metagit.yml` (`secretzero.repos`) | Same emit path when `SZ_METAGIT_REGISTRY=1` |
| CBM graph index | `codebase-memory-mcp` cache (`~/.cache/codebase-memory-mcp/`), not a repo directory |

## CLI

- `secretzero cbm blast-radius --symbol <name>` — runs `codebase-memory-mcp cli trace_path --direction inbound`.
- `secretzero cbm index` — runs `codebase-memory-mcp cli index_repository`.
- `secretzero rotate --trigger-reindex` — after success, re-indexes the Secretfile directory with codebase-memory-mcp.

## Model

- Per-secret `process_tags` in `Secretfile.yml` flow into the overlay JSON for process filtering in graph tooling.
- codebase-memory-mcp indexes source, docs, and infrastructure. It does not ingest `secrets_overlay.json`; that file is SecretZero metadata for agents and MetaGit.

## Gotchas

- Do not `mkdir` `.secretzero` from sync, import, get, or other routine CLI commands. The overlay is only useful next to discovery bindings or an explicit overlay request. `secretzero import` does not emit the overlay.
- Never write `.gitnexus`. Reads of leftover `.gitnexus/discovery_bindings.json` are a migration fallback only.
- `SyncEngine.sync` always sets `secretfile_changed` to a bool. Gate overlay refresh on `bool(secretfile_changed)`, stored secrets, or cleaned orphans — `is not None` is true for every sync.
- When the Secretfile lives in a subdirectory, write `secrets_overlay.json` into the git work-tree `.secretzero` if that directory already exists. Do not create a second sidecar beside the manifest.
- Legacy `SZ_GITNEXUS_OVERLAY` / `SZ_NO_GITNEXUS_OVERLAY` still work as aliases.

## Verify

- [ ] `tests/test_code_intel.py` covers overlay and registry helpers.
- [ ] `secretzero cbm --help` lists `blast-radius` and `index`.
