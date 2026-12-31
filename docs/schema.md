# Secretfile Schema Documentation

This document describes the complete schema for `Secretfile.yml`, the configuration file that defines secrets, providers, and targets for SecretZero.

## Raw JSON Schema

Download or reference the published JSON Schema directly:

- [`Secretfile.schema.json`](../Secretfile.schema.json) at the repository root (committed; refresh with `task schema:update`)
- MkDocs deploy copy under `docs/` (gitignored; generated via `secretzero schema export --output docs/Secretfile.schema.json` during `task docs:build`)
- Published site: [secret0.com/Secretfile.schema.json](https://secret0.com/Secretfile.schema.json)

Runtime validator and typing cleanups may not change schema field shape, but the generated
schema remains the source-of-truth contract for machine consumers.

## YAML Language Server Directive

For `Secretfile.yml` authoring, include this first line so YAML tooling uses the latest published schema:

```yaml
# yaml-language-server: $schema=https://github.com/zloeber/SecretZero/raw/refs/heads/main/Secretfile.schema.json
```

## Root Structure

```yaml
# yaml-language-server: $schema=https://github.com/zloeber/SecretZero/raw/refs/heads/main/Secretfile.schema.json
version: '1.0'              # Required: Schema version
variables: {}               # Optional: Variables for interpolation
defaults: {}                # Optional: Secretfile-wide defaults, including fingerprint
fingerprint: {}             # Optional: Global fingerprint policy (standard|keyed|none)
metadata: {}                # Optional: Project metadata
providers: {}               # Optional: Provider configurations
secrets: []                 # Required: Secret definitions
templates: {}               # Optional: Secret templates
policies: {}                # Reserved for future use
labels: {}                  # Reserved for future use
annotations: {}             # Reserved for future use
```

## Version

**Type**: String  
**Required**: Yes  
**Description**: Schema version for the Secretfile

```yaml
version: '1.0'
```

## Variables

**Type**: Dictionary  
**Required**: No  
**Description**: Key-value pairs used for variable interpolation throughout the configuration

```yaml
variables:
  environment: dev
  region: us-east-1
  aws_account: "123456789012"
```

### Variable Interpolation

Variables can be referenced using Jinja2-style syntax:

```yaml
# Direct reference
region: "{{var.region}}"

# With default value
region: "{{var.region or 'us-east-1'}}"
```

## Metadata

**Type**: Object  
**Required**: No  
**Description**: Metadata about the project and its compliance requirements

```yaml
metadata:
  project: my-app              # Project name
  owner: platform-team         # Team or person responsible
  environments:                # List of environments
    - dev
    - staging
    - prod
  compliance:                  # Compliance frameworks
    - soc2
    - iso27001
```

### Metadata Fields

| Field | Type | Description |
|-------|------|-------------|
| `project` | string | Project or application name |
| `owner` | string | Team or individual responsible |
| `environments` | list[string] | List of target environments |
| `compliance` | list[string] | Compliance frameworks (soc2, iso27001, etc.) |

## Providers

**Type**: Dictionary  
**Required**: No  
**Description**: Configuration for secret providers (sources and storage backends)

```yaml
providers:
  aws:
    kind: aws                  # Provider type
    auth:
      kind: ambient            # Authentication method
      config:
        region: us-east-1
      profiles:                # Named auth profiles
        default:
          kind: ambient
        admin:
          kind: assume_role
          config:
            role_arn: arn:aws:iam::123:role/Admin
    config: {}                 # Provider-specific config
    fallback_generator: static # Fallback if provider unavailable
```

### Provider Fields

| Field | Type | Description |
|-------|------|-------------|
| `kind` | string | Provider type (aws, azure, vault, local, etc.) |
| `auth` | object | Authentication configuration |
| `config` | dict | Provider-specific configuration |
| `fallback_generator` | string | Generator to use if provider unavailable |

### Authentication Kinds

- `ambient`: Use environment credentials (IAM roles, managed identities, `VAULT_ADDR`/`VAULT_TOKEN`)
- `token`: Use explicit token or API key
- `approle`: HashiCorp Vault AppRole (`role_id` / `secret_id`)
- `assume_role`: Assume a specific role
- `static`: Static credentials

## Secrets

**Type**: List  
**Required**: Yes (can be empty)  
**Description**: List of secret definitions

```yaml
secrets:
  - name: db_password          # Unique secret name
    kind: random_password      # Secret type or template reference
    vars: {}                   # Variables for this secret
    config:                    # Generator configuration
      length: 32
      special: true
    one_time: false            # Generate once and never rotate
    rotation_period: 90d       # Rotation period
    local: false               # When true, lockfile state goes to .gitsecrets.local.lock
    local_allow_cloud: false   # Override to allow cloud targets for local secrets
    process_tags:               # Optional flow labels for graph tooling
      - auth_flow
    fingerprint: standard      # Optional: standard | keyed | none
    targets:                   # Where to store this secret
      - provider: local
        kind: file
        config:
          path: .env
          format: dotenv
```

### Secret Fields

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Unique identifier for the secret |
| `kind` | string | Generator type or template reference (e.g., `templates.my_template`) |
| `vars` | dict | Variables specific to this secret |
| `source` | object/null | Optional non-human source resolved before generator flow |
| `config` | dict | Configuration for the generator |
| `one_time` | boolean | If true, generate once and don't rotate |
| `local` | boolean | When true, sync hashes/provenance go to `.gitsecrets.local.lock` (machine-local, gitignored) |
| `local_allow_cloud` | boolean | Allow non-`local` targets when `local` is true (default false) |
| `rotation_period` | string | Rotation period (e.g., 90d, 6m, 1y) |
| `targets` | list | List of storage targets |
| `process_tags` | list of strings | Optional labels tying secrets to execution flows (e.g., `auth_flow`, `payment_gateway`) for SecretZero overlays and MetaGit tooling |
| `fingerprint` | string/object | Optional override: `standard`, `keyed`, `none`, or `{policy, key_id}`. See [Fingerprint Policies](user-guide/fingerprint-policies.md). |

### Secret Source (`source`)

`source` allows a secret value to be resolved from a non-human location before generation.

```yaml
secrets:
  - name: copied_token
    kind: static
    source:
      kind: provider_read
      required: true
      config:
        provider: aws
        kind: secrets_manager
        read:
          name: /prod/shared/token
```

HashiCorp Vault KV (or cubbyhole / logical) source example. Set `VAULT_ADDR` and `VAULT_TOKEN` (or complete `vault login`) before sync:

```yaml
secrets:
  - name: db_password
    kind: static
    source:
      kind: provider_read
      required: true
      config:
        provider: vault
        kind: vault_kv
        read:
          path: secret/data/myapp/db
          field: password
          mount_point: secret
```

AWS IAM user credential source example:

```yaml
secrets:
  - name: aws_iam_user_credentials
    kind: static
    source:
      kind: provider_read
      required: true
      config:
        provider: aws
        kind: iam_user
        method: retrieve_iam_user_credentials
        read:
          name: svc-secretzero-bot
          replace_oldest: true
```

#### Source fields

| Field | Type | Description |
|-------|------|-------------|
| `kind` | string | One of `file`, `env`, `secret_ref`, `provider_read` |
| `required` | boolean | If true (default), source resolution failure blocks the secret |
| `config` | dict | Source-kind-specific configuration |

#### `secret_ref` specifics

```yaml
source:
  kind: secret_ref
  config:
    secret: upstream_secret_name
    field: nested.optional.path
```

- `config.secret` is required and must be non-empty
- references are resolved in manifest order (the referenced secret must be resolved earlier)
- self-reference is invalid
- if `required: false`, unresolved source falls back to generator flow

### Generator Kinds

- `random_password`: Generate random passwords
- `random_string`: Generate random alphanumeric strings
- `static`: Static value with optional validation
- `script`: Execute external script
- `api`: Fetch from external API
- `gitlab_project_token`: Create a scoped GitLab project access token (requires bootstrap PAT)
- `gitlab_group_token`: Create a scoped GitLab group access token (Owner role; Premium+ on GitLab.com)
- `gitlab_group_service_account`: Provision a group service account and PAT (structured dict payload; use target `value_field: token`)
- `azdo_pat`: Create an Azure DevOps automation PAT when org policy allows

## Templates

**Type**: Dictionary  
**Required**: No  
**Description**: Reusable secret templates with multiple fields

```yaml
templates:
  database_credentials:
    description: "Database connection credentials"
    fields:
      username:
        description: "Database username"
        generator:
          kind: static
          config:
            default: dbuser
        targets:
          - provider: aws
            kind: ssm_parameter
            config:
              name: /db/username
      password:
        description: "Database password"
        generator:
          kind: random_password
          config:
            length: 32
        targets:
          - provider: aws
            kind: ssm_parameter
            config:
              name: /db/password
              type: SecureString
    targets:                   # Template-level targets (apply to all fields)
      - provider: local
        kind: file
        config:
          path: .env.db
          format: dotenv
```

### Template Fields

| Field | Type | Description |
|-------|------|-------------|
| `description` | string | Template description |
| `fields` | dict | Dictionary of field definitions |
| `targets` | list | Template-level targets (apply to all fields unless overridden) |

### Template Field Structure

| Field | Type | Description |
|-------|------|-------------|
| `description` | string | Field description |
| `generator` | object | Generator configuration |
| `targets` | list | Field-specific targets (override template-level) |

## Targets

**Type**: Object  
**Required**: At least one target per secret  
**Description**: Defines where and how secrets are stored

```yaml
targets:
  - provider: aws             # Provider name from providers section
    kind: ssm_parameter       # Target type
    config:                   # Target-specific configuration
      name: /app/secret
      type: SecureString
      overwrite: true
```

### Target Kinds

| Kind | Description | Provider |
|------|-------------|----------|
| `file` | Local file | local |
| `ssm_parameter` | AWS SSM Parameter Store | aws |
| `secrets_manager` | AWS Secrets Manager | aws |
| `vault_kv` | HashiCorp Vault KV | vault |
| `azure_keyvault` | Azure Key Vault | azure |
| `kubernetes_secret` | Kubernetes Secret | kubernetes |
| `github_secret` | GitHub Actions Secret | github |
| `gitlab_variable` | GitLab CI/CD project variable | gitlab |
| `gitlab_group_variable` | GitLab CI/CD group variable | gitlab |
| `gitlab_service_account_member` | GitLab group/project membership for a service account | gitlab |
| `azdo_variable_group` | Azure DevOps Library variable group secret | azure_devops |
| `azdo_pipeline_variable` | Azure DevOps pipeline definition variable | azure_devops |
| `azdo_environment_variable` | Azure DevOps environment variable | azure_devops |
| `azdo_secure_file` | Azure DevOps secure file | azure_devops |
| `azdo_keyvault_variable_group` | Azure DevOps Key Vault–linked variable group mapping | azure_devops |
| `tfc_workspace_variable` | HCP Terraform workspace variable (sensitive values are write-only) | terraform_cloud |
| `tfc_varset_variable` | HCP Terraform organization variable-set variable (sensitive values are write-only) | terraform_cloud |

### File Target Configuration

```yaml
targets:
  - provider: local
    kind: file
    config:
      path: .env              # File path
      format: dotenv          # Format: dotenv, json, yaml, toml, tfvars
      merge: true             # Merge with existing content
```

### AWS SSM Parameter Configuration

```yaml
targets:
  - provider: aws
    kind: ssm_parameter
    config:
      name: /app/secret       # Parameter name
      type: SecureString      # Type: String, SecureString, StringList
      overwrite: true         # Overwrite if exists
```

### AWS Secrets Manager Configuration

```yaml
targets:
  - provider: aws
    kind: secrets_manager
    config:
      name: app/secret        # Secret name
      description: "App secret"
      overwrite: true
```

### Vault KV Configuration

```yaml
targets:
  - provider: vault
    kind: kv                  # or vault_kv
    config:
      path: app/tls/example   # KV path (required)
      mount_point: kv         # Mount (default: secret)
      version: 2              # 1 or 2 (default: 2)
      field: chain            # Optional: own one key (merge + CAS on v2)
      value_field: creds.token  # Optional: extract a nested leaf
```

Without `field`, scalar values are stored as `{"value": ...}` and replace the whole map. JSON object strings from SyncEngine are decoded back into KV fields. With `field`, SecretZero merges that key; KV v2 uses check-and-set. `value_field` selects a nested leaf on retrieve/store when needed. See `examples/vault-kv-fields.yml` and [Vault targets](user-guide/targets/vault.md).

## Generator Configuration

### Random Password

```yaml
generator:
  kind: random_password
  config:
    length: 32                     # Password length
    upper: true                    # Include uppercase
    lower: true                    # Include lowercase
    number: true                   # Include numbers
    special: true                  # Include special characters
    exclude_characters: '"@/\`'    # Characters to exclude
```

### Static Value

```yaml
generator:
  kind: static
  config:
    default: default-value         # Default value
    validation: ^[a-zA-Z0-9]{40}$  # Regex validation pattern
    rotation_period: 90d           # Rotation period
```

### Script Generator

```yaml
generator:
  kind: script
  config:
    command: /path/to/script.sh    # Script to execute
    args: [arg1, arg2]             # Script arguments
    timeout: 30                    # Timeout in seconds
```

## Environment Variable Fallback

SecretZero automatically checks for environment variables before using generators:

For a secret named `db_password` with template `database_credentials` and field `username`:
- Checks: `DB_PASSWORD_USERNAME`
- If found, uses environment variable value
- If not found, uses configured generator

## Complete Example

```yaml
# yaml-language-server: $schema=https://github.com/zloeber/SecretZero/raw/refs/heads/main/Secretfile.schema.json
version: '1.0'

variables:
  environment: production
  region: us-east-1

metadata:
  project: my-app
  owner: platform-team
  environments: [dev, prod]
  compliance: [soc2]

providers:
  aws:
    kind: aws
    auth:
      kind: ambient
      config:
        region: "{{var.region}}"
  local:
    kind: local

secrets:
  - name: api_key
    kind: static
    config:
      validation: ^[a-zA-Z0-9]{40}$
    targets:
      - provider: aws
        kind: ssm_parameter
        config:
          name: /app/api-key
          type: SecureString

  - name: db_creds
    kind: templates.database
    targets:
      - provider: local
        kind: file
        config:
          path: .env
          format: dotenv

templates:
  database:
    description: "Database credentials"
    fields:
      username:
        description: "Username"
        generator:
          kind: static
          config:
            default: admin
      password:
        description: "Password"
        generator:
          kind: random_password
          config:
            length: 32
            special: true
    targets:
      - provider: aws
        kind: secrets_manager
        config:
          name: db/credentials

policies: {}
labels: {}
annotations: {}
```

## Validation

Use the CLI to validate your Secretfile:

```bash
secretzero validate
```

This checks:
- Required fields are present
- Types are correct
- References are valid
- Variable interpolation is valid

## Best Practices

1. **Use Variables**: Store environment-specific values in variables
2. **Template Reuse**: Use templates for secrets with multiple related fields
3. **Naming Convention**: Use consistent naming (e.g., `app_name_secret_name`)
4. **Target Multiple Stores**: Store critical secrets in multiple locations
5. **Validation**: Use regex validation for static secrets
6. **Rotation**: Set rotation periods for all non-one-time secrets
7. **Metadata**: Always include project and owner metadata
8. **Provider Fallbacks**: Configure fallback generators for reliability
