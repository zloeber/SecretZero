"""Configurable secret fingerprinting policies.

Secret value fingerprints are distinct from Secretfile / definition hashes.
Definition hashes cover structural config only and always use unkeyed SHA-256.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

STANDARD_ALGORITHM = "sha256"
STANDARD_ALGORITHM_VERSION = 1
KEYED_ALGORITHM = "hmac-sha256"
KEYED_ALGORITHM_VERSION = 1

DEFAULT_KEY_ENV = "SZ_FINGERPRINT_KEY"
DEFAULT_KEY_FILE_ENV = "SZ_FINGERPRINT_KEY_FILE"
DEFAULT_PREVIOUS_KEY_ENV = "SZ_FINGERPRINT_PREVIOUS_KEY"
DEFAULT_PREVIOUS_KEY_ID_ENV = "SZ_FINGERPRINT_PREVIOUS_KEY_ID"
DEFAULT_KEY_ID_ENV = "SZ_FINGERPRINT_KEY_ID"
DEFAULT_KEY_FILE = Path.home() / ".config" / "secretzero" / "fingerprint.key"

_MIN_KEY_BYTES = 16


class FingerprintPolicy(str, Enum):
    """How secret values produce persisted fingerprints."""

    STANDARD = "standard"
    KEYED = "keyed"
    NONE = "none"


class VerificationState(str, Enum):
    """What SecretZero can honestly say about a secret's current value."""

    VERIFIED = "verified"
    CHANGED = "changed"
    UNKNOWN = "unknown"
    UNVERIFIED = "unverified"


class FingerprintError(Exception):
    """Fingerprint policy or key configuration error (never includes key material)."""


@dataclass(frozen=True)
class ResolvedFingerprint:
    """Effective fingerprint settings for one secret."""

    policy: FingerprintPolicy
    key_id: str
    algorithm: str | None
    algorithm_version: int | None


@dataclass(frozen=True)
class FingerprintDigest:
    """Computed fingerprint metadata. ``digest`` is omitted for policy ``none``."""

    policy: FingerprintPolicy
    digest: str | None
    algorithm: str | None
    algorithm_version: int | None
    key_id: str | None


def canonicalize_secret_value(value: Any) -> bytes:
    """Return the canonical bytes used by every secret-value fingerprint.

    Strings are UTF-8 encoded as-is. Structured values use canonical JSON
    (sorted keys, compact separators), matching historical lockfile hashing.
    """
    if isinstance(value, str):
        normalized = value
    else:
        normalized = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return normalized.encode()


def sha256_hex(value: Any) -> str:
    """Unkeyed SHA-256 hex digest of a canonical secret or metadata payload."""
    return hashlib.sha256(canonicalize_secret_value(value)).hexdigest()


def _normalize_policy(value: Any) -> FingerprintPolicy:
    if isinstance(value, FingerprintPolicy):
        return value
    if value is None:
        return FingerprintPolicy.STANDARD
    text = str(value).strip().lower()
    try:
        return FingerprintPolicy(text)
    except ValueError as exc:
        allowed = ", ".join(p.value for p in FingerprintPolicy)
        raise ValueError(
            f"Invalid fingerprint policy {value!r}; expected one of: {allowed}"
        ) from exc


def resolve_fingerprint(
    secretfile: Any,
    secret: Any | None = None,
) -> ResolvedFingerprint:
    """Resolve fingerprint policy with per-secret override over global defaults.

    Precedence (highest first):
    1. ``secrets[].fingerprint``
    2. top-level ``fingerprint.policy`` / ``fingerprint.key_id``
    3. ``defaults.fingerprint``
    4. built-in ``standard``
    """
    global_policy = FingerprintPolicy.STANDARD
    global_key_id = "default"

    defaults = getattr(secretfile, "defaults", None) if secretfile is not None else None
    if defaults is not None:
        default_fp = getattr(defaults, "fingerprint", None)
        if default_fp is not None:
            if isinstance(default_fp, str) or isinstance(default_fp, FingerprintPolicy):
                global_policy = _normalize_policy(default_fp)
            else:
                policy_val = getattr(default_fp, "policy", None)
                if policy_val is not None:
                    global_policy = _normalize_policy(policy_val)
                key_val = getattr(default_fp, "key_id", None)
                if key_val:
                    global_key_id = str(key_val)

    top = getattr(secretfile, "fingerprint", None) if secretfile is not None else None
    if top is not None:
        policy_val = getattr(top, "policy", None)
        if policy_val is not None:
            global_policy = _normalize_policy(policy_val)
        key_val = getattr(top, "key_id", None)
        if key_val:
            global_key_id = str(key_val)

    policy = global_policy
    key_id = global_key_id
    override = getattr(secret, "fingerprint", None) if secret is not None else None
    if override is not None:
        if isinstance(override, str) or isinstance(override, FingerprintPolicy):
            policy = _normalize_policy(override)
        else:
            policy_val = getattr(override, "policy", None)
            if policy_val is not None:
                policy = _normalize_policy(policy_val)
            key_val = getattr(override, "key_id", None)
            if key_val:
                key_id = str(key_val)

    env_key_id = os.environ.get(DEFAULT_KEY_ID_ENV, "").strip()
    if env_key_id and policy == FingerprintPolicy.KEYED and override is None:
        # Env key id applies when the secret did not pin its own identifier.
        if top is None or not getattr(top, "key_id", None):
            key_id = env_key_id

    if policy == FingerprintPolicy.STANDARD:
        return ResolvedFingerprint(
            policy=policy,
            key_id=key_id,
            algorithm=STANDARD_ALGORITHM,
            algorithm_version=STANDARD_ALGORITHM_VERSION,
        )
    if policy == FingerprintPolicy.KEYED:
        return ResolvedFingerprint(
            policy=policy,
            key_id=key_id,
            algorithm=KEYED_ALGORITHM,
            algorithm_version=KEYED_ALGORITHM_VERSION,
        )
    return ResolvedFingerprint(
        policy=FingerprintPolicy.NONE,
        key_id=key_id,
        algorithm=None,
        algorithm_version=None,
    )


