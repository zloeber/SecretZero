---
name: vault-kv-field
description: Optional Vault KV target config.field for single-key merge with KV v2 CAS (issue #70).
triggers:
  - "vault field"
  - "VaultKVTarget"
  - "kv field"
  - "CAS"
  - "issue 70"
edges:
  - target: patterns/vault-env-auth.md
    condition: when changing Vault auth or provider_read
  - target: patterns/schema-doc-parity.md
    condition: when documenting new target config keys
last_updated: 2026-12-31
---

# Vault KV optional `field` (path key ownership)

## Context
`VaultKVTarget` previously always replaced the whole KV map (scalars as `{"value": ...}`). Consumers that need several named keys at one path (TLS `chain`/`key`, API `id`/`secret`) need per-key ownership.

## Steps
1. Accept optional `config.field` on `kind: kv` / `vault_kv`.
2. **store + field (v2):** read current version (`InvalidPath` → empty + `cas=0`); set `data[field]`; write with `cas=<version>`. On `PreconditionFailed`, return `False` (fail closed).
3. **store + field (v1):** read-modify-write without CAS (document last-writer-wins).
4. **store without field:** keep prior whole-replace behavior (no CAS). Decode JSON object strings from SyncEngine back into KV fields. Honor optional `value_field` by writing the extracted leaf under `value`.
5. **retrieve + field:** return `data.get(field)` so status/drift hash the leaf. Without `field`, optional `value_field` returns that dot path; otherwise return the map.
6. **delete + field:** pop key; delete metadata when map empty.
7. **target id:** `vault/kv/<path>#<field>` when field is set (`SyncEngine._build_target_id`).
8. Prefer read+CAS over `kv.v2.patch` (patch capability is often missing from policies).

## Gotchas
- Do not use `cas=0` on an existing path — Vault treats that as create-only.
- Terraform export emits `data_json` with the field key but cannot CAS-merge; multi-field TF paths still need care.
- SyncEngine may JSON-encode dict payloads before store. Decode those strings in the Vault target; field mode then writes the named leaf when the decoded object contains that key.
- Do not collapse a retrieved `{"value": ...}` map to a scalar; existing status/drift tests expect the map when `field` is unset.

## Verify
- [ ] `tests/test_vault_kv_field.py` passes
- [ ] Docs: `docs/user-guide/targets/vault.md`, `docs/schema.md`
- [ ] Example: `examples/vault-kv-fields.yml`

## Update Scaffold
- [ ] `.mex/ROUTER.md` Current Project State
- [ ] `.mex/patterns/INDEX.md`
