"""Shared lockfile state helpers for dashboard/graph/CLI surfaces."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

from secretzero.fingerprint import FingerprintPolicy, VerificationState
from secretzero.lockfile import Lockfile, SecretLockEntry
from secretzero.models import Secret, Secretfile, TargetConfig
from secretzero.secret_definition_hash import hash_secret_definition, stored_definition_hash
from secretzero.sync import SyncEngine


def kind_str(kind: Any) -> str:
    """Return normalized kind string for enum or plain values."""
    if isinstance(kind, Enum):
        return str(kind.value)
    return str(kind)


def target_id(target: TargetConfig) -> str:
    """Canonical target id matching SyncEngine lockfile semantics."""
    return SyncEngine._build_target_id(target)


def _target_record_tracked(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value)
    if isinstance(value, dict):
        return bool(value.get("tracked", True))
    return True


def lock_hash_for_target(
    entry: SecretLockEntry | None,
    tid: str,
    target: TargetConfig,
    siblings: list[TargetConfig] | None = None,
) -> str | None:
    """Resolve per-target hash from lockfile, including legacy target ids."""
    if not entry or not entry.targets:
        return None
    for alias in SyncEngine._target_id_aliases(target, siblings):
        found = entry.targets.get(alias)
        if isinstance(found, str) and found:
            return found
        if isinstance(found, dict) and _target_record_tracked(found):
            return None
    found = entry.targets.get(tid)
    if isinstance(found, str) and found:
        return found
    return None


def target_tracked_in_lockfile(
    entry: SecretLockEntry | None,
    tid: str,
    target: TargetConfig,
    siblings: list[TargetConfig] | None = None,
) -> bool:
    """True when the lockfile records this target, with or without a fingerprint."""
    if not entry or not entry.targets:
        return False
    for alias in SyncEngine._target_id_aliases(target, siblings):
        if alias in entry.targets and _target_record_tracked(entry.targets.get(alias)):
            return True
    return tid in entry.targets and _target_record_tracked(entry.targets.get(tid))


def secretfile_tracking_changed(
    lockfile: Lockfile,
    secretfile_path: Path | None,
    secretfile_content: str | None,
) -> bool:
    """True when the on-disk Secretfile differs from the lockfile's tracked copy."""
    if not secretfile_path or secretfile_content is None or lockfile.secretfile is None:
        return False
    return lockfile.secretfile_changed(secretfile_path, secretfile_content)


def definition_drift_for_secret(
    lockfile: Lockfile,
    secret: Secret,
    *,
    secretfile: Secretfile | None = None,
    secretfile_path: Path | None = None,
    secretfile_content: str | None = None,
) -> bool:
    """Return True when the secret definition changed since the last sync.

    Comparison runs only when the file-level Secretfile hash has changed.
    """
    if not secretfile_tracking_changed(lockfile, secretfile_path, secretfile_content):
        return False

    tracked = stored_definition_hash(lockfile, secret)
    if tracked is None:
        return False

    current = hash_secret_definition(secret, secretfile=secretfile)
    return tracked != current


def _entry_is_provisioned(entry: SecretLockEntry | None) -> bool:
    if entry is None:
        return False
    if entry.hash:
        return True
    if entry.targets:
        return True
    return bool(entry.created_at)


def sync_state_for_target(
    entry: SecretLockEntry | None,
    locked_hash: str | None,
    *,
    definition_drift: bool = False,
    target_tracked: bool | None = None,
) -> str:
    """Return sync state for a target: synced | pending | drift."""
    if definition_drift:
        return "drift"
    if not _entry_is_provisioned(entry):
        return "pending"
    tracked = target_tracked if target_tracked is not None else locked_hash is not None
    if not tracked:
        return "pending"
    policy = entry.effective_policy() if entry is not None else FingerprintPolicy.STANDARD
    if policy == FingerprintPolicy.NONE or not entry or not entry.hash:
        # Hashless provisioning can be tracked without claiming value verification.
        return "synced"
    if locked_hash is None:
        return "pending"
    if locked_hash == entry.hash:
        return "synced"
    return "drift"


def verification_for_entry(
    entry: SecretLockEntry | None,
    *,
    configured_policy: FingerprintPolicy | None = None,
) -> str:
    """Return an explicit verification state for status/MCP consumers."""
    if entry is None:
        return VerificationState.UNVERIFIED.value
    policy = configured_policy or entry.effective_policy()
    if policy == FingerprintPolicy.NONE:
        if entry.verification == VerificationState.CHANGED.value:
            return VerificationState.CHANGED.value
        return VerificationState.UNKNOWN.value
    if entry.verification:
        return entry.verification
    if entry.hash:
        return VerificationState.VERIFIED.value
    return VerificationState.UNVERIFIED.value


def sync_state_for_secret_target(
    lockfile: Lockfile,
    secret_name: str,
    target: TargetConfig,
    *,
    secret: Secret | None = None,
    secretfile: Secretfile | None = None,
    secretfile_path: Path | None = None,
    secretfile_content: str | None = None,
) -> str:
    """Resolve sync state for a secret/target pair using canonical lockfile logic."""
    definition_drift = False
    if secret is not None:
        definition_drift = definition_drift_for_secret(
            lockfile,
            secret,
            secretfile=secretfile,
            secretfile_path=secretfile_path,
            secretfile_content=secretfile_content,
        )

    entry = lockfile.get_secret_info(secret_name)
    tid = target_id(target)
    siblings = list(secret.targets) if secret is not None else None
    locked = lock_hash_for_target(entry, tid, target, siblings=siblings)
    tracked = target_tracked_in_lockfile(entry, tid, target, siblings=siblings)
    return sync_state_for_target(
        entry,
        locked,
        definition_drift=definition_drift,
        target_tracked=tracked,
    )