def _read_key_file(path: Path) -> bytes:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise FingerprintError(f"Unable to read fingerprint key file ({path.name})") from exc
    key = raw.strip()
    if not key:
        raise FingerprintError("Fingerprint key file is empty")
    return key


def load_hmac_key(*, required: bool = True) -> bytes | None:
    """Load the current HMAC key from the environment or a protected file.

    Search order:
    1. ``SZ_FINGERPRINT_KEY``
    2. ``SZ_FINGERPRINT_KEY_FILE``
    3. ``~/.config/secretzero/fingerprint.key`` when that file exists

    Never logs or returns the key through error messages.
    """
    env_key = os.environ.get(DEFAULT_KEY_ENV)
    if env_key is not None and env_key != "":
        key = env_key.encode()
        if len(key) < _MIN_KEY_BYTES:
            raise FingerprintError("Fingerprint HMAC key is too short; use at least 16 bytes")
        return key

    file_override = os.environ.get(DEFAULT_KEY_FILE_ENV, "").strip()
    candidates: list[Path] = []
    if file_override:
        candidates.append(Path(file_override).expanduser())
    elif DEFAULT_KEY_FILE.exists():
        candidates.append(DEFAULT_KEY_FILE)

    for path in candidates:
        key = _read_key_file(path)
        if len(key) < _MIN_KEY_BYTES:
            raise FingerprintError("Fingerprint HMAC key is too short; use at least 16 bytes")
        return key

    if required:
        raise FingerprintError(
            "Keyed fingerprinting requires an HMAC key. Set SZ_FINGERPRINT_KEY "
            "or SZ_FINGERPRINT_KEY_FILE; SecretZero will not fall back to unkeyed SHA-256."
        )
    return None


def load_previous_hmac_key() -> tuple[str, bytes] | None:
    """Return ``(previous_key_id, key)`` when a rotation window is configured."""
    prev = os.environ.get(DEFAULT_PREVIOUS_KEY_ENV)
    prev_id = os.environ.get(DEFAULT_PREVIOUS_KEY_ID_ENV, "").strip()
    if not prev:
        return None
    if not prev_id:
        raise FingerprintError(
            "SZ_FINGERPRINT_PREVIOUS_KEY is set but SZ_FINGERPRINT_PREVIOUS_KEY_ID is missing"
        )
    key = prev.encode()
    if len(key) < _MIN_KEY_BYTES:
        raise FingerprintError("Previous fingerprint HMAC key is too short; use at least 16 bytes")
    return prev_id, key


def compute_fingerprint(value: Any, resolved: ResolvedFingerprint) -> FingerprintDigest:
    """Compute a fingerprint for *value* under the resolved policy.

    Policy ``none`` returns no digest. Policy ``keyed`` fails closed when the
    HMAC key is unavailable.
    """
    if resolved.policy == FingerprintPolicy.NONE:
        return FingerprintDigest(
            policy=FingerprintPolicy.NONE,
            digest=None,
            algorithm=None,
            algorithm_version=None,
            key_id=None,
        )

    payload = canonicalize_secret_value(value)
    if resolved.policy == FingerprintPolicy.STANDARD:
        digest = hashlib.sha256(payload).hexdigest()
        return FingerprintDigest(
            policy=FingerprintPolicy.STANDARD,
            digest=digest,
            algorithm=STANDARD_ALGORITHM,
            algorithm_version=STANDARD_ALGORITHM_VERSION,
            key_id=None,
        )

    key = load_hmac_key(required=True)
    assert key is not None
    digest = hmac.new(key, payload, hashlib.sha256).hexdigest()
    return FingerprintDigest(
        policy=FingerprintPolicy.KEYED,
        digest=digest,
        algorithm=KEYED_ALGORITHM,
        algorithm_version=KEYED_ALGORITHM_VERSION,
        key_id=resolved.key_id,
    )


