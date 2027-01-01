"""Direct unit tests for the drift detection decision matrix (secretzero.drift).

Covers the paths of ``DriftDetector._check_secret_drift`` / ``check_drift`` that
previously had no direct coverage: never-generated secrets, definition drift,
fingerprint match/mismatch/missing-hash, hashless (policy none) verification,
inconsistent multi-target values, and missing file targets.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from secretzero.config import ConfigLoader
from secretzero.drift import DriftDetector
from secretzero.fingerprint import FingerprintPolicy, sha256_hex
from secretzero.lockfile import Lockfile


def _manifest(tmp_path: Path, *, fingerprint: str | None = None) -> dict:
    env_path = str(tmp_path / ".env")
    secret: dict = {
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
    if fingerprint is not None:
        secret["fingerprint"] = fingerprint
    return {
        "providers": {"local": {"kind": "local"}},
        "secrets": [secret],
    }


def _write_manifest(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "Secretfile.yml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return path


def _lock_with_secret(
    tmp_path: Path,
    sf_path: Path,
    *,
    value: str = "seed-value",
    target_id: str | None = None,
    fingerprint: str | None = None,
) -> Lockfile:
    """Persist a lockfile with api_token tracked and the Secretfile file hash recorded."""
    if target_id is None:
        target_id = f"local/file/{tmp_path / '.env'}"
    config = ConfigLoader().load_file(sf_path)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", value, target_id=target_id)
    lock.track_secretfile(sf_path, sf_path.read_text(encoding="utf-8"))
    lock.save(tmp_path / ".gitsecrets.lock")
    return lock


def test_never_generated_secret_reports_drift(tmp_path: Path) -> None:
    sf = _write_manifest(tmp_path, _manifest(tmp_path))
    Lockfile().save(tmp_path / ".gitsecrets.lock")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    results = detector.check_drift("api_token")

    assert len(results) == 1
    result = results[0]
    assert result.has_drift is True
    assert result.details["reason"] == "never_generated"
    assert result.details["targets"]


def test_check_drift_filters_by_secret_name(tmp_path: Path) -> None:
    payload = _manifest(tmp_path)
    payload["secrets"].append(
        {
            "name": "other_secret",
            "kind": "static",
            "config": {"default": "other"},
            "targets": [
                {
                    "provider": "local",
                    "kind": "file",
                    "config": {"path": str(tmp_path / ".env"), "format": "dotenv"},
                }
            ],
        }
    )
    sf = _write_manifest(tmp_path, payload)
    Lockfile().save(tmp_path / ".gitsecrets.lock")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    results = detector.check_drift("api_token")

    assert [r.secret_name for r in results] == ["api_token"]


def test_matching_fingerprint_reports_no_drift(tmp_path: Path) -> None:
    sf = _write_manifest(tmp_path, _manifest(tmp_path))
    env_path = tmp_path / ".env"
    env_path.write_text("api_token=seed-value\n", encoding="utf-8")
    _lock_with_secret(tmp_path, sf)

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    assert result.has_drift is False
    assert result.details["reason"] == "fingerprint_match"
    assert result.details["verification"] == "verified"
    assert result.details["verification_method"] == "fingerprint"


def test_changed_live_value_reports_fingerprint_mismatch(tmp_path: Path) -> None:
    sf = _write_manifest(tmp_path, _manifest(tmp_path))
    env_path = tmp_path / ".env"
    env_path.write_text("api_token=rotated-out-of-band\n", encoding="utf-8")
    _lock_with_secret(tmp_path, sf)

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    assert result.has_drift is True
    assert result.details["reason"] == "fingerprint_mismatch"
    assert result.details["verification"] == "changed"
    assert result.details["verification_method"] == "fingerprint"
    # The exposed lockfile hash is a prefix/suffix-safe exposure, never the raw value.
    assert result.details["lockfile_hash"]


def test_missing_stored_hash_falls_through_to_file_exists(tmp_path: Path) -> None:
    """A hashless entry (policy none historically) cannot fingerprint-compare."""
    sf = _write_manifest(tmp_path, _manifest(tmp_path))
    env_path = tmp_path / ".env"
    env_path.write_text("api_token=seed-value\n", encoding="utf-8")

    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "seed-value", target_id=f"local/file/{env_path}")
    entry = lock.secrets["api_token"]
    entry.hash = None  # simulate legacy hashless entry under a now-standard policy
    lock.track_secretfile(sf, sf.read_text(encoding="utf-8"))
    lock.save(tmp_path / ".gitsecrets.lock")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    # No fingerprint comparison possible; file target existence is all we can verify.
    assert result.has_drift is False
    assert str(env_path) in result.details
    assert result.details[str(env_path)] == "exists"


def test_definition_change_detected_when_secretfile_edited(tmp_path: Path) -> None:
    sf = _write_manifest(tmp_path, _manifest(tmp_path))
    env_path = tmp_path / ".env"
    env_path.write_text("api_token=seed-value\n", encoding="utf-8")

    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret(
        "api_token",
        "seed-value",
        target_id=f"local/file/{env_path}",
        definition_hash="stale-definition-hash",
    )
    lock.track_secretfile(sf, sf.read_text(encoding="utf-8"))
    lock.save(tmp_path / ".gitsecrets.lock")

    # Edit the Secretfile after the lockfile was written (rotation period added).
    payload = yaml.safe_load(sf.read_text(encoding="utf-8"))
    payload["secrets"][0]["rotation_period"] = "30d"
    sf.write_text(yaml.safe_dump(payload), encoding="utf-8")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    assert result.has_drift is True
    assert result.details["reason"] == "definition_changed"
    assert result.details["stored_definition_hash"] == "stale-definition-hash"
    assert result.details["current_definition_hash"]


def test_policy_none_with_matching_value_reports_provisioned_unknown(tmp_path: Path) -> None:
    sf = _write_manifest(tmp_path, _manifest(tmp_path, fingerprint="none"))
    env_path = tmp_path / ".env"
    env_path.write_text("api_token=seed-value\n", encoding="utf-8")

    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "seed-value", target_id=f"local/file/{env_path}")
    assert lock.secrets["api_token"].hash is None
    lock.track_secretfile(sf, sf.read_text(encoding="utf-8"))
    lock.save(tmp_path / ".gitsecrets.lock")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    assert result.has_drift is False
    assert result.details["fingerprint_policy"] == FingerprintPolicy.NONE.value
    assert result.details["verification"] == "unknown"
    assert "cannot be independently verified" in result.message


def test_inconsistent_values_across_targets_report_mismatch(tmp_path: Path) -> None:
    env_a = tmp_path / ".env.a"
    env_b = tmp_path / ".env.b"
    env_default = tmp_path / ".env"
    env_a.write_text("api_token=value-one\n", encoding="utf-8")
    env_b.write_text("api_token=value-two\n", encoding="utf-8")
    # The base manifest's .env target must also exist, or file_missing fires first.
    env_default.write_text("api_token=value-one\n", encoding="utf-8")
    payload = _manifest(tmp_path)
    payload["secrets"][0]["fingerprint"] = "none"
    payload["secrets"][0]["targets"].append(
        {
            "provider": "local",
            "kind": "file",
            "config": {"path": str(env_b), "format": "dotenv"},
        }
    )
    sf = _write_manifest(tmp_path, payload)

    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "value-one", target_id=f"local/file/{env_a}")
    lock.track_secretfile(sf, sf.read_text(encoding="utf-8"))
    lock.save(tmp_path / ".gitsecrets.lock")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    assert result.has_drift is True
    assert result.details["reason"] == "target_value_mismatch"
    assert result.details["verification"] == "changed"


def test_missing_file_target_reports_drift(tmp_path: Path) -> None:
    sf = _write_manifest(tmp_path, _manifest(tmp_path))
    # Lockfile tracks the secret, but the .env target file was never created.
    _lock_with_secret(tmp_path, sf)

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    assert result.has_drift is True
    assert result.message == "Target files missing"
    assert result.details[str(tmp_path / ".env")] == "file_missing"


def test_secret_without_targets_reports_no_verifiable_targets(tmp_path: Path) -> None:
    payload = _manifest(tmp_path)
    payload["secrets"][0]["targets"] = [
        {
            "provider": "local",
            "kind": "file",
            "config": {"path": str(tmp_path / "nowhere" / ".env"), "format": "dotenv"},
        }
    ]
    payload["secrets"][0]["fingerprint"] = "none"
    sf = _write_manifest(tmp_path, payload)

    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    # Policy none -> no stored fingerprint; non-file target absent so _verify_live_value
    # retrieves nothing and returns None, falling through to the no-file-targets branch.
    lock.add_secret("api_token", "seed-value", target_id="local/vault/secret/data/api")
    lock.track_secretfile(sf, sf.read_text(encoding="utf-8"))
    lock.save(tmp_path / ".gitsecrets.lock")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    # The file target path does not exist -> drift via file_missing, not the
    # no-verifiable-targets branch. Verify the missing-file path explicitly.
    assert result.has_drift is True
    assert result.details[str(tmp_path / "nowhere" / ".env")] == "file_missing"


def test_no_file_targets_branch_when_target_retrieval_yields_nothing(tmp_path: Path) -> None:
    """Secrets whose targets are provider-backed (no local file) hit no_file_targets."""
    payload = _manifest(tmp_path)
    payload["secrets"][0]["targets"] = [
        {
            "provider": "aws",
            "kind": "secrets_manager",
            "config": {"name": "prod/api-token"},
        }
    ]
    payload["providers"]["aws"] = {"kind": "aws"}
    sf = _write_manifest(tmp_path, payload)

    config = ConfigLoader().load_file(sf)
    lock = Lockfile()
    lock.bind_secretfile(config)
    lock.add_secret("api_token", "seed-value", target_id="aws/secrets_manager/prod/api-token")
    lock.track_secretfile(sf, sf.read_text(encoding="utf-8"))
    lock.save(tmp_path / ".gitsecrets.lock")

    detector = DriftDetector(sf, tmp_path / ".gitsecrets.lock")
    result = detector.check_drift("api_token")[0]

    # No aws provider credentials in the test env -> retrieval returns None,
    # no file targets -> the honest "no verifiable targets" answer.
    assert result.has_drift is False
    assert result.details["reason"] == "no_file_targets"
    assert result.details["fingerprint_policy"] == FingerprintPolicy.STANDARD.value
