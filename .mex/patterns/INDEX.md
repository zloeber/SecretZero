# Pattern Index

Lookup table for all pattern files in this directory. Check here before starting any task — if a pattern exists, follow it.

| Pattern | Use when |
|---------|----------|
| [agent-sync.md](agent-sync.md) | Changing unified `agent sync` / `POST /agent/sync` (three vectors, CLI+API parity) |
| [agent-adopt.md](agent-adopt.md) | `secretzero agent list` / `agent adopt` / Hermes-OpenClaw install bootstrap |
| [agent-instructions-report.md](agent-instructions-report.md) | `secretzero agent instructions` pending/all report output |
| [add-bundle.md](add-bundle.md) | Adding a provider/generator/target through bundle manifest registration |
| [add-cli-command.md](add-cli-command.md) | Adding or changing `secretzero` CLI commands/options |
| [add-secret.md#task-add-a-simple-secret](add-secret.md#task-add-a-simple-secret) | Adding a standard secret definition to `Secretfile.yml` |
| [add-secret-wizard.md](add-secret-wizard.md) | `secretzero add` / `new` walkthrough and `POST /secrets` |
| [add-secret.md#task-add-a-template-secret](add-secret.md#task-add-a-template-secret) | Adding a template-backed multi-field secret |
| [aws-json-target-format.md](aws-json-target-format.md) | Changing AWS `ssm_parameter` / `secrets_manager` structured JSON target behavior or docs |
| [backup-cli-workflow.md](backup-cli-workflow.md) | Changing `secretzero backup create` / `backup restore` defaults, encryption mode, or environment fan-out |
| [docs-entrypoint-parity.md](docs-entrypoint-parity.md) | Updating `README.md` and `docs/index.md` together for install/onboarding/agent-skill guidance |
| [docs-links-lychee.md](docs-links-lychee.md) | `task docs:links` / lychee config for README and `docs/` hyperlink checks |
| [gitlab-bundle-extension.md](gitlab-bundle-extension.md) | GitLab variables, `project: auto`, `gitlab_group_variable`, `gitlab_project_token` generator |
| [codebase-memory-metagit-integration.md](codebase-memory-metagit-integration.md) | codebase-memory-mcp indexing, `secrets_overlay`, MetaGit registry, discovery bindings, blast-radius CLI |
| [debug-sync.md](debug-sync.md) | Diagnosing sync failures across config/provider/generator/target boundaries |
| [file-target-tfvars.md](file-target-tfvars.md) | Local `file` target `format: tfvars` for Terraform `.tfvars` assignment files |
| [fingerprint-policies.md](fingerprint-policies.md) | Secret fingerprint policies (`standard` / `keyed` / `none`) and verification states |
| [lockfile-import.md](lockfile-import.md) | Changing `secretzero import` / `run_lockfile_import` (hashes, status parity, import provenance) |
| [lockfile-state-parity.md](lockfile-state-parity.md) | Changing synced/pending/drift target-state logic across web/graph/CLI surfaces |
| [lockfile-sync-identity.md](lockfile-sync-identity.md) | Extending lockfile operator/CI identity metadata or sync provenance |
| [mcp-server.md](mcp-server.md) | Native `secretzero-mcp` server, tool parity, spill guards |
| [optional-extra-import-guards.md](optional-extra-import-guards.md) | Guard extras-only SDK imports so bare installs can load the CLI |
| [pythonpath-shadow-guard.md](pythonpath-shadow-guard.md) | Caller-injected PYTHONPATH shadowing bundled deps (pydantic) at import |
| [schema-doc-parity.md](schema-doc-parity.md) | Any schema/model/config-surface change requiring schema+docs+examples parity |
| [security-scan-remediation.md](security-scan-remediation.md) | Reproducing and fixing `task security:scan` / `pip-audit` / `bandit` failures and keeping pre-commit in sync |
| [deps-upgrade.md](deps-upgrade.md) | `task deps:upgrade` / `deps:upgrade:verify` — lock refresh, pyproject floor sync, full QA gate |
| [sz-agent-mode-spill-guard.md](sz-agent-mode-spill-guard.md) | `SZ_AGENT_MODE`, spill-safe CLI guards, `ingest preseed`, strict manifest plaintext validation |
| [secretfile-authoring.md](secretfile-authoring.md) | Editing Secretfile structure, variables, provider mappings, and interpolation usage |
| [vault-env-auth.md](vault-env-auth.md) | HashiCorp Vault `VAULT_ADDR`/`VAULT_TOKEN` auth and KV/`provider_read` sources |
| [vault-kv-field.md](vault-kv-field.md) | Vault KV optional `config.field` merge + KV v2 CAS (issue #70) |
| [terraform-cloud-provider.md](terraform-cloud-provider.md) | HCP Terraform workspace variables, variable sets, and write-only sensitive reads |
