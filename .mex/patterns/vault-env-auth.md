---
name: vault-env-auth
description: HashiCorp Vault token/ambient auth from VAULT_ADDR and VAULT_TOKEN, plus provider_read from KV and other logical paths.
triggers:
  - "vault"
  - "VAULT_TOKEN"
  - "VAULT_ADDR"
  - "provider_read"
  - "hvac"
edges:
  - target: patterns/add-bundle.md
    condition: when changing Vault provider/target registration
  - target: patterns/schema-doc-parity.md
    condition: when AuthKind or Secretfile auth shape changes
  - target: patterns/secretfile-authoring.md
    condition: when documenting Vault provider blocks in manifests
last_updated: 2026-11-23
---

# Vault environment authentication and KV sources

## Context
The HashiCorp Vault provider (`src/secretzero/providers/vault.py`) authenticates with HVAC and reads/writes KV (and other logical paths). Secretfile `auth` is modeled as `kind` plus `config`, but docs and examples also put `url`/`token` as siblings of `kind`.

## Steps
1. Flatten Secretfile auth with `flatten_vault_auth_config()` before constructing `VaultAuth` (nested `auth.config`, sibling fields, `address` alias, ignore provider `kind: vault`).
2. Treat `token`, `ambient`, and omitted kind as user/token auth: config token, then `VAULT_TOKEN` when set, then `~/.vault-token`, then `~/.vault_token`. Pass the resolved token into the HVAC client.
3. Keep AppRole as `auth.kind: approle` (must be a valid `AuthKind`).
4. `retrieve_secret` must accept `provider_read` extras (`path`, `name`, `mount_point`, `kind`, `engine`, `kv_version`, `**_`) so sync source resolution does not TypeError.
5. Normalize KV v2 paths (`secret/data/...`) and support cubbyhole/generic logical reads.

## Gotchas
- Pydantic `ProviderAuth` must use `extra="allow"` or sibling `url`/`token` fields are dropped before the provider sees them.
- `test_connection` must not read provider `kind: vault` as the auth method.
- `test_connection` must call `sys.read_seal_status()`, not `sys.read_health_status()`. hvac returns a dict only for HTTP 200 JSON. Health answers 429/472/473 on HA standby, DR secondary, and performance standby, so those nodes arrive as a `Response` and `.get` raises. Seal status is HTTP 200 on every node role. A sealed cluster (`sealed: true`) is not reachable.
- `VaultAuth.get_client()` should authenticate lazily; targets call `get_client()` after sync auth but CLI/token-info paths may not.
- Do not log or interpolate plaintext tokens into agent context; keep `${VAULT_TOKEN}` placeholders in docs.
- Optional target `config.field` (issue #70): merge one key into the KV map. KV v2 uses read + CAS (`cas=<version>`; `cas=0` on create). Prefer CAS over `kv.v2.patch` so policies only need read+create/update. Without `field`, behavior stays whole-path replace with `{"value": ...}`, except JSON object strings decode into KV fields. Optional `value_field` extracts a nested leaf. Lockfile ids use `path#field` when set. KV v1 field writes are last-writer-wins RMW (no CAS).

## Verify
- [ ] `tests/test_vault_provider.py` covers env auth, ambient, nested config, provider_read kwargs, KV v1, cubbyhole/generic, HA standby seal status, and a sealed node
- [ ] `tests/test_vault_kv_field.py` covers field merge + CAS, conflict fail-closed, no-field backward compat, retrieve leaf, field delete, and target ids
- [ ] `kind: approle` validates on `Secretfile`
- [ ] Example `examples/vault-kv-source.yml` documents `auth.kind: ambient` + `provider_read`
- [ ] Example `examples/vault-kv-fields.yml` documents multi-secret shared path via `field`

## Debug
- Auth failed with env set: dump flattened auth keys (never values); confirm `VAULT_ADDR` is the cluster URL and token is not empty.
- Source TypeError on unexpected kwargs: `retrieve_secret` must swallow `provider_read` extras.
- Wrong KV data: check mount_point and whether the path still includes `/data/`.

## Update Scaffold
- [ ] Update `.mex/ROUTER.md` if Vault auth/source behavior changed
- [ ] Keep `docs/user-guide/providers/vault.md` aligned with env/ambient + provider_read
