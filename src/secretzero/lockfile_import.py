"""Import pre-seeded secret values from targets into the lockfile."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from secretzero.fingerprint import (
    FingerprintError,
    FingerprintPolicy,
    fingerprints_match,
    resolve_fingerprint,
)
from secretzero.lockfile import Lockfile, SecretLockEntry
from secretzero.models import Secret, Secretfile, Template
from secretzero.secret_definition_hash import hash_secret_definition
from secretzero.sync import SyncEngine


def _import_actor(engine: SyncEngine) -> dict[str, Any]:
    """Provenance actor for values read from targets during lockfile import."""
    return engine._target_provenance_actor(
        {
            "operation": "lockfile_import",
            "source": "target",
            "client": engine.sync_client,
        }
    )


def _lockfile_for(engine: SyncEngine, secret: Secret) -> Lockfile:
    return engine._lockfile_for(secret)


def _fingerprint_for(engine: SyncEngine, secret_name: str, value: Any) -> str | None:
    lockfile = engine._lockfile_for_name(secret_name)
    return lockfile.fingerprint_secret_value(secret_name, value)


def _values_consistent(engine: SyncEngine, secret_name: str, left: Any, right: Any) -> bool:
    """Compare retrieved values without persisting a fingerprint."""
    left_fp = _fingerprint_for(engine, secret_name, left)
    right_fp = _fingerprint_for(engine, secret_name, right)
    if left_fp is None and right_fp is None:
        return left == right
    return fingerprints_match(left_fp, right_fp)


def _hashes_and_targets_current(
    entry: SecretLockEntry | None,
    canonical: str | None,
    matched_targets: list[str],
    *,
    policy: FingerprintPolicy,
) -> bool:
    """True when secret-level and per-target fingerprints already match retrieved values."""
    if entry is None:
        return False
    if policy == FingerprintPolicy.NONE:
        tracked = set(entry.targets.keys())
        return tracked.issuperset(set(matched_targets))
    if canonical is None or not fingerprints_match(entry.hash, canonical):
        return False
    tracked = set(entry.targets.keys())
    if not tracked.issuperset(set(matched_targets)):
        return False
    return all(
        fingerprints_match(entry.target_fingerprint(tid), canonical) for tid in matched_targets
    )


def _retrieve_plain(engine: SyncEngine, secret: Secret) -> tuple[str | None, str | None]:
    """Return (value, first_target_id) from the first target that yields a value."""
    for tc in secret.targets:
        val = engine._retrieve_from_target(secret.name, tc)
        if val is not None:
            return val, engine._build_target_id(tc)
    return None, None


def _record_revisions(
    engine: SyncEngine,
    lockfile: Lockfile,
    secret_name: str,
    secret: Secret,
    matched_targets: list[str],
) -> None:
    for tc in secret.targets:
        tid = engine._build_target_id(tc)
        if tid not in matched_targets:
            continue
        revision = engine._retrieve_revision_from_target(secret.name, tc)
        lockfile.record_provider_revision(secret_name, tid, revision)


def _apply_plain_import(
    engine: SyncEngine,
    secret: Secret,
    *,
    dry_run: bool,
) -> dict[str, Any]:
    name = secret.name
    out: dict[str, Any] = {"secret": name, "kind": "plain", "status": "skipped", "detail": ""}
    lockfile = _lockfile_for(engine, secret)
    resolved = resolve_fingerprint(engine.secretfile, secret)
    out["fingerprint_policy"] = resolved.policy.value

    if not secret.targets:
        out["detail"] = "no_targets"
        return out

    value, _first_tid = _retrieve_plain(engine, secret)
    if value is None:
        out["detail"] = "not_retrievable"
        out["verification"] = "unknown"
        return out

    try:
        canonical = lockfile.fingerprint_secret_value(name, value)
    except FingerprintError as exc:
        out["status"] = "error"
        out["detail"] = str(exc)
        out["verification"] = "unknown"
        return out

    matched_targets: list[str] = []

    for tc in secret.targets:
        got = engine._retrieve_from_target(name, tc)
        if got is None:
            continue
        if not _values_consistent(engine, name, got, value):
            out["detail"] = "target_value_mismatch"
            out["status"] = "error"
            out["verification"] = "changed"
            return out
        matched_targets.append(engine._build_target_id(tc))

    if not matched_targets:
        out["detail"] = "not_retrievable"
        out["verification"] = "unknown"
        return out

    def_hash = hash_secret_definition(secret, secretfile=engine.secretfile)
    entry = lockfile.get_secret_info(name)
    if _hashes_and_targets_current(entry, canonical, matched_targets, policy=resolved.policy):
        if not dry_run:
            lockfile.record_definition_hash(name, def_hash)
            _record_revisions(engine, lockfile, name, secret, matched_targets)
            for tid in matched_targets:
                lockfile.record_target_update(name, tid, actor=_import_actor(engine))
        out["status"] = "unchanged"
        if resolved.policy == FingerprintPolicy.NONE:
            out["detail"] = "targets_tracked_value_unverified"
            out["verification"] = "unknown"
        else:
            out["detail"] = "hash_and_targets_current"
            out["verification"] = "verified"
        return out

    if dry_run:
        out["status"] = "would_import" if not entry else "would_update"
        out["detail"] = "dry_run"
        return out

    try:
        for tid in matched_targets:
            lockfile.add_secret(name, value, target_id=tid, definition_hash=def_hash)
            lockfile.record_target_update(name, tid, actor=_import_actor(engine))
        _record_revisions(engine, lockfile, name, secret, matched_targets)
    except FingerprintError as exc:
        out["status"] = "error"
        out["detail"] = str(exc)
        out["verification"] = "unknown"
        return out

    out["status"] = "imported" if not entry else "updated"
    out["detail"] = f"targets={len(matched_targets)}"
    out["verification"] = "unknown" if resolved.policy == FingerprintPolicy.NONE else "verified"
    return out


def _import_template_fields(
    engine: SyncEngine,
    secret: Secret,
    template: Template,
    *,
    dry_run: bool,
) -> dict[str, Any]:
    name = secret.name
    out: dict[str, Any] = {
        "secret": name,
        "kind": "template",
        "status": "skipped",
        "fields": [],
        "detail": "",
    }

    any_change = False
    any_error = False
    lockfile = _lockfile_for(engine, secret)
    resolved = resolve_fingerprint(engine.secretfile, secret)

    def_hash = hash_secret_definition(secret, secretfile=engine.secretfile)

    for field_name, field_def in template.fields.items():
        field_secret_name = f"{name}.{field_name}"
        all_targets = field_def.targets + template.targets
        if not all_targets:
            out["fields"].append({"field": field_name, "status": "skipped", "detail": "no_targets"})
            continue

        value: str | None = None
        for tc in all_targets:
            value = engine._retrieve_from_target(field_name, tc)
            if value is not None:
                break
        if value is None:
            out["fields"].append(
                {"field": field_name, "status": "skipped", "detail": "not_retrievable"}
            )
            continue

        try:
            canonical = lockfile.fingerprint_secret_value(field_secret_name, value)
        except FingerprintError as exc:
            out["fields"].append({"field": field_name, "status": "error", "detail": str(exc)})
            any_error = True
            continue

        matched: list[str] = []
        mismatch = False
        for tc in all_targets:
            got = engine._retrieve_from_target(field_name, tc)
            if got is None:
                continue
            if not _values_consistent(engine, field_secret_name, got, value):
                out["fields"].append(
                    {"field": field_name, "status": "error", "detail": "target_value_mismatch"}
                )
                any_error = True
                mismatch = True
                matched = []
                break
            matched.append(engine._build_target_id(tc))

        if mismatch or not matched:
            continue

        entry = lockfile.get_secret_info(field_secret_name)
        if _hashes_and_targets_current(entry, canonical, matched, policy=resolved.policy):
            if not dry_run:
                lockfile.record_definition_hash(field_secret_name, def_hash)
                for tid in matched:
                    lockfile.record_target_update(
                        field_secret_name, tid, actor=_import_actor(engine)
                    )
            out["fields"].append({"field": field_name, "status": "unchanged", "detail": "current"})
            continue

        any_change = True
        if dry_run:
            out["fields"].append(
                {
                    "field": field_name,
                    "status": "would_import" if not entry else "would_update",
                    "detail": "dry_run",
                }
            )
            continue

        try:
            for tid in matched:
                lockfile.add_secret(
                    field_secret_name, value, target_id=tid, definition_hash=def_hash
                )
                lockfile.record_target_update(field_secret_name, tid, actor=_import_actor(engine))
        except FingerprintError as exc:
            out["fields"].append({"field": field_name, "status": "error", "detail": str(exc)})
            any_error = True
            continue
        out["fields"].append({"field": field_name, "status": "imported", "detail": ""})

    if any_error:
        out["status"] = "error"
        out["detail"] = "field_errors"
    elif any_change and dry_run:
        out["status"] = "would_change"
    elif any_change:
        out["status"] = "imported"
    else:
        out["status"] = "unchanged"
        out["detail"] = "no_field_changes"
    return out


def run_lockfile_import(
    engine: SyncEngine,
    *,
    secretfile: Secretfile,
    secretfile_path: Path,
    secretfile_content: str,
    secret_names: list[str] | None = None,
    active_var_files: list[Path] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Refresh stale lockfile target IDs, then import/update hashes from live targets.

    Does not write to targets; only reads and updates the lockfile (unless *dry_run*).

    Returns:
        Summary dict with ``refresh``, ``details`` (per secret), and counters.
    """
    scoped = secretfile.secrets
    if secret_names:
        wanted = set(secret_names)
        scoped = [s for s in secretfile.secrets if s.name in wanted]

    engine._enforce_provider_identity_policies(scoped)

    refresh = engine.refresh_lockfile_targets(
        secret_names=list(secret_names) if secret_names else None,
        dry_run=dry_run,
    )

    details: list[dict[str, Any]] = []
    imported = updated = unchanged = skipped = errors = 0
    would_apply = 0

    for secret in scoped:
        try:
            if secret.kind.startswith("templates."):
                tname = secret.kind.split(".", 1)[1]
                tmpl = secretfile.templates.get(tname)
                if not tmpl:
                    details.append(
                        {
                            "secret": secret.name,
                            "kind": "template",
                            "status": "error",
                            "detail": f"unknown_template:{tname}",
                        }
                    )
                    errors += 1
                    continue
                row = _import_template_fields(engine, secret, tmpl, dry_run=dry_run)
                details.append(row)
                st = row.get("status")
                if dry_run and st == "would_change":
                    would_apply += 1
                elif st == "imported":
                    imported += 1
                elif st == "unchanged":
                    unchanged += 1
                elif st == "error":
                    errors += 1
                else:
                    skipped += 1
            else:
                row = _apply_plain_import(engine, secret, dry_run=dry_run)
                details.append(row)
                st = row.get("status")
                if dry_run and str(st).startswith("would_"):
                    would_apply += 1
                elif st == "imported":
                    imported += 1
                elif st == "updated":
                    updated += 1
                elif st == "unchanged":
                    unchanged += 1
                elif st == "error":
                    errors += 1
                else:
                    skipped += 1
        except Exception as exc:
            details.append(
                {"secret": secret.name, "status": "error", "detail": str(exc), "kind": "plain"}
            )
            errors += 1

    should_track_source = (
        imported
        or updated
        or bool(refresh.get("mismatch_targets", 0) or refresh.get("mismatch_secrets", 0))
    )
    # Full import still refreshes Secretfile tracking/identity after an all-unchanged
    # reconcile so status definition-drift and provenance stay aligned with targets.
    reconciled = imported or updated or unchanged
    if not dry_run and (should_track_source or (not secret_names and reconciled)):
        engine.lockfile.track_secretfile(
            secretfile_path,
            secretfile_content,
            sync_identity=engine._resolve_sync_identity(),
        )
        engine.lockfile.track_variable_context(
            list(active_var_files or []),
            dict(secretfile.variables or {}),
        )

    return {
        "dry_run": dry_run,
        "refresh": refresh,
        "imported": imported,
        "updated": updated,
        "unchanged": unchanged,
        "skipped": skipped,
        "errors": errors,
        "would_apply": would_apply,
        "details": details,
    }
