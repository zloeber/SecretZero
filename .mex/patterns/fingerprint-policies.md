---
name: fingerprint-policies
description: Configurable secret fingerprint policies (standard, keyed, none) and verification states.
triggers:
  - "fingerprint policy"
  - "HMAC fingerprint"
  - "hashless lockfile"
  - "verification state"
edges:
  - target: patterns/schema-doc-parity.md
    condition: when changing Secretfile fingerprint fields
  - target: patterns/lockfile-state-parity.md
    condition: when changing how hashless targets appear as synced/pending/drift
  - target: patterns/mcp-server.md
    condition: when changing MCP status fingerprint exposure
last_updated: 2026-12-31
---

# Fingerprint Policies

## Context
Secret-value fingerprints are implemented in `src/secretzero/fingerprint.py` and persisted by `Lockfile.add_secret`. Secretfile / definition / variable hashes stay unkeyed SHA-256 via `Lockfile._hash_value` and are not secret-derived.

## Steps
1. Resolve policy with `resolve_fingerprint()` — per-secret override beats top-level `fingerprint`, then `defaults.fingerprint`, then `standard`.
2. Bind the Secretfile onto lockfiles (`Lockfile.bind_secretfile`) before `add_secret` / import.
3. For `keyed`, load the HMAC key from `SZ_FINGERPRINT_KEY`, `SZ_FINGERPRINT_KEY_FILE`, or `~/.config/secretzero/fingerprint.key`. Fail closed; never fall back to SHA-256.
4. For `none`, omit `hash` on save and store targets as `{"tracked": true}`.
5. Surface `fingerprint_policy` and `verification` on CLI JSON, MCP `sz_status`, and drift details. Omit fingerprints when policy is `none`.
6. Keep lockfile sync-state (`synced`/`pending`/`drift`) in `lockfile_state.py`. Hashless tracked targets are `synced` for provisioning, with verification usually `unknown`.

## Gotchas
- Absence of a fingerprint is not evidence that a value is unchanged.
- Do not compare a stored SHA-256 digest with an HMAC digest after a policy or `key_id` change; report `unknown` until the value can be re-fingerprinted.
- During HMAC key rotation, `SZ_FINGERPRINT_PREVIOUS_KEY` plus `SZ_FINGERPRINT_PREVIOUS_KEY_ID` may verify the old digest. A match is `verified` / `fingerprint_previous_key`; the next write must rewrite under the current key. Without the previous key, treat the stored HMAC as incomparable, not as a value change.
- Provider revisions are value-adjacent only for immutable versions (AWS Secrets Manager VersionId, Vault KV v2 current_version).
- Never put HMAC key material in Secretfile, lockfile, logs, or MCP payloads.

## Verify
- [ ] `uv run pytest tests/test_fingerprint_policy.py tests/test_lockfile.py tests/test_mcp_server.py`
- [ ] `task schema:update` after model changes
- [ ] Example `examples/fingerprint-policies.yml` still validates
