# Agent Ecosystem Adoption Assessment and Plan

## Baseline assessment

### Existing capabilities that support the positioning

- A declarative `Secretfile.yml` model with Pydantic validation and a generated JSON Schema.
- `secretzero agent sync --json` for structured agent bootstrap, including pending and failed secret states.
- A localhost-only `secretzero agent sync --web` form for human-assisted value capture.
- Metadata-only MCP tools for status, sync, rotation, drift, and discovery.
- `SZ_AGENT_MODE` spill guards that block plaintext reveal and secret-bearing output in agent contexts.
- Lockfile provenance, fingerprints, target revisions, rotation history, and sync identity metadata.
- Agent instructions and adoption skills for Hermes, OpenClaw, and generic agent hosts.
- Provider identity policies and sandbox controls for governed mutations.
- REST API parity for sync, status, agent sync, rotation, drift, and graph operations.

### Claims that need qualification

- SecretZero complements secret stores; it is not a drop-in replacement for Vault, AWS Secrets Manager, Infisical, or other backends.
- MCP's "never returns plaintext" guarantee applies to the exposed MCP tools, not every process used by the host or every SecretZero CLI mode.
- `SZ_SANDBOX` blocks specific commands and can be explicitly overridden. It is not a general isolated execution environment.
- Lockfiles can contain provider metadata and fingerprints, but must not be described as containing plaintext values.
- Compliance features provide workflow support and evidence structures; they do not certify an environment for SOC 2 or ISO 27001.
- Local discovery is not a guarantee that every secret is found. Candidate output must be reviewed as metadata and then placed into the manifest.

### Onboarding friction

- The README lead with "secrets as code" and the "madness" phrase, which is not the clearest first message for agent-platform maintainers.
- The docs index includes multiple competing analogies instead of one primary positioning.
- There is no single agent onboarding guide that maps Codex, Claude Code, Cursor, Hermes, OpenClaw, and generic MCP hosts.
- Framework support is uneven: CLI/API skills and generic MCP setup are common; first-party harness-specific setup exists only where the repository provides it.
- MCP setup is comprehensive but bootstrap and human seeding are intentionally outside MCP, which should be explained in a common agent loop.

### Security documentation gaps

- `docs/advanced/security/index.md` linked topics but did not explain the end-to-end secret lifecycle or agent threat model.
- MCP response guarantees were described across setup pages, but not consolidated into a security model.
- The existing docs did not clearly classify guaranteed, configuration-dependent, and operational behaviors.
- Authorization profiles and compromised-agent behavior need explicit mapping and limits.

### Broken or stale documentation

- Root and docs index contain duplicated product messaging and outdated examples.
- Existing docs refer to "API key authentication" and old schema shapes in some sections; commands must continue to be checked against live CLI help.
- The enterprise microsite is a waitlist site and is separate from the main MkDocs documentation.

## Baseline test result

Before changes, the unit suite collected 1,393 tests. It stopped after 643 passes on
`tests/test_file_target_validation.py::TestFileTargetValidation::test_validate_non_writable_directory`
because the test assumes `/root` is unwritable, while the baseline environment executes as root.
This is an environment-sensitive baseline failure and was not changed as part of the positioning work.

## Implementation stages

1. Add a common agent onboarding guide and authorization-profile mapping.
2. Add a comprehensive security model.
3. Rework README and package/documentation metadata around the central agent message.
4. Update the enterprise website hero and call to action.
5. Add a reproducible agent workflow demo and dependency-visibility proposal.
6. Build docs and the website, run tests and link checks, then report remaining issues.

## Distribution opportunities

Potential communities for eventual maintainer-led sharing:

- AI agent framework maintainers and MCP developer communities.
- Infrastructure-as-code and GitOps communities.
- AWS, Azure, HashiCorp, Kubernetes, GitHub Actions, and GitLab operator communities.
- DevOps and platform engineering communities.
- Open-source secret-management and security tooling communities.
- Python and FastAPI developer communities.

External publication and community outreach were not performed.

