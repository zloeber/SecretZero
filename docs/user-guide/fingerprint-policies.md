# Secret Fingerprint Policies

SecretZero can persist a fingerprint of each managed secret value in the lockfile. Fingerprints let later runs compare values without storing plaintext. They are also secret-derived metadata: anyone who can read a committed lockfile can try to guess predictable values offline.

Fingerprint policies let you choose how, or whether, those fingerprints are created.

This feature does not make any mode universally secure. It gives you an explicit tradeoff between comparison power and persisted secret-derived data.

## Policies

| Policy | What is persisted | Comparison | Main limitation |
|--------|-------------------|------------|-----------------|
| `standard` (default) | Unkeyed SHA-256 of the canonical secret value | Deterministic equality against the lockfile | Offline guessing of predictable secrets |
| `keyed` | HMAC-SHA256 using a protected key | Deterministic equality only with the same key | Useless for comparison if the key is lost; still sensitive if the key leaks with the lockfile |
| `none` | No secret-derived fingerprint | Provisioning, identity, and lifecycle stay tracked; value verification is usually `unknown` | Independent drift detection is limited unless a provider revision can be checked |

Existing Secretfiles keep `standard` behavior. Existing lockfiles that only contain `hash` fields remain readable and are treated as `standard`.

## Configuration

Global default:

```yaml
fingerprint:
  policy: standard   # standard | keyed | none
  key_id: default    # public identifier only; never the HMAC key
```

The illustrative `defaults.fingerprint` form is also accepted:

```yaml
defaults:
  fingerprint: none
```

Per-secret override (wins over every global default):

```yaml
secrets:
  - name: DATABASE_PASSWORD
    kind: static
    fingerprint: none

  - name: API_TOKEN
    kind: static
    fingerprint:
      policy: keyed
      key_id: prod-2026

  - name: GENERATED_SERVICE_KEY
    kind: random_password
    fingerprint: standard
```

### Precedence

Highest to lowest:

1. `secrets[].fingerprint`
2. top-level `fingerprint.policy` / `fingerprint.key_id`
3. `defaults.fingerprint`
4. built-in `standard`

Invalid policy names fail Secretfile validation.

## HMAC key management

Keyed fingerprints never store the HMAC key in `Secretfile.yml`, `.gitsecrets.lock`, MCP output, or ordinary logs.

Load order:

1. `SZ_FINGERPRINT_KEY`
2. `SZ_FINGERPRINT_KEY_FILE`
3. `~/.config/secretzero/fingerprint.key` when that file exists

If the policy is `keyed` and the key is missing, SecretZero fails closed. It does not fall back to unkeyed SHA-256.

Record only the public `key_id` in the lockfile. Rotate by changing the key and `key_id`, then re-sync or re-import while the secret value is available.

Optional rotation window:

- `SZ_FINGERPRINT_PREVIOUS_KEY`
- `SZ_FINGERPRINT_PREVIOUS_KEY_ID`

When the previous key and its `key_id` are configured, SecretZero can still verify a stored HMAC written under that previous identifier. A match is reported as `verified` with `verification_method: fingerprint_previous_key`, and the next successful write rewrites the fingerprint under the current key. If the previous key is not available, SecretZero reports verification as `unknown` rather than treating the old HMAC as comparable or as a value change.

Do not commit key files. `.gitignore` already excludes `.secretzero/fingerprint.key` and `*.fingerprint.key`.

## Lockfile representation

`standard` and `keyed` entries keep a `hash` field for compatibility. New writes also record:

- `fingerprint_policy`
- `fingerprint_algorithm` / `fingerprint_algorithm_version`
- `fingerprint_key_id` for keyed mode
- `verification` / `verification_method`
- optional `target_revisions` when a provider exposes immutable version metadata

`none` entries omit `hash` entirely. Targets are stored as tracked records, for example `{"tracked": true}`, never as empty or placeholder hashes.

Secretfile content hashes, definition hashes, and variable-context hashes remain unkeyed SHA-256. Those digests are not derived from secret values.

## Verification states

Absence of a fingerprint is not proof that a secret is unchanged.

| State | Meaning |
|-------|---------|
| `verified` | SecretZero has sufficient evidence that the expected value matches |
| `changed` | A known difference was detected |
| `unknown` | The current value cannot be independently verified |
| `unverified` | Provisioning or verification has not established a trustworthy comparison |

`standard` and `keyed` can reach `verified` by fingerprint comparison when the live value is retrievable.

`none` usually stays `unknown` after provisioning. SecretZero still tracks identity, destinations, timestamps, provenance, and sync state.

Provider revision IDs are used only when the provider version is immutable and identifies the stored object, currently AWS Secrets Manager `VersionId` and Vault KV v2 `current_version`. A matching revision is evidence that the provider object version is unchanged. File mtimes, Kubernetes `resourceVersion`, and write-only targets are not treated as value verification.

## Migration

- Reading a legacy lockfile never rewrites hashes by itself.
- Changing a secret from `standard` to `none` omits fingerprints on the next successful lockfile write for that secret.
- Changing to `keyed`, or rotating `key_id`, recomputes the HMAC only when the value is available. Otherwise verification stays `unknown` and the previous fingerprint is not reinterpreted as the new algorithm.
- SecretZero never silently discards a stored fingerprint or compares a SHA-256 digest with an HMAC digest.

## Agent and MCP behavior

Agents should distinguish:

- managed but not fingerprinted (`fingerprint_policy: none`)
- value verified (`verification: verified`)
- current value unknown (`verification: unknown`)
- detected change (`verification: changed`)

`sz_status` and `secretzero status --format json` omit fingerprints when the active policy is `none`, even if an older lockfile still contains a hash from before migration.

## Threat model and remaining limitations

- `standard` fingerprints support reconciliation and can enable offline guessing of low-entropy secrets by anyone who can read the lockfile.
- `keyed` fingerprints reduce that offline guessing exposure only while the HMAC key stays confidential and separate from the lockfile.
- `none` avoids persisted secret-derived fingerprints and therefore cannot independently prove that a later live value is the same value that was last synced, except where immutable provider revisions apply.
- Retrieving a live value to compare it still requires target read access. SecretZero does not print or persist that value merely to fingerprint it.
- Compromise of both the lockfile and the HMAC key restores offline guessing against keyed fingerprints.
- Hashless mode does not hide secret names, target paths, or provenance metadata.

See [Lockfile Version Control Policy](lockfile-version-control-policy.md) and the example manifest `examples/fingerprint-policies.yml`.
