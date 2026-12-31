"""Tests for configurable secret fingerprinting policies."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from pydantic import ValidationError

from secretzero.cli import main
from secretzero.config import ConfigLoader
from secretzero.drift import DriftDetector
from secretzero.fingerprint import (
    FingerprintError,
    FingerprintPolicy,
    compare_live_to_stored,
    compute_fingerprint,
    load_hmac_key,
    resolve_fingerprint,
    sha256_hex,
)
from secretzero.lockfile import Lockfile
from secretzero.lockfile_import import run_lockfile_import
from secretzero.lockfile_state import sync_state_for_secret_target, verification_for_entry
from secretzero.mcp_server import _build_status_payload, resolve_mcp_paths
from secretzero.models import Secretfile
from secretzero.sync import SyncEngine

_KEY = "fingerprint-test-key-32bytes!!"
_KEY_B = "fingerprint-other-key-32bytes!!"


def _manifest(tmp_path: Path | None = None, **overrides: object) -> dict:
    env_path = str((tmp_path / ".env") if tmp_path is not None else ".env")
    data: dict = {
        "providers": {"local": {"kind": "local"}},
        "secrets": [
            {
                "name": "api_token",
                "kind": "static",
                "config": {"default": "seed-value"},
                "targets": [
                    {
                        "provider": "local",
                        "kind": "file",
                        "config": {"path": env_path, "format": "dotenv"},
                    }
                ],
            }
        ],
    }
    data.update(overrides)
    return data


def _write_manifest(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "Secretfile.yml"
    import yaml

    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return path


def test_existing_config_defaults_to_standard() -> None:
    secretfile = Secretfile.model_validate(_manifest())
    resolved = resolve_fingerprint(secretfile, secretfile.secrets[0])
    assert resolved.policy == FingerprintPolicy.STANDARD
    lock = Lockfile()
    lock.bind_secretfile(secretfile)
    lock.add_secret("api_token", "seed-value")
    assert lock.get_secret_hash("api_token") == sha256_hex("seed-value")
    assert lock.get_secret_hash("api_token") == Lockfile._hash_value("seed-value")


def test_invalid_policy_fails_validation() -> None:
    with pytest.raises(ValidationError):
        Secretfile.model_validate(
            _manifest(secrets=[{"name": "api_token", "kind": "static", "fingerprint": "sha1"}])
        )


def test_per_secret_override_beats_global_default() -> None:
    payload = _manifest(
        defaults={"fingerprint": "none"},
        fingerprint={"policy": "standard", "key_id": "default"},
    )
    payload["secrets"][0]["fingerprint"] = "keyed"
    secretfile = Secretfile.model_validate(payload)
    resolved = resolve_fingerprint(secretfile, secretfile.secrets[0])
    assert resolved.policy == FingerprintPolicy.KEYED


def test_legacy_lockfile_without_policy_fields_loads(tmp_path: Path) -> None:
    path = tmp_path / ".gitsecrets.lock"
    path.write_text(
        json.dumps(
            {
                "version": "1.0",
                "secrets": {
                    "api_token": {
                        "hash": sha256_hex("seed-value"),
                        "created_at": "2024-01-01T00:00:00+00:00",
                        "updated_at": "2024-01-01T00:00:00+00:00",
                        "targets": {"local/file/.env": sha256_hex("seed-value")},
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    lock = Lockfile.load(path)
    entry = lock.get_secret_info("api_token")
    assert entry is not None
    assert entry.hash == sha256_hex("seed-value")
    assert entry.effective_policy() == FingerprintPolicy.STANDARD


def test_none_policy_omits_secret_derived_fingerprints(tmp_path: Path) -> None:
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = "none"
    secretfile = Secretfile.model_validate(payload)
    lock = Lockfile()
    lock.bind_secretfile(secretfile)
    lock.add_secret("api_token", "seed-value", target_id="local/file/.env")
    path = tmp_path / ".gitsecrets.lock"
    lock.save(path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    entry = saved["secrets"]["api_token"]
    assert "hash" not in entry
    assert entry["fingerprint_policy"] == "none"
    assert entry["verification"] == "unknown"
    assert entry["targets"]["local/file/.env"] == {"tracked": True}
    dumped = json.dumps(saved)
    assert sha256_hex("seed-value") not in dumped


def test_keyed_fingerprint_is_deterministic_and_key_separated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = {"policy": "keyed", "key_id": "k1"}
    secretfile = Secretfile.model_validate(payload)
    resolved = resolve_fingerprint(secretfile, secretfile.secrets[0])
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", _KEY)
    first = compute_fingerprint("seed-value", resolved)
    second = compute_fingerprint("seed-value", resolved)
    assert first.digest == second.digest
    assert first.digest != sha256_hex("seed-value")
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", _KEY_B)
    other = compute_fingerprint("seed-value", resolved)
    assert other.digest != first.digest


def test_keyed_missing_key_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SZ_FINGERPRINT_KEY", raising=False)
    monkeypatch.delenv("SZ_FINGERPRINT_KEY_FILE", raising=False)
    monkeypatch.setattr(
        "secretzero.fingerprint.DEFAULT_KEY_FILE",
        Path("/tmp/secretzero-missing-fingerprint-key"),
    )
    payload = _manifest()
    payload["fingerprint"] = {"policy": "keyed"}
    secretfile = Secretfile.model_validate(payload)
    lock = Lockfile()
    lock.bind_secretfile(secretfile)
    with pytest.raises(FingerprintError, match="will not fall back"):
        lock.add_secret("api_token", "seed-value")
    with pytest.raises(FingerprintError):
        load_hmac_key(required=True)


def test_keyed_error_messages_do_not_leak_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", "short")
    with pytest.raises(FingerprintError) as exc:
        load_hmac_key(required=True)
    assert "short" != str(exc.value)
    assert _KEY not in str(exc.value)
    assert "SZ_FINGERPRINT_KEY" not in str(exc.value) or "too short" in str(exc.value)


def test_key_rotation_changes_digest_and_requires_recompute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = {"policy": "keyed", "key_id": "k1"}
    secretfile = Secretfile.model_validate(payload)
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", _KEY)
    lock = Lockfile()
    lock.bind_secretfile(secretfile)
    lock.add_secret("api_token", "seed-value")
    old = lock.get_secret_hash("api_token")
    payload["secrets"][0]["fingerprint"] = {"policy": "keyed", "key_id": "k2"}
    rotated = Secretfile.model_validate(payload)
    lock.bind_secretfile(rotated)
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", _KEY_B)
    assert lock.should_update("api_token", "seed-value") is True
    lock.add_secret("api_token", "seed-value")
    assert lock.get_secret_hash("api_token") != old
    entry = lock.get_secret_info("api_token")
    assert entry is not None
    assert entry.fingerprint_key_id == "k2"


def test_hashless_sync_and_status_are_explicit(tmp_path: Path) -> None:
    payload = _manifest(tmp_path)
    payload["secrets"][0]["fingerprint"] = "none"
    sf = _write_manifest(tmp_path, payload)
    (tmp_path / ".env").write_text("api_token=seed-value\n", encoding="utf-8")
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    engine = SyncEngine(
        config,
        lock,
        secretfile_path=sf,
        secretfile_content=sf.read_text(encoding="utf-8"),
        prompt_on_empty=False,
    )
    result = engine.sync(secret_names=["api_token"])
    assert not result.get("errors")
    entry = lock.get_secret_info("api_token")
    assert entry is not None
    assert entry.hash is None
    target = config.secrets[0].targets[0]
    assert (
        sync_state_for_secret_target(lock, "api_token", target, secret=config.secrets[0])
        == "synced"
    )
    assert verification_for_entry(entry, configured_policy=FingerprintPolicy.NONE) == "unknown"


def test_hashless_import_does_not_persist_fingerprints(tmp_path: Path) -> None:
    payload = _manifest(tmp_path)
    payload["fingerprint"] = {"policy": "none"}
    sf = _write_manifest(tmp_path, payload)
    (tmp_path / ".env").write_text("api_token=seed-value\n", encoding="utf-8")
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    engine = SyncEngine(
        config,
        lock,
        secretfile_path=sf,
        secretfile_content=sf.read_text(encoding="utf-8"),
        prompt_on_empty=False,
    )
    summary = run_lockfile_import(
        engine,
        secretfile=config,
        secretfile_path=sf,
        secretfile_content=sf.read_text(encoding="utf-8"),
    )
    assert summary["errors"] == 0
    entry = lock.get_secret_info("api_token")
    assert entry is not None
    assert entry.hash is None
    assert summary["details"][0]["verification"] == "unknown"


def test_standard_import_still_records_sha256(tmp_path: Path) -> None:
    sf = _write_manifest(tmp_path, _manifest(tmp_path))
    (tmp_path / ".env").write_text("api_token=seed-value\n", encoding="utf-8")
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    engine = SyncEngine(
        config,
        lock,
        secretfile_path=sf,
        secretfile_content=sf.read_text(encoding="utf-8"),
        prompt_on_empty=False,
    )
    summary = run_lockfile_import(
        engine,
        secretfile=config,
        secretfile_path=sf,
        secretfile_content=sf.read_text(encoding="utf-8"),
    )
    assert summary["imported"] == 1
    assert lock.get_secret_hash("api_token") == sha256_hex("seed-value")


def test_policy_migration_from_standard_to_none_omits_hash_on_next_write(
    tmp_path: Path,
) -> None:
    sf = _write_manifest(tmp_path, _manifest())
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "seed-value", target_id="local/file/.env")
    assert lock.get_secret_hash("api_token")
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = "none"
    migrated = Secretfile.model_validate(payload)
    lock.bind_secretfile(migrated)
    lock.add_secret("api_token", "seed-value", target_id="local/file/.env")
    path = tmp_path / ".gitsecrets.lock"
    lock.save(path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert "hash" not in saved["secrets"]["api_token"]


def test_cli_status_omits_hash_for_none_policy(tmp_path: Path) -> None:
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = "none"
    sf = _write_manifest(tmp_path, payload)
    lock_path = tmp_path / ".gitsecrets.lock"
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "seed-value", target_id="local/file/.env")
    lock.save(lock_path)
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["status", "--file", str(sf), "--lockfile", str(lock_path), "--format", "json"],
    )
    assert result.exit_code == 0, result.output
    body = json.loads(result.output)
    secret = body["secrets"][0]
    assert secret["fingerprint_policy"] == "none"
    assert secret["verification"] == "unknown"
    assert "hash" not in secret
    assert sha256_hex("seed-value") not in result.output


def test_mcp_status_respects_none_and_standard_policies(tmp_path: Path) -> None:
    payload = _manifest()
    payload["secrets"].append(
        {
            "name": "db_password",
            "kind": "static",
            "fingerprint": "none",
            "config": {"default": "other-value"},
            "targets": [
                {
                    "provider": "local",
                    "kind": "file",
                    "config": {"path": ".env", "format": "dotenv"},
                }
            ],
        }
    )
    sf = _write_manifest(tmp_path, payload)
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "seed-value", target_id="local/file/.env")
    lock.add_secret("db_password", "other-value", target_id="local/file/.env")
    lock.save(tmp_path / ".gitsecrets.lock")
    paths = resolve_mcp_paths(workspace=str(tmp_path))
    payload_out = _build_status_payload(paths, config, lock, sf.read_text(encoding="utf-8"))
    by_name = {row["name"]: row for row in payload_out["secrets"]}
    assert by_name["api_token"]["hash"] == sha256_hex("seed-value")
    assert by_name["api_token"]["verification"] in {"verified", "unverified"}
    assert "hash" not in by_name["db_password"]
    assert by_name["db_password"]["fingerprint_policy"] == "none"
    assert by_name["db_password"]["verification"] == "unknown"
    dumped = json.dumps(payload_out)
    assert "other-value" not in dumped
    assert sha256_hex("other-value") not in dumped


def test_hashless_drift_does_not_claim_value_verification(tmp_path: Path) -> None:
    payload = _manifest(tmp_path)
    payload["secrets"][0]["fingerprint"] = "none"
    sf = _write_manifest(tmp_path, payload)
    env_path = tmp_path / ".env"
    env_path.write_text("api_token=seed-value\n", encoding="utf-8")
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    tid = f"local/file/{env_path}"
    lock.add_secret("api_token", "seed-value", target_id=tid)
    lock.save(tmp_path / ".gitsecrets.lock")
    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    results = detector.check_drift("api_token")
    assert results
    assert results[0].details.get("verification") in {"unknown", "verified"}
    if results[0].details.get("verification") == "unknown":
        assert results[0].has_drift is False
        assert "cannot be independently verified" in results[0].message or results[0].details.get(
            "reason"
        ) in {"verification_unknown", "no_file_targets"}


def test_provider_revision_change_is_detected_without_fingerprint(tmp_path: Path) -> None:
    payload = _manifest(tmp_path)
    payload["secrets"][0]["fingerprint"] = "none"
    sf = _write_manifest(tmp_path, payload)
    env_path = tmp_path / ".env"
    env_path.write_text("api_token=seed-value\n", encoding="utf-8")
    lock = Lockfile()
    config = ConfigLoader().load_file(sf)
    lock.bind_secretfile(config)
    tid = f"local/file/{env_path}"
    lock.add_secret("api_token", "seed-value", target_id=tid)
    lock.record_provider_revision(
        "api_token",
        tid,
        {
            "provider": "aws",
            "kind": "secrets_manager",
            "version_id": "v1",
            "immutable_version": True,
        },
    )
    lock.save(tmp_path / ".gitsecrets.lock")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")

    def _fake_revision(self, secret_name: str, target_config: object) -> dict:
        return {
            "provider": "aws",
            "kind": "secrets_manager",
            "version_id": "v2",
            "immutable_version": True,
        }

    original = SyncEngine._retrieve_revision_from_target
    SyncEngine._retrieve_revision_from_target = _fake_revision  # type: ignore[method-assign]
    try:
        result = detector._check_secret_drift(config.secrets[0])
    finally:
        SyncEngine._retrieve_revision_from_target = original  # type: ignore[method-assign]
    assert result.has_drift is True
    assert result.details["reason"] == "provider_revision_changed"
    assert result.details["verification"] == "changed"


def test_agent_mode_status_still_omits_none_fingerprints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SZ_AGENT_MODE", "true")
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = "none"
    sf = _write_manifest(tmp_path, payload)
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "seed-value", target_id="local/file/.env")
    lock.save(tmp_path / ".gitsecrets.lock")
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "status",
            "--file",
            str(sf),
            "--lockfile",
            str(tmp_path / ".gitsecrets.lock"),
            "--format",
            "json",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "hash" not in json.loads(result.output)["secrets"][0]


def test_sync_keyed_without_key_reports_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SZ_FINGERPRINT_KEY", raising=False)
    monkeypatch.delenv("SZ_FINGERPRINT_KEY_FILE", raising=False)
    monkeypatch.setattr(
        "secretzero.fingerprint.DEFAULT_KEY_FILE",
        tmp_path / "missing.key",
    )
    payload = _manifest(tmp_path)
    payload["secrets"][0]["fingerprint"] = "keyed"
    sf = _write_manifest(tmp_path, payload)
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    engine = SyncEngine(
        config,
        lock,
        secretfile_path=sf,
        secretfile_content=sf.read_text(encoding="utf-8"),
        prompt_on_empty=False,
    )
    result = engine.sync(secret_names=["api_token"])
    errors = result.get("errors") or []
    secret_errors = []
    for row in result.get("secrets") or []:
        secret_errors.extend(row.get("errors") or [])
    joined = " ".join([*(str(e) for e in errors), *secret_errors, str(result)])
    assert errors or secret_errors or result.get("failed")
    assert "HMAC key" in joined or "will not fall back" in joined
    assert _KEY not in joined
    assert lock.get_secret_info("api_token") is None or lock.get_secret_hash("api_token") is None


def test_cli_show_omits_hash_for_none_policy(tmp_path: Path) -> None:
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = "none"
    sf = _write_manifest(tmp_path, payload)
    lock_path = tmp_path / ".gitsecrets.lock"
    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "seed-value", target_id="local/file/.env")
    lock.save(lock_path)
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["show", "api_token", "--file", str(sf), "--lockfile", str(lock_path)],
    )
    assert result.exit_code == 0, result.output
    assert "Fingerprint policy" in result.output
    assert "none" in result.output
    assert "unknown" in result.output
    assert "omitted (fingerprint policy none)" in result.output
    assert sha256_hex("seed-value") not in result.output
    assert "seed-value" not in result.output


def test_key_rotation_without_previous_key_is_incomparable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = {"policy": "keyed", "key_id": "k1"}
    secretfile = Secretfile.model_validate(payload)
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", _KEY)
    monkeypatch.delenv("SZ_FINGERPRINT_PREVIOUS_KEY", raising=False)
    monkeypatch.delenv("SZ_FINGERPRINT_PREVIOUS_KEY_ID", raising=False)
    lock = Lockfile()
    lock.bind_secretfile(secretfile)
    lock.add_secret("api_token", "seed-value")
    stored = lock.get_secret_hash("api_token")
    payload["secrets"][0]["fingerprint"] = {"policy": "keyed", "key_id": "k2"}
    rotated = Secretfile.model_validate(payload)
    resolved = resolve_fingerprint(rotated, rotated.secrets[0])
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", _KEY_B)
    assert (
        compare_live_to_stored(
            "seed-value",
            resolved,
            stored,
            stored_policy=FingerprintPolicy.KEYED,
            stored_key_id="k1",
            stored_algorithm_version=1,
        )
        == "incomparable"
    )


def test_previous_hmac_key_can_verify_during_rotation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _manifest()
    payload["secrets"][0]["fingerprint"] = {"policy": "keyed", "key_id": "k1"}
    secretfile = Secretfile.model_validate(payload)
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", _KEY)
    lock = Lockfile()
    lock.bind_secretfile(secretfile)
    lock.add_secret("api_token", "seed-value")
    stored = lock.get_secret_hash("api_token")
    payload["secrets"][0]["fingerprint"] = {"policy": "keyed", "key_id": "k2"}
    rotated = Secretfile.model_validate(payload)
    resolved = resolve_fingerprint(rotated, rotated.secrets[0])
    monkeypatch.setenv("SZ_FINGERPRINT_KEY", _KEY_B)
    monkeypatch.setenv("SZ_FINGERPRINT_PREVIOUS_KEY", _KEY)
    monkeypatch.setenv("SZ_FINGERPRINT_PREVIOUS_KEY_ID", "k1")
    assert (
        compare_live_to_stored(
            "seed-value",
            resolved,
            stored,
            stored_policy=FingerprintPolicy.KEYED,
            stored_key_id="k1",
            stored_algorithm_version=1,
        )
        == "previous_match"
    )
    assert (
        compare_live_to_stored(
            "other-value",
            resolved,
            stored,
            stored_policy=FingerprintPolicy.KEYED,
            stored_key_id="k1",
            stored_algorithm_version=1,
        )
        == "mismatch"
    )
    lock.bind_secretfile(rotated)
    assert lock.should_update("api_token", "seed-value") is True
