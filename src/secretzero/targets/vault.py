"""HashiCorp Vault target implementations for SecretZero."""

import json
from typing import Any

from secretzero.targets.base import BaseTarget


class VaultKVTarget(BaseTarget):
    """HashiCorp Vault KV v2 target."""

    def __init__(
        self,
        provider: Any,
        config: dict[str, Any] | None = None,
    ):
        """Initialize Vault KV target.

        Args:
            provider: Vault provider instance
            config: Target configuration including:
                - path: Secret path in KV engine (e.g., "secret/data/myapp/config")
                - mount_point: KV mount point (default: "secret")
                - version: KV version (1 or 2, default: 2)
                - key: KV v2 field name within the path. When set, sync writes
                  this one field instead of the default ``value`` key, and
                  retrieve returns that field's value. Multiple secrets may
                  share one path; writes merge into the existing field map.
                - value_field: Dot path selecting a field of a dict/JSON
                  payload when retrieving or storing (default: "value" on
                  read; passthrough on write).
        """
        super().__init__(provider=provider, config=config)

    @staticmethod
    def _field_key() -> str:
        return "value"

    def _store_field(self) -> str:
        """Return the KV field name this secret writes to."""
        key = self.config.get("key")
        if isinstance(key, str) and key.strip():
            return key.strip()
        return self._field_key()

    @staticmethod
    def _parse_payload(secret_value: Any) -> Any:
        """Decode dict/JSON payloads so structured values survive sync.

        SyncEngine stringifies dict/list source payloads before they reach
        targets; decode them back so Vault stores real fields instead of a
        JSON string under ``value``.
        """
        if isinstance(secret_value, str):
            stripped = secret_value.lstrip()
            if stripped.startswith(("{", "[")):
                try:
                    return json.loads(secret_value)
                except json.JSONDecodeError:
                    return secret_value
            return secret_value
        return secret_value

    @staticmethod
    def _extract_field(payload: Any, field: str | None) -> Any:
        """Extract a dot-path field from a dict payload."""
        if not isinstance(payload, dict):
            return payload
        if not field:
            return payload
        current: Any = payload
        for segment in field.split("."):
            key = segment.strip()
            if not isinstance(current, dict) or key not in current:
                return None
            current = current[key]
        return current

    def _resolve_client(self) -> Any:
        """Return an authenticated hvac client, or None."""
        try:
            import hvac  # noqa: F401
        except ImportError:
            return None

        from secretzero.providers.vault import VaultAuth

        provider = self.provider
        if provider is None or not isinstance(provider.auth, VaultAuth):
            return None

        client = provider.auth.get_client()
        return client

    def store(self, secret_name: str, secret_value: Any) -> bool:
        """Store secret in Vault KV.

        Args:
            secret_name: Name of the secret
            secret_value: Value to store

        Returns:
            True if successful, False otherwise
        """
        client = self._resolve_client()
        if not client:
            return False

        path = self.config.get("path")
        if not path:
            return False

        mount_point = self.config.get("mount_point", "secret")
        version = self.config.get("version", 2)

        # Prepare secret data
        payload = self._parse_payload(secret_value)
        if isinstance(payload, dict):
            field = self._store_field()
            # A configured `key` names the field within the path; without it,
            # a dict payload keeps its own field names (structured secrets).
            if self.config.get("key") or field != self._field_key():
                secret_data = {field: payload.get(field, payload)}
            else:
                secret_data = payload
        else:
            secret_data = {self._store_field(): str(payload)}

        try:
            if version == 2:
                # KV v2: merge into the existing field map so multiple secrets
                # can share one path without overwriting each other's fields.
                self._store_kv2(client, path, secret_data, mount_point)
            else:
                # KV v1
                client.secrets.kv.v1.create_or_update_secret(
                    path=path, secret=secret_data, mount_point=mount_point
                )
            return True
        except Exception:
            return False

    @staticmethod
    def _store_kv2(client: Any, path: str, secret_data: dict[str, Any], mount_point: str) -> None:
        """Write KV v2 fields, merging with any existing data at the path."""
        try:
            current = client.secrets.kv.v2.read_secret_version(
                path=path, mount_point=mount_point
            )
        except Exception:
            # Path does not exist (or is unreadable): plain create.
            client.secrets.kv.v2.create_or_update_secret(
                path=path, secret=secret_data, mount_point=mount_point
            )
            return

        existing = current.get("data", {}).get("data") or {}
        merged = dict(existing)
        merged.update(secret_data)
        cas = current.get("data", {}).get("metadata", {}).get("version")
        if cas is None:
            client.secrets.kv.v2.create_or_update_secret(
                path=path, secret=merged, mount_point=mount_point
            )
            return
        client.secrets.kv.v2.create_or_update_secret(
            path=path, secret=merged, cas=cas, mount_point=mount_point
        )

    def retrieve(self, secret_name: str) -> Any | None:
        """Retrieve secret from Vault KV.

        Args:
            secret_name: Name of the secret

        Returns:
            Secret value or None if not found
        """
        client = self._resolve_client()
        if not client:
            return None

        path = self.config.get("path")
        if not path:
            return None

        mount_point = self.config.get("mount_point", "secret")
        version = self.config.get("version", 2)
        key = self.config.get("key")
        value_field = self.config.get("value_field")

        try:
            if version == 2:
                # KV v2
                response = client.secrets.kv.v2.read_secret_version(
                    path=path, mount_point=mount_point
                )
                data = response["data"]["data"]
            else:
                # KV v1
                response = client.secrets.kv.v1.read_secret(path=path, mount_point=mount_point)
                data = response["data"]

            if key:
                field = key.strip() if isinstance(key, str) else str(key)
                value = data.get(field)
            elif isinstance(value_field, str) and value_field.strip():
                value = self._extract_field(data, value_field.strip())
            elif isinstance(data, dict) and set(data.keys()) == {"value"}:
                # Single-field payloads collapse to the plain value.
                value = data["value"]
            else:
                value = data
            return value
        except Exception:
            return None

    def resolve_target_id(self, secret_name: str) -> str | None:
        """Include the KV field in the lockfile target ID.

        Secrets that share a Vault path but write different fields must get
        distinct target IDs, otherwise the lockfile conflates them. Only
        targets that explicitly configure ``key`` get a custom ID, so
        existing lockfiles keep their default IDs.
        """
        if not self.config.get("key"):
            return None
        path = self.config.get("path")
        if not path:
            return None
        key = self._store_field()
        mount_point = self.config.get("mount_point", "secret")
        return f"vault:{mount_point}/{path}#{key}"

    def delete(self, secret_name: str) -> bool:
        """Delete secret from Vault KV.

        Args:
            secret_name: Name of the secret

        Returns:
            True if successful, False otherwise
        """
        try:
            import hvac
        except ImportError:
            return False

        from secretzero.providers.vault import VaultAuth

        if not isinstance(self.provider.auth, VaultAuth):
            return False

        client = self.provider.auth.get_client()
        if not client:
            return False

        path = self.config.get("path")
        if not path:
            return False

        mount_point = self.config.get("mount_point", "secret")
        version = self.config.get("version", 2)

        try:
            if version == 2:
                # KV v2: delete metadata (all versions)
                client.secrets.kv.v2.delete_metadata_and_all_versions(
                    path=path, mount_point=mount_point
                )
            else:
                # KV v1
                client.secrets.kv.v1.delete_secret(path=path, mount_point=mount_point)
            return True
        except Exception:
            return False
