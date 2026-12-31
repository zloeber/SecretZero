# Credential Dependency Visibility Proposal

This proposal documents current capabilities and identifies a bounded next step for
discovering how credentials, environments, applications, and agents relate.

## Existing capabilities

- `Secretfile.yml` declares secret names, generators, targets, variables, and profiles.
- `secretzero graph --format json` exports secret and target relationship nodes and edges.
- Lockfiles track target synchronization, revisions, verification, and provenance.
- Status and drift commands identify a secret's sync state and target drift.
- Provider identity policies can describe which provider actor may operate a target.

These surfaces provide the source facts needed for a credential-impact view. They do not
currently assert an application or agent-to-secret ownership inventory.

## Desired end state

An authorized operator should be able to answer:

- Which agent or application consumes a credential.
- Which environments and targets depend on a credential.
- Which consumers may be affected by rotation or revocation.
- Which consumers have drifted from declared configuration.
- Which changes are in blast radius before applying rotation.

## Missing model information

The existing manifest can express target relationships but does not require an explicit
consumer registry. A bounded implementation would add optional consumer records, for example:

```yaml
consumers:
  - name: support-agent
    kind: agent
    secrets: [support_api_key]
    environments: [production]
```

The exact Pydantic model, schema, and CLI/API shape should be approved before implementation.
Consumer declarations would remain optional and would not be inferred as proof of real usage.

## Scope

Phase 1:

- Reuse the existing graph model and lockfile state.
- Add optional consumer declarations to `Secretfile.yml`.
- Add `secretzero graph --format json` fields for consumer edges.
- Add a read-only impact/consumer query for manifests and lockfiles.

Phase 2:

- Integrate provider or deployment inventory signals where providers expose them.
- Add drifted-consumer summaries and environment-specific impact views.
- Add tests for transitive dependencies and stale declarations.

Not in scope:

- A full runtime ownership discovery engine.
- Provider-wide revocation or deployment tracing.
- An inference claim that a declared consumer is actively using a credential.

## Implementation gates

- Schema change only through Pydantic models.
- CLI, API, JSON Schema, docs, and examples updated together.
- No plaintext values enter graph nodes or lockfile metadata.
- Consumer declarations must be explicit; no network scanning by default.
- Impact output must distinguish declared, observed, and unknown relationships.

