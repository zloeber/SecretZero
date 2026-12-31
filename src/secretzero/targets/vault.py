"""HashiCorp Vault target implementations for SecretZero."""

from __future__ import annotations

import json
from typing import Any

from secretzero.targets.base import BaseTarget


def _as_kv_leaf(secret_value: Any) -> str:
    """Normalize a secret value to a KV field leaf (string)."""
    if isinstance(secret_value, str):
        return secret_value
    return str(secret_value)


def _parse_payload(secret_value: Any) -> Any:
    """Decode JSON object/array strings that SyncEngine emits for structured values."""
    if isinstance(secret_value, str):
        stripped = secret_value.lstrip()
        if stripped.startswith(("{", "[")):
            try:
                return json.loads(secret_value)
            except json.JSONDecodeError:
                return secret_value
        return secret_value
    return secret_value


def _extract_dot_path(payload: Any, field_path: str | None) -> Any:
    """Extract a nested field from a dict payload by dot path."""
    if not field_path:
        return payload
    current = payload
    for segment in field_path.split("."):
        key = segment.strip()
        if not key or not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    return current


class VaultKVTarget(BaseTarget):
    """HashiCorp Vault KV v1/v2 target.

    Optional ``config.field`` writes/reads a single named key inside the KV path
    instead of replacing the whole map (or defaulting to ``{"value": ...}``).
    On KV v2, field writes use read + CAS so concurrent writers fail closed
    instead of silently overwriting each other. KV v1 has no CAS, so field
    updates are last-writer-wins read-modify-write.
    """

    def __init__(
        self,
        provider: Any,
        config: dict[str, Any] | None = None,
    ):
        """Initialize Vault KV target.

        Args:
            provider: Vault provider instance
            config: Target configuration including:
                - path: Secret path in KV engine (e.g., "myapp/config")
                - mount_point: KV mount point (default: "secret")
                - version: KV version (1 or 2, default: 2)
                - field: Optional key within the path to own (merge + CAS on v2)
                - value_field: Optional dot path used on retrieve when ``field`` is unset
        """
        super().__init__(provider=provider, config=config)

    def _client(self) -> Any | None:
        from secretzero.providers.vault import VaultAuth

        if not isinstance(self.provider.auth, VaultAuth):
            return None
        return self.provider.auth.get_client()

    def _path_settings(self) -> tuple[str, str, int, str | None] | None:
        path = self.config.get("path")
        if not path or not isinstance(path, str):
            return None
        mount_point = str(self.config.get("mount_point", "secret") or "secret")
        try:
            version = int(self.config.get("version", 2))
        except (TypeError, ValueError):
            version = 2
        field_raw = self.config.get("field")
        field = field_raw.strip() if isinstance(field_raw, str) and field_raw.strip() else None
        return path, mount_point, version, field

    def _value_field(self) -> str | None:
        raw = self.config.get("value_field")
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
        return None

    def store(self, secret_name: str, secret_value: Any) -> bool:
        """Store secret in Vault KV.

        Args:
            secret_name: Name of the secret
            secret_value: Value to store

        Returns:
            True if successful, False otherwise
        """
        try:
            import hvac
            from hvac.exceptions import InvalidPath, PreconditionFailed
        except ImportError:
            raise ValueError("hvac not installed. Install with: pip install secretzero[vault]")

        client = self._client()
        if not client:
            return False

        settings = self._path_settings()
        if not settings:
            return False
        path, mount_point, version, field = settings
        payload = _parse_payload(secret_value)
        value_field = self._value_field()

        try:
            if field is None:
                if value_field and isinstance(payload, dict):
                    extracted = _extract_dot_path(payload, value_field)
                    secret_data = {"value": _as_kv_leaf(extracted if extracted is not None else "")}
                elif isinstance(payload, dict):
                    secret_data = payload
                else:
                    secret_data = {"value": str(payload)}
                if version == 2:
                    client.secrets.kv.v2.create_or_update_secret(
                        path=path, secret=secret_data, mount_point=mount_point
                    )
                else:
                    client.secrets.kv.v1.create_or_update_secret(
                        path=path, secret=secret_data, mount_point=mount_point
                    )
                return True

            if isinstance(payload, dict) and field in payload:
                leaf = _as_kv_leaf(payload[field])
            elif value_field and isinstance(payload, dict):
                extracted = _extract_dot_path(payload, value_field)
                leaf = _as_kv_leaf(extracted if extracted is not None else "")
            else:
                leaf = _as_kv_leaf(
                    payload if not isinstance(payload, (dict, list)) else secret_value
                )
            if version == 2:
                try:
                    response = client.secrets.kv.v2.read_secret_version(
                        path=path, mount_point=mount_point
                    )
                    wrapped = response.get("data", {}) if isinstance(response, dict) else {}
                    current = wrapped.get("data") if isinstance(wrapped, dict) else None
                    metadata = wrapped.get("metadata") if isinstance(wrapped, dict) else None
                    secret_data = dict(current) if isinstance(current, dict) else {}
                    cas = 0
                    if isinstance(metadata, dict) and metadata.get("version") is not None:
                        cas = int(metadata["version"])
                except InvalidPath:
                    secret_data = {}
                    cas = 0

                secret_data[field] = leaf
                try:
                    client.secrets.kv.v2.create_or_update_secret(
                        path=path,
                        secret=secret_data,
                        mount_point=mount_point,
                        cas=cas,
                    )
                except PreconditionFailed:
                    return False
                return True

            # KV v1: no CAS — last-writer-wins read-modify-write
            try:
                response = client.secrets.kv.v1.read_secret(path=path, mount_point=mount_point)
                current = response.get("data") if isinstance(response, dict) else None
                secret_data = dict(current) if isinstance(current, dict) else {}
            except InvalidPath:
                secret_data = {}
            except Exception:
                # Some v1 mounts return empty/error instead of InvalidPath
                secret_data = {}

            secret_data[field] = leaf
            client.secrets.kv.v1.create_or_update_secret(
                path=path, secret=secret_data, mount_point=mount_point
            )
            return True
        except Exception:
            return False

    def retrieve(self, secret_name: str) -> Any | None:
        """Retrieve secret from Vault KV.

        Args:
            secret_name: Name of the secret

        Returns:
            Secret value or None if not found. When ``field`` is set, returns that
            key only so status/drift compare against the written leaf. When
            ``value_field`` is set and ``field`` is unset, returns that dot path.
        """
        try:
            import hvac  # noqa: F401
        except ImportError:
            return None

        client = self._client()
        if not client:
            return None

        settings = self._path_settings()
        if not settings:
            return None
        path, mount_point, version, field = settings

        try:
            if version == 2:
                response = client.secrets.kv.v2.read_secret_version(
                    path=path, mount_point=mount_point
                )
                data = response["data"]["data"]
            else:
                response = client.secrets.kv.v1.read_secret(path=path, mount_point=mount_point)
                data = response["data"]

            if not isinstance(data, dict):
                return None
            if field is not None:
                return data.get(field)
            value_field = self._value_field()
            if value_field:
                return _extract_dot_path(data, value_field)
            return data
        except Exception:
            return None

    def retrieve_revision(self, secret_name: str) -> dict[str, Any] | None:
        """Return the current KV v2 version. KV v1 has no immutable version id."""
        _ = secret_name
        try:
            import hvac  # noqa: F401
        except ImportError:
            return None

        client = self._client()
        if not client:
            return None
        settings = self._path_settings()
        if not settings:
            return None
        path, mount_point, version, _field = settings
        if version != 2:
            return None
        try:
            metadata = client.secrets.kv.v2.read_secret_metadata(path=path, mount_point=mount_point)
            current = None
            data = metadata.get("data") if isinstance(metadata, dict) else None
            if isinstance(data, dict) and data.get("current_version") is not None:
                current = int(data["current_version"])
            if current is None:
                return None
            return {
                "provider": "vault",
                "kind": "vault_kv",
                "version": current,
                "immutable_version": True,
            }
        except Exception:
            return None

    def delete(self, secret_name: str) -> bool:
        """Delete secret from Vault KV.

        When ``field`` is set, removes only that key. Deletes path metadata once
        the map is empty. Without ``field``, deletes the whole path as before.

        Args:
            secret_name: Name of the secret

        Returns:
            True if successful, False otherwise
        """
        try:
            import hvac  # noqa: F401
            from hvac.exceptions import InvalidPath, PreconditionFailed
        except ImportError:
            return False

        client = self._client()
        if not client:
            return False

        settings = self._path_settings()
        if not settings:
            return False
        path, mount_point, version, field = settings

        try:
            if field is None:
                if version == 2:
                    client.secrets.kv.v2.delete_metadata_and_all_versions(
                        path=path, mount_point=mount_point
                    )
                else:
                    client.secrets.kv.v1.delete_secret(path=path, mount_point=mount_point)
                return True

            if version == 2:
                try:
                    response = client.secrets.kv.v2.read_secret_version(
                        path=path, mount_point=mount_point
                    )
                    wrapped = response.get("data", {}) if isinstance(response, dict) else {}
                    current = wrapped.get("data") if isinstance(wrapped, dict) else None
                    metadata = wrapped.get("metadata") if isinstance(wrapped, dict) else None
                    secret_data = dict(current) if isinstance(current, dict) else {}
                    cas = 0
                    if isinstance(metadata, dict) and metadata.get("version") is not None:
                        cas = int(metadata["version"])
                except InvalidPath:
                    return True

                if field not in secret_data:
                    return True
                secret_data.pop(field, None)
                if not secret_data:
                    client.secrets.kv.v2.delete_metadata_and_all_versions(
                        path=path, mount_point=mount_point
                    )
                    return True
                try:
                    client.secrets.kv.v2.create_or_update_secret(
                        path=path,
                        secret=secret_data,
                        mount_point=mount_point,
                        cas=cas,
                    )
                except PreconditionFailed:
                    return False
                return True

            try:
                response = client.secrets.kv.v1.read_secret(path=path, mount_point=mount_point)
                current = response.get("data") if isinstance(response, dict) else None
                secret_data = dict(current) if isinstance(current, dict) else {}
            except InvalidPath:
                return True
            except Exception:
                return True

            if field not in secret_data:
                return True
            secret_data.pop(field, None)
            if not secret_data:
                client.secrets.kv.v1.delete_secret(path=path, mount_point=mount_point)
                return True
            client.secrets.kv.v1.create_or_update_secret(
                path=path, secret=secret_data, mount_point=mount_point
            )
            return True
        except Exception:
            return False
