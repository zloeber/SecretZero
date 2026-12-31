# SecretZero Security Model

This page distinguishes behavior implemented and tested by SecretZero from behavior that
depends on configuration, external providers, or operator process controls.

## Labels used here

- **Guaranteed behavior**: Implemented in the CLI/MCP/API surfaces and covered by tests.
- **Configuration-dependent behavior**: Requires an environment variable, provider setup,
  policy, or host integration.
- **Operational recommendation**: A best practice for reducing risk.

## MCP and model context

**Guaranteed behavior**

- MCP tools return metadata, counts, hashes, status, provider identity metadata, and errors.
- MCP tool schemas do not expose a plaintext reveal parameter.
- MCP response sanitization rejects forbidden secret-bearing keys.
- Generated MCP host environments set `SZ_AGENT_MODE=true` by default unless a project
  explicitly disables that setting.

**Configuration-dependent behavior**

- `SZ_WORKSPACE`, the manifest path, environment, and lockfile determine which project is
  inspected.
- `SZ_SANDBOX=true` may block `sz_sync` mutation unless
  `SZ_ALLOW_SYNC_IN_SANDBOX=true` is set.
- MCP providers still execute with credentials available to the MCP process.

**Operational recommendation**

- Run MCP with least-privilege provider credentials.
- Use a dedicated workspace and explicit allow/deny controls in the agent host.
- Do not enable secret-bearing CLI reveal modes in an agent process.

## Plaintext values

**Guaranteed behavior**

- `secretzero get --reveal` is blocked while `SZ_AGENT` or `SZ_AGENT_MODE` is active.
- Render and plaintext backup output paths are blocked in spill-safe agent mode.
- Agent sync JSON and MCP responses contain instructions and metadata, not generated
  plaintext values.
- The temporary `agent sync --web` form accepts values outside agent/model context.

**Configuration-dependent behavior**

- Plaintext values may exist in process memory, provider responses, generated target files,
  environment variables, or user-visible web forms depending on the selected workflow.
- Plaintext retrieval is possible outside agent mode only through an authorized
  `get --reveal` operation or a provider-specific integration.
- The persistent `secretzero web` dashboard is a separate human-operated surface with its
  own bootstrap token and network controls.

**Operational recommendation**

- Keep plaintext secret values out of prompts and agent logs.
- Use `SZ_AGENT_MODE=true` on agent hosts.
- Restrict shell history, process output, backup files, and target-file permissions.

## References and lockfiles

**Guaranteed behavior**

- Lockfiles track secret entries, timestamps, rotation state, target IDs, fingerprint policy,
  verification state, and provenance metadata.
- Fingerprint behavior is controlled by `none`, `standard`, or `keyed` policy.
- The standard lockfile fingerprint is a hash; keyed fingerprints use a keyed SHA/HMAC.
- Provider revision metadata and target provenance do not require plaintext values.

**Configuration-dependent behavior**

- A predictable value with the `standard` fingerprint policy may be susceptible to offline
  guessing, so higher-assurance workflows may use `keyed` or `none`.
- Lockfile location and environment profile determine which state file is read or written.

**Operational recommendation**

- Review whether lockfiles should be committed, ignored, or shared between CI and operator
  environments.
- Protect fingerprint keys and lockfiles from unauthorized modification.
- Reconcile lockfile state with provider state by using drift checks.

## Authentication and authorization

**Guaranteed behavior**

- Provider API operations use provider-specific authentication adapters.
- API-key authentication for the REST API uses timing-safe key comparison.
- CLI and API mutation operations share the same SyncEngine and provider targets.
- Provider identity policies can constrain provider actor metadata before matching targets.

**Configuration-dependent behavior**

- Provider credentials come from provider SDK defaults, environment variables, profiles,
  workload identity, or explicitly configured client authentication.
- API authentication and network exposure depend on deployment configuration.
- Provider actions are authorized by the provider account, role, policy, and external token.
- Named SecretZero authorization profiles are not yet an implemented RBAC subsystem.

**Operational recommendation**

- Use one identity per environment or trust boundary where possible.
- Prefer short-lived workload credentials.
- Enforce provider-side least privilege and audit provider mutations.
- Bind provider-backed targets to provider identity policies when the provider exposes stable
  actor metadata.

## Provisioning and mutation

**Guaranteed behavior**

- `sync --dry-run` and rotation dry-run paths report planned changes without applying them.
- Agent and MCP sync operations are non-interactive and do not prompt for secret values.
- MCP sync can be blocked in sandbox mode.
- Sync and drift operations have structured status and error reporting.

**Configuration-dependent behavior**

- `SZ_ALLOW_SYNC_IN_SANDBOX=true` deliberately overrides the MCP sandbox block.
- Provider capabilities determine whether a target can create, update, retrieve, or verify
  a value.
- External provider-side retention, deletion, and audit behavior are provider-dependent.

**Operational recommendation**

- Require dry-run/plan review in production.
- Separate apply approval from an agent's read-only inspection role.
- Review provider audit logs and lockfile provenance after synchronized changes.

## Compromised agent

No application can guarantee that a compromised agent is harmless. A compromised agent can
act with every credential and capability granted to its process and host.

Mitigations that depend on design and operations:

- Do not expose provider credentials or plaintext reveal permissions to routine agent hosts.
- Use dedicated, least-privilege identities.
- Keep MCP mutation guards enabled.
- Require human approval for provisioning or rotation where provider policy cannot do it.
- Monitor provider logs and SecretZero drift/rotation state.

## External-provider boundaries

SecretZero cannot guarantee the security behavior of AWS, Azure, Vault, GitHub, GitLab,
Kubernetes, or a local filesystem. Guarantees depend on provider authentication, encryption,
key management, retention, RBAC, audit logging, network policy, and availability.