def compute_fingerprint_with_key(
    value: Any,
    resolved: ResolvedFingerprint,
    key: bytes,
) -> str:
    """HMAC-SHA256 digest using an explicit key (rotation / previous-key verify)."""
    if resolved.policy != FingerprintPolicy.KEYED:
        raise FingerprintError("Explicit HMAC keys apply only to keyed fingerprinting")
    payload = canonicalize_secret_value(value)
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def fingerprints_match(left: str | None, right: str | None) -> bool:
    """Timing-safe equality for fingerprint hex digests."""
    if not left or not right:
        return False
    if len(left) != len(right):
        return False
    return hmac.compare_digest(left, right)


def compare_live_to_stored(
    value: Any,
    resolved: ResolvedFingerprint,
    stored_digest: str | None,
    *,
    stored_policy: FingerprintPolicy | str | None = None,
    stored_key_id: str | None = None,
    stored_algorithm_version: int | None = None,
) -> str:
    """Compare a live value to a stored fingerprint without leaking key material.

    Returns one of: ``match``, ``previous_match``, ``mismatch``,
    ``incomparable``, or ``missing``.
    """
    if resolved.policy == FingerprintPolicy.NONE:
        return "incomparable"
    if not stored_digest:
        return "missing"

    if stored_policy is not None:
        try:
            stored = (
                stored_policy
                if isinstance(stored_policy, FingerprintPolicy)
                else FingerprintPolicy(str(stored_policy))
            )
        except ValueError:
            stored = FingerprintPolicy.STANDARD
        if stored != resolved.policy:
            return "incomparable"

    if resolved.policy == FingerprintPolicy.STANDARD:
        live = compute_fingerprint(value, resolved).digest
        return "match" if fingerprints_match(live, stored_digest) else "mismatch"

    stored_version = stored_algorithm_version or KEYED_ALGORITHM_VERSION
    if stored_version != resolved.algorithm_version:
        return "incomparable"

    stored_id = stored_key_id or "default"
    if stored_id == resolved.key_id:
        live = compute_fingerprint(value, resolved).digest
        return "match" if fingerprints_match(live, stored_digest) else "mismatch"

    previous = load_previous_hmac_key()
    if previous is None:
        return "incomparable"
    previous_id, previous_key = previous
    if previous_id != stored_id:
        return "incomparable"
    live_previous = compute_fingerprint_with_key(value, resolved, previous_key)
    if fingerprints_match(live_previous, stored_digest):
        return "previous_match"
    return "mismatch"


def expose_fingerprint(policy: FingerprintPolicy | str | None, digest: str | None) -> str | None:
    """Return a digest for CLI/MCP only when the active policy allows exposure."""
    if digest is None:
        return None
    resolved_policy = (
        _normalize_policy(policy) if policy is not None else FingerprintPolicy.STANDARD
    )
    if resolved_policy == FingerprintPolicy.NONE:
        return None
    return digest


def public_fingerprint_fields(
    *,
    policy: FingerprintPolicy | str | None,
    digest: str | None,
    algorithm: str | None = None,
    algorithm_version: int | None = None,
    key_id: str | None = None,
    verification: str | None = None,
    verification_method: str | None = None,
) -> dict[str, Any]:
    """Metadata-only fingerprint view for CLI, MCP, and API consumers."""
    resolved_policy = (
        _normalize_policy(policy) if policy is not None else FingerprintPolicy.STANDARD
    )
    payload: dict[str, Any] = {
        "fingerprint_policy": resolved_policy.value,
        "verification": verification or VerificationState.UNVERIFIED.value,
    }
    if verification_method:
        payload["verification_method"] = verification_method
    exposed = expose_fingerprint(resolved_policy, digest)
    if exposed is not None:
        payload["fingerprint"] = exposed
        payload["hash"] = exposed
    if resolved_policy != FingerprintPolicy.NONE:
        if algorithm:
            payload["fingerprint_algorithm"] = algorithm
        if algorithm_version is not None:
            payload["fingerprint_algorithm_version"] = algorithm_version
        if resolved_policy == FingerprintPolicy.KEYED and key_id:
            payload["fingerprint_key_id"] = key_id
    return payload
