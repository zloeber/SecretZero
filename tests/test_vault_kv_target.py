"""Vault KV structured payload decode and value_field retrieval."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from hvac.exceptions import InvalidPath

from secretzero.targets.vault import VaultKVTarget


def _target(config: dict) -> VaultKVTarget:
    provider = MagicMock()
    auth = MagicMock()
    auth.get_client.return_value = MagicMock()
    provider.auth = auth
    return VaultKVTarget(provider=provider, config=config)


def test_json_string_payload_stores_real_fields() -> None:
    target = _target({"path": "app/tls/example", "mount_point": "kv"})
    client = MagicMock()

    with patch.object(VaultKVTarget, "_client", return_value=client):
        assert target.store("TLS_BUNDLE", '{"chain": "CERT", "key": "PRIVATE"}') is True

    client.secrets.kv.v2.create_or_update_secret.assert_called_once_with(
        path="app/tls/example",
        secret={"chain": "CERT", "key": "PRIVATE"},
        mount_point="kv",
    )


def test_field_extracts_named_key_from_json_payload() -> None:
    target = _target({"path": "app/tls/example", "mount_point": "kv", "field": "chain"})
    client = MagicMock()
    client.secrets.kv.v2.read_secret_version.side_effect = InvalidPath("missing")

    with patch.object(VaultKVTarget, "_client", return_value=client):
        assert target.store("TLS_CHAIN", '{"chain": "CERT", "key": "PRIVATE"}') is True

    kwargs = client.secrets.kv.v2.create_or_update_secret.call_args.kwargs
    assert kwargs["secret"] == {"chain": "CERT"}


def test_value_field_retrieve_dot_path() -> None:
    target = _target({"path": "app/x", "value_field": "creds.token"})
    client = MagicMock()
    client.secrets.kv.v2.read_secret_version.return_value = {
        "data": {"data": {"creds": {"token": "tok"}}}
    }

    with patch.object(VaultKVTarget, "_client", return_value=client):
        assert target.retrieve("X") == "tok"


def test_value_field_store_writes_extracted_leaf() -> None:
    target = _target({"path": "app/x", "value_field": "token"})
    client = MagicMock()

    with patch.object(VaultKVTarget, "_client", return_value=client):
        assert target.store("X", '{"token": "tok", "token_id": 1}') is True

    client.secrets.kv.v2.create_or_update_secret.assert_called_once_with(
        path="app/x",
        secret={"value": "tok"},
        mount_point="secret",
    )


def test_retrieve_without_field_still_returns_map() -> None:
    target = _target({"path": "app/x"})
    client = MagicMock()
    payload = {"value": "s3cret"}
    client.secrets.kv.v2.read_secret_version.return_value = {"data": {"data": payload}}

    with patch.object(VaultKVTarget, "_client", return_value=client):
        assert target.retrieve("X") == payload
