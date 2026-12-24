"""Tests for the Vault KV target: field writes, merge semantics, retrieval."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from secretzero.providers.vault import VaultAuth, VaultProvider
from secretzero.targets.vault import VaultKVTarget


def _target(config: dict, client: MagicMock | None = None) -> tuple[VaultKVTarget, MagicMock]:
    provider = VaultProvider("vault", config={"kind": "vault"})
    provider.auth = VaultAuth({"kind": "token", "token": "s.test"})
    if client is None:
        client = MagicMock()
        client.is_authenticated.return_value = True
    provider.auth._client = client
    return VaultKVTarget(provider, config), client


def _existing(data: dict, version: int = 3) -> dict:
    return {"data": {"data": data, "metadata": {"version": version}}}


class TestStoreFieldSelection:
    """`key` config names the field written within a shared path."""

    def test_default_key_is_value(self) -> None:
        target, client = _target({"path": "app/tls/example"})
        client.secrets.kv.v2.read_secret_version.side_effect = Exception("not found")
        assert target.store("TLS_CHAIN", "chain-pem") is True
        kwargs = client.secrets.kv.v2.create_or_update_secret.call_args.kwargs
        assert kwargs["secret"] == {"value": "chain-pem"}

    def test_key_config_writes_named_field(self) -> None:
        target, client = _target({"path": "app/tls/example", "key": "chain"})
        client.secrets.kv.v2.read_secret_version.side_effect = Exception("not found")
        assert target.store("TLS_CHAIN", "chain-pem") is True
        kwargs = client.secrets.kv.v2.create_or_update_secret.call_args.kwargs
        assert kwargs["secret"] == {"chain": "chain-pem"}

    def test_second_secret_same_path_merges(self) -> None:
        target, client = _target({"path": "app/tls/example", "key": "key"})
        client.secrets.kv.v2.read_secret_version.return_value = _existing({"chain": "chain-pem"})
        assert target.store("TLS_KEY", "key-pem") is True
        kwargs = client.secrets.kv.v2.create_or_update_secret.call_args.kwargs
        # Existing field preserved, new field added, CAS version passed.
        assert kwargs["secret"] == {"chain": "chain-pem", "key": "key-pem"}
        assert kwargs["cas"] == 3

    def test_json_string_payload_decoded_to_fields(self) -> None:
        # SyncEngine stringifies dict sources; the target must decode them.
        target, client = _target({"path": "app/tls/example"})
        client.secrets.kv.v2.read_secret_version.side_effect = Exception("not found")
        payload = '{"chain": "chain-pem", "key": "key-pem"}'
        assert target.store("TLS_BUNDLE", payload) is True
        kwargs = client.secrets.kv.v2.create_or_update_secret.call_args.kwargs
        assert kwargs["secret"] == {"chain": "chain-pem", "key": "key-pem"}

    def test_key_config_extracts_single_field_from_dict_payload(self) -> None:
        target, client = _target({"path": "app/tls/example", "key": "chain"})
        client.secrets.kv.v2.read_secret_version.side_effect = Exception("not found")
        assert target.store("TLS_CHAIN", '{"chain": "chain-pem", "key": "key-pem"}') is True
        kwargs = client.secrets.kv.v2.create_or_update_secret.call_args.kwargs
        assert kwargs["secret"] == {"chain": "chain-pem"}

    def test_cas_omitted_when_metadata_version_missing(self) -> None:
        target, client = _target({"path": "app/x", "key": "a"})
        client.secrets.kv.v2.read_secret_version.return_value = {
            "data": {"data": {"other": "x"}, "metadata": {}}
        }
        assert target.store("A", "1") is True
        kwargs = client.secrets.kv.v2.create_or_update_secret.call_args.kwargs
        assert "cas" not in kwargs
        assert kwargs["secret"] == {"other": "x", "a": "1"}

    def test_kv_v1_store_unchanged(self) -> None:
        target, client = _target({"path": "app/legacy", "version": 1, "key": "user"})
        assert target.store("USER", "admin") is True
        kwargs = client.secrets.kv.v1.create_or_update_secret.call_args.kwargs
        assert kwargs["secret"] == {"user": "admin"}
        assert kwargs["path"] == "app/legacy"


class TestRetrieveFieldSelection:
    """retrieve() honors key / value_field and collapses single-value maps."""

    def test_default_retrieve_collapses_value_field(self) -> None:
        target, client = _target({"path": "app/x"})
        client.secrets.kv.v2.read_secret_version.return_value = _existing({"value": "secret"})
        assert target.retrieve("X") == "secret"

    def test_key_selects_field(self) -> None:
        target, client = _target({"path": "app/tls/example", "key": "chain"})
        client.secrets.kv.v2.read_secret_version.return_value = _existing(
            {"chain": "chain-pem", "key": "key-pem"}
        )
        assert target.retrieve("TLS_CHAIN") == "chain-pem"

    def test_key_missing_field_returns_none(self) -> None:
        target, client = _target({"path": "app/tls/example", "key": "chain"})
        client.secrets.kv.v2.read_secret_version.return_value = _existing({"key": "key-pem"})
        assert target.retrieve("TLS_CHAIN") is None

    def test_value_field_dot_path(self) -> None:
        target, client = _target({"path": "app/x", "value_field": " creds.token "})
        client.secrets.kv.v2.read_secret_version.return_value = _existing(
            {"creds": {"token": "tok"}}
        )
        assert target.retrieve("X") == "tok"

    def test_multi_field_payload_returns_map_without_key(self) -> None:
        target, client = _target({"path": "app/database/config"})
        client.secrets.kv.v2.read_secret_version.return_value = _existing(
            {"host": "db", "port": "5432"}
        )
        assert target.retrieve("DB") == {"host": "db", "port": "5432"}

    def test_kv_v1_retrieve_with_key(self) -> None:
        target, client = _target({"path": "app/legacy", "version": 1, "key": "user"})
        client.secrets.kv.v1.read_secret.return_value = {"data": {"user": "admin", "pw": "x"}}
        assert target.retrieve("USER") == "admin"


class TestResolveTargetId:
    """Lockfile target IDs distinguish fields on a shared path."""

    def test_custom_id_with_key(self) -> None:
        target, _ = _target({"path": "app/tls/example", "key": "chain", "mount_point": "kv"})
        assert target.resolve_target_id("TLS_CHAIN") == "vault:kv/app/tls/example#chain"

    def test_default_id_unchanged_without_key(self) -> None:
        target, _ = _target({"path": "app/x"})
        assert target.resolve_target_id("X") is None

    def test_no_path_returns_none(self) -> None:
        target, _ = _target({"key": "chain"})
        assert target.resolve_target_id("X") is None


class TestStoreFailureModes:
    def test_unauthenticated_provider_returns_false(self) -> None:
        provider = VaultProvider("vault", config={"kind": "vault"})
        provider.auth = VaultAuth({"kind": "token", "token": "s.test"})
        provider.auth._client = None
        target = VaultKVTarget(provider, {"path": "app/x"})
        assert target.store("X", "v") is False
        assert target.retrieve("X") is None

    def test_write_error_returns_false(self) -> None:
        target, client = _target({"path": "app/x", "key": "a"})
        client.secrets.kv.v2.read_secret_version.side_effect = Exception("not found")
        client.secrets.kv.v2.create_or_update_secret.side_effect = Exception("permission denied")
        assert target.store("A", "v") is False

    def test_read_error_returns_none(self) -> None:
        target, client = _target({"path": "app/x"})
        client.secrets.kv.v2.read_secret_version.side_effect = Exception("boom")
        assert target.retrieve("X") is None


@pytest.mark.parametrize("version", [1, 2])
def test_store_returns_true_on_success(version: int) -> None:
    target, client = _target({"path": "app/x", "version": version})
    if version == 2:
        client.secrets.kv.v2.read_secret_version.side_effect = Exception("not found")
    assert target.store("X", "v") is True
