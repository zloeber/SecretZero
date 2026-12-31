"""Tests for Vault KV optional ``field`` (issue #70)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from hvac.exceptions import InvalidPath, PreconditionFailed

from secretzero.models import TargetConfig, TargetKind
from secretzero.sync import SyncEngine
from secretzero.targets.vault import VaultKVTarget


def _target(
    *,
    path: str = "app/tls/example",
    mount_point: str = "kv",
    version: int = 2,
    field: str | None = "chain",
) -> VaultKVTarget:
    provider = MagicMock()
    auth = MagicMock()
    client = MagicMock()
    auth.get_client.return_value = client
    provider.auth = auth

    config: dict = {
        "path": path,
        "mount_point": mount_point,
        "version": version,
    }
    if field is not None:
        config["field"] = field

    target = VaultKVTarget(provider=provider, config=config)
    return target


class TestVaultKVFieldStore:
    def test_field_merges_into_existing_map_with_cas(self) -> None:
        target = _target(field="key")
        client = MagicMock()
        client.secrets.kv.v2.read_secret_version.return_value = {
            "data": {
                "data": {"chain": "CERT"},
                "metadata": {"version": 3},
            }
        }

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.store("TLS_KEY", "PRIVATE") is True

        client.secrets.kv.v2.create_or_update_secret.assert_called_once_with(
            path="app/tls/example",
            secret={"chain": "CERT", "key": "PRIVATE"},
            mount_point="kv",
            cas=3,
        )

    def test_field_creates_path_with_cas_zero(self) -> None:
        target = _target(field="chain")
        client = MagicMock()
        client.secrets.kv.v2.read_secret_version.side_effect = InvalidPath("missing")

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.store("TLS_CHAIN", "CERT") is True

        client.secrets.kv.v2.create_or_update_secret.assert_called_once_with(
            path="app/tls/example",
            secret={"chain": "CERT"},
            mount_point="kv",
            cas=0,
        )

    def test_cas_conflict_returns_false_without_retry(self) -> None:
        target = _target(field="chain")
        client = MagicMock()
        client.secrets.kv.v2.read_secret_version.return_value = {
            "data": {"data": {}, "metadata": {"version": 1}}
        }
        client.secrets.kv.v2.create_or_update_secret.side_effect = PreconditionFailed(
            "check-and-set"
        )

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.store("TLS_CHAIN", "CERT") is False

    def test_without_field_keeps_value_key_and_full_replace(self) -> None:
        target = _target(field=None)
        client = MagicMock()

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.store("DB_PASSWORD", "s3cret") is True

        client.secrets.kv.v2.create_or_update_secret.assert_called_once_with(
            path="app/tls/example",
            secret={"value": "s3cret"},
            mount_point="kv",
        )
        client.secrets.kv.v2.read_secret_version.assert_not_called()

    def test_without_field_dict_payload_unchanged(self) -> None:
        target = _target(field=None)
        client = MagicMock()
        payload = {"user": "app", "password": "x"}

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.store("CREDS", payload) is True

        client.secrets.kv.v2.create_or_update_secret.assert_called_once_with(
            path="app/tls/example",
            secret=payload,
            mount_point="kv",
        )

    def test_without_field_json_string_decodes_to_fields(self) -> None:
        target = _target(field=None)
        client = MagicMock()
        payload = {"user": "app", "password": "x"}

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.store("CREDS", '{"password": "x", "user": "app"}') is True

        client.secrets.kv.v2.create_or_update_secret.assert_called_once_with(
            path="app/tls/example",
            secret=payload,
            mount_point="kv",
        )

    def test_two_fields_merge_sequentially(self) -> None:
        """Simulate TLS_CHAIN then TLS_KEY writing the same path."""
        client = MagicMock()
        versions: dict[str, object] = {"data": {}, "version": 0}

        def read_clean(**_kwargs):
            if versions["version"] == 0:
                raise InvalidPath("empty")
            return {
                "data": {
                    "data": dict(versions["data"]),  # type: ignore[arg-type]
                    "metadata": {"version": versions["version"]},
                }
            }

        def write_clean(**kwargs):
            cas = kwargs.get("cas", 0)
            if cas != versions["version"]:
                raise PreconditionFailed("cas mismatch")
            versions["data"] = dict(kwargs["secret"])
            versions["version"] = int(versions["version"]) + 1
            return {"data": {"version": versions["version"]}}

        client.secrets.kv.v2.read_secret_version.side_effect = read_clean
        client.secrets.kv.v2.create_or_update_secret.side_effect = write_clean

        chain = VaultKVTarget(
            provider=MagicMock(),
            config={
                "path": "app/tls/example",
                "mount_point": "kv",
                "version": 2,
                "field": "chain",
            },
        )
        key = VaultKVTarget(
            provider=MagicMock(),
            config={
                "path": "app/tls/example",
                "mount_point": "kv",
                "version": 2,
                "field": "key",
            },
        )

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert chain.store("TLS_CHAIN", "CERT") is True
            assert key.store("TLS_KEY", "PRIVATE") is True

        assert versions["data"] == {"chain": "CERT", "key": "PRIVATE"}
        assert versions["version"] == 2


class TestVaultKVFieldRetrieve:
    def test_retrieve_returns_field_leaf(self) -> None:
        target = _target(field="key")
        client = MagicMock()
        client.secrets.kv.v2.read_secret_version.return_value = {
            "data": {"data": {"chain": "CERT", "key": "PRIVATE"}}
        }

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.retrieve("TLS_KEY") == "PRIVATE"

    def test_retrieve_without_field_returns_map(self) -> None:
        target = _target(field=None)
        client = MagicMock()
        payload = {"value": "s3cret"}
        client.secrets.kv.v2.read_secret_version.return_value = {"data": {"data": payload}}

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.retrieve("DB_PASSWORD") == payload


class TestVaultKVFieldDelete:
    def test_delete_field_leaves_siblings(self) -> None:
        target = _target(field="key")
        client = MagicMock()
        client.secrets.kv.v2.read_secret_version.return_value = {
            "data": {
                "data": {"chain": "CERT", "key": "PRIVATE"},
                "metadata": {"version": 4},
            }
        }

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.delete("TLS_KEY") is True

        client.secrets.kv.v2.create_or_update_secret.assert_called_once_with(
            path="app/tls/example",
            secret={"chain": "CERT"},
            mount_point="kv",
            cas=4,
        )
        client.secrets.kv.v2.delete_metadata_and_all_versions.assert_not_called()

    def test_delete_last_field_removes_metadata(self) -> None:
        target = _target(field="chain")
        client = MagicMock()
        client.secrets.kv.v2.read_secret_version.return_value = {
            "data": {
                "data": {"chain": "CERT"},
                "metadata": {"version": 2},
            }
        }

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.delete("TLS_CHAIN") is True

        client.secrets.kv.v2.delete_metadata_and_all_versions.assert_called_once_with(
            path="app/tls/example", mount_point="kv"
        )
        client.secrets.kv.v2.create_or_update_secret.assert_not_called()


class TestVaultKVFieldTargetId:
    def test_target_id_includes_field(self) -> None:
        tc = TargetConfig(
            provider="vault",
            kind="kv",
            config={"path": "app/tls/example", "field": "chain", "mount_point": "kv"},
        )
        assert SyncEngine._build_target_id(tc) == "vault/kv/app/tls/example#chain"

    def test_target_id_without_field_unchanged(self) -> None:
        tc = TargetConfig(
            provider="vault",
            kind=TargetKind.VAULT_KV,
            config={"path": "app/tls/example", "mount_point": "kv"},
        )
        assert SyncEngine._build_target_id(tc) == "vault/vault_kv/app/tls/example"

    def test_two_fields_get_distinct_ids(self) -> None:
        chain = TargetConfig(
            provider="vault",
            kind="kv",
            config={"path": "app/tls/example", "field": "chain"},
        )
        key = TargetConfig(
            provider="vault",
            kind="kv",
            config={"path": "app/tls/example", "field": "key"},
        )
        assert SyncEngine._build_target_id(chain) != SyncEngine._build_target_id(key)


class TestVaultKVFieldV1:
    def test_v1_field_is_last_writer_wins_rmw(self) -> None:
        target = _target(version=1, field="password")
        client = MagicMock()
        client.secrets.kv.v1.read_secret.return_value = {
            "data": {"username": "app", "password": "old"}
        }

        with patch.object(VaultKVTarget, "_client", return_value=client):
            assert target.store("DB_PASSWORD", "new") is True

        client.secrets.kv.v1.create_or_update_secret.assert_called_once_with(
            path="app/tls/example",
            secret={"username": "app", "password": "new"},
            mount_point="kv",
        )
        # No cas kwarg on v1
        kwargs = client.secrets.kv.v1.create_or_update_secret.call_args.kwargs
        assert "cas" not in kwargs
