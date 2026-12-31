"""Code intelligence helpers for SecretZero sidecars and codebase-memory-mcp.

Produces ``.secretzero/secrets_overlay.json`` for relational secret metadata and
optional ``~/.metagit.yml`` fragments. Graph indexing and blast-radius queries
go through `codebase-memory-mcp <https://github.com/DeusData/codebase-memory-mcp>`_.

The overlay is written only into a ``.secretzero`` directory that already exists
(typically created by ``secretzero discover``). Set ``SZ_SECRETS_OVERLAY=1`` to
create that directory anyway. ``SZ_NO_SECRETS_OVERLAY=1`` skips the write.

Legacy ``SZ_*_GITNEXUS_*`` environment variables are still honored as aliases.
Reads of ``discovery_bindings.json`` fall back to a leftover ``.gitnexus``
directory, but SecretZero never writes ``.gitnexus``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

from secretzero.models import Secretfile

OVERLAY_SCHEMA_VERSION = "1"
SECRET_BINDING_KIND = "secretzero.secret_binding"
SIDECAR_DIRNAME = ".secretzero"
LEGACY_SIDECAR_DIRNAME = ".gitnexus"
CBM_BIN = "codebase-memory-mcp"

_TRUE = {"1", "true", "yes"}


def _env_truthy(*names: str) -> bool:
    for name in names:
        if os.environ.get(name, "").strip().lower() in _TRUE:
            return True
    return False


def secrets_overlay_disabled() -> bool:
    return _env_truthy("SZ_NO_SECRETS_OVERLAY", "SZ_NO_GITNEXUS_OVERLAY")


def secrets_overlay_forced() -> bool:
    """True when the operator asked to create ``.secretzero`` even if none exists."""
    return _env_truthy("SZ_SECRETS_OVERLAY", "SZ_GITNEXUS_OVERLAY")


def _git_toplevel(start: Path) -> Path | None:
    """Return the git work tree that contains ``start``, if any."""
    cwd = start if start.is_dir() else start.parent
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    text = result.stdout.strip()
    return Path(text) if text else None


def _candidate_roots(secretfile_path: Path, repo_root: Path) -> list[Path]:
    secretfile_dir = secretfile_path.parent.resolve()
    root = repo_root.resolve()
    candidates: list[Path] = []
    toplevel = _git_toplevel(root if root.is_dir() else root.parent)
    if toplevel is None:
        toplevel = _git_toplevel(secretfile_dir)
    if toplevel is not None:
        candidates.append(toplevel)
    candidates.append(root)
    candidates.append(secretfile_dir)
    seen: set[Path] = set()
    ordered: list[Path] = []
    for path in candidates:
        try:
            key = path.resolve()
        except OSError:
            key = path
        if key in seen:
            continue
        seen.add(key)
        ordered.append(path)
    return ordered


def resolve_sidecar_dir(
    secretfile_path: Path,
    repo_root: Path,
    *,
    create: bool = False,
) -> Path | None:
    """Find an existing ``.secretzero`` directory.

    Prefers the git work-tree sidecar, then ``repo_root``, then the Secretfile
    directory. A new directory is created only when ``create`` is true.
    """
    secretfile_dir = secretfile_path.parent.resolve()
    for root in _candidate_roots(secretfile_path, repo_root):
        path = root / SIDECAR_DIRNAME
        if path.is_dir():
            return path
    if not create:
        return None
    dest = secretfile_dir / SIDECAR_DIRNAME
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def metagit_registry_enabled() -> bool:
    return _env_truthy("SZ_METAGIT_REGISTRY")


def _repo_slug(repo_root: Path) -> str:
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if r.returncode == 0 and r.stdout.strip():
            return Path(r.stdout.strip()).name
    except OSError:
        pass
    return repo_root.name or "repo"


def _count_source_files(repo_root: Path, *, limit: int = 8000) -> int:
    """Rough file count for density scoring (extension-heuristic, capped)."""
    exts = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".kt"}
    n = 0
    for p in repo_root.rglob("*"):
        if n >= limit:
            break
        if p.is_file() and p.suffix.lower() in exts:
            if "node_modules" in p.parts or ".venv" in p.parts:
                continue
            n += 1
    return max(n, 1)


def secret_density_score(secret_count: int, repo_root: Path) -> float:
    """Heuristic secrets-per-source-file ratio for MetaGit dashboards."""
    denom = _count_source_files(repo_root)
    return round(float(secret_count) / float(denom), 6)


def _bindings_from_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    bindings = raw.get("bindings")
    return bindings if isinstance(bindings, dict) else {}


def load_discovery_bindings(repo_root: Path) -> dict[str, Any]:
    current = _bindings_from_file(repo_root / SIDECAR_DIRNAME / "discovery_bindings.json")
    if current:
        return current
    return _bindings_from_file(repo_root / LEGACY_SIDECAR_DIRNAME / "discovery_bindings.json")


def build_secrets_overlay(
    secretfile: Secretfile,
    *,
    secretfile_path: Path,
    repo_root: Path,
    discovery_bindings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build secrets_overlay.json payload for graph and agent consumers."""
    root = repo_root.resolve()
    bindings_map = (
        discovery_bindings if discovery_bindings is not None else load_discovery_bindings(root)
    )
    slug = _repo_slug(root)
    secrets_out: dict[str, Any] = {}
    for s in secretfile.secrets:
        b_raw = bindings_map.get(s.name)
        b = b_raw if isinstance(b_raw, dict) else {}
        symbol_ids: list[str] = []
        sid = b.get("symbol_id")
        if isinstance(sid, str) and sid.strip():
            symbol_ids.append(sid.strip())
        extra = b.get("symbol_ids")
        if isinstance(extra, list):
            for item in extra:
                if isinstance(item, str) and item.strip() and item not in symbol_ids:
                    symbol_ids.append(item.strip())
        fqns: list[str] = []
        sfqn = b.get("symbol_fqn")
        if isinstance(sfqn, str) and sfqn.strip():
            fqns.append(sfqn.strip())
        for f in b.get("fqns") or []:
            if isinstance(f, str) and f.strip() and f not in fqns:
                fqns.append(f.strip())
        containing = b.get("containing_symbol")
        source_file = b.get("source_file")
        line_no = b.get("line_number")
        uri_name = quote(s.name, safe="")
        entry: dict[str, Any] = {
            "kind": SECRET_BINDING_KIND,
            "process_tags": list(s.process_tags),
            "symbol_ids": symbol_ids,
            "fqns": fqns,
            "containing_symbol": containing if isinstance(containing, str) else None,
            "mcp_resource_uri": f"secretzero://repo/{slug}/secret/{uri_name}/usage",
        }
        refs: list[dict[str, Any]] = []
        if isinstance(source_file, str) and source_file:
            ref: dict[str, Any] = {"file": source_file}
            if isinstance(line_no, int) and line_no > 0:
                ref["line"] = line_no
            refs.append(ref)
        entry["source_refs"] = refs
        secrets_out[s.name] = entry

    return {
        "schema_version": OVERLAY_SCHEMA_VERSION,
        "schema_profile": "secretzero.secret_overlay.v1",
        "repo_slug": slug,
        "repo_root": str(root),
        "secretfile": str(secretfile_path.resolve()),
        "generated_at": datetime.now(UTC).isoformat(),
        "secrets": secrets_out,
    }


def write_secrets_overlay(
    secretfile_path: Path,
    overlay: dict[str, Any],
    *,
    out_dir: Path | None = None,
) -> Path:
    dest = out_dir if out_dir is not None else secretfile_path.parent / SIDECAR_DIRNAME
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "secrets_overlay.json"
    path.write_text(json.dumps(overlay, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return path


def merge_metagit_registry(secretfile_path: Path, secretfile: Secretfile) -> Path | None:
    """Merge SecretZero inventory metadata into ~/.metagit.yml when enabled."""
    if not metagit_registry_enabled():
        return None
    root = secretfile_path.parent.resolve()
    score = secret_density_score(len(secretfile.secrets), root)
    entry = {
        "secretfile": str(secretfile_path.resolve()),
        "repo_root": str(root),
        "secret_count": len(secretfile.secrets),
        "secret_density_score": score,
        "updated_at": datetime.now(UTC).isoformat(),
        "process_tags_present": sorted(
            {tag for s in secretfile.secrets for tag in (s.process_tags or [])}
        ),
    }
    home = Path.home()
    mg_path = home / ".metagit.yml"
    data: dict[str, Any] = {}
    if mg_path.is_file():
        try:
            loaded = yaml.safe_load(mg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, yaml.YAMLError):
            data = {}
    sz = data.get("secretzero")
    if not isinstance(sz, dict):
        sz = {}
    repos = sz.get("repos")
    if not isinstance(repos, dict):
        repos = {}
    repos[str(root)] = entry
    sz["repos"] = repos
    data["secretzero"] = sz
    mg_path.write_text(yaml.dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return mg_path


def emit_code_intel_sidecars(
    *,
    secretfile_path: Path,
    secretfile: Secretfile,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Write overlay (and optionally MetaGit registry). Returns summary dict.

    Does not create ``.secretzero`` unless that directory already exists or
    ``SZ_SECRETS_OVERLAY`` is set. ``SZ_NO_SECRETS_OVERLAY`` always wins.
    """
    if secrets_overlay_disabled():
        reason = (
            "SZ_NO_SECRETS_OVERLAY"
            if _env_truthy("SZ_NO_SECRETS_OVERLAY")
            else "SZ_NO_GITNEXUS_OVERLAY"
        )
        return {"skipped": True, "reason": reason}
    root = repo_root if repo_root is not None else secretfile_path.parent.resolve()
    out_dir = resolve_sidecar_dir(
        secretfile_path,
        root,
        create=secrets_overlay_forced(),
    )
    if out_dir is None:
        return {"skipped": True, "reason": "no_secretzero_sidecar"}
    overlay = build_secrets_overlay(
        secretfile,
        secretfile_path=secretfile_path,
        repo_root=out_dir.parent,
    )
    overlay_path = write_secrets_overlay(secretfile_path, overlay, out_dir=out_dir)
    out: dict[str, Any] = {
        "secrets_overlay": str(overlay_path),
        "skipped": False,
    }
    mg = merge_metagit_registry(secretfile_path, secretfile)
    if mg is not None:
        out["metagit_registry"] = str(mg)
    return out


def _run_cbm(
    args: list[str],
    *,
    cwd: Path,
    timeout: int,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [CBM_BIN, *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            args=[CBM_BIN, *args],
            returncode=127,
            stdout="",
            stderr=f"{CBM_BIN} executable not found on PATH",
        )
    except OSError as exc:
        return subprocess.CompletedProcess(
            args=[CBM_BIN, *args],
            returncode=1,
            stdout="",
            stderr=str(exc),
        )


def resolve_cbm_project_name(cwd: Path) -> str:
    """Return the indexed CBM project name for ``cwd``, else the directory name."""
    listed = _run_cbm(["cli", "list_projects", "--format", "json"], cwd=cwd, timeout=30)
    if listed.returncode == 0 and listed.stdout.strip():
        try:
            payload = json.loads(listed.stdout)
        except json.JSONDecodeError:
            payload = None
        projects = []
        if isinstance(payload, dict):
            raw = payload.get("projects")
            if isinstance(raw, list):
                projects = raw
        elif isinstance(payload, list):
            projects = payload
        resolved = str(cwd.resolve())
        for item in projects:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            root = item.get("root") or item.get("repo_path") or item.get("path")
            if isinstance(name, str) and name and isinstance(root, str):
                try:
                    if Path(root).resolve() == cwd.resolve():
                        return name
                except OSError:
                    if root == resolved:
                        return name
        for item in projects:
            if isinstance(item, dict) and item.get("name") == cwd.name:
                return str(item["name"])
    return cwd.name or "repo"


def run_cbm_index(cwd: Path) -> subprocess.CompletedProcess[str]:
    """Index ``cwd`` with codebase-memory-mcp."""
    return _run_cbm(
        ["cli", "index_repository", "--repo-path", str(cwd.resolve())],
        cwd=cwd,
        timeout=600,
    )


def run_cbm_blast_radius(
    symbol_fqn: str,
    cwd: Path | None = None,
    *,
    extra_args: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Trace inbound callers for a symbol via codebase-memory-mcp."""
    cwd = cwd or Path.cwd()
    project = resolve_cbm_project_name(cwd)
    args = [
        "cli",
        "trace_path",
        "--project",
        project,
        "--function-name",
        symbol_fqn,
        "--direction",
        "inbound",
        "--format",
        "json",
    ]
    if extra_args:
        args.extend(extra_args)
    return _run_cbm(args, cwd=cwd, timeout=300)


def format_blast_radius_cli(symbol_fqn: str, cwd: Path | None = None) -> str:
    """Shell one-liner hint for agents."""
    cwd = cwd or Path.cwd()
    safe = re.sub(r"['\"\\]", "", symbol_fqn)
    project = cwd.name or "repo"
    return (
        f"cd {sh_quote(str(cwd.resolve()))} && "
        f"{CBM_BIN} cli trace_path --project {sh_quote(project)} "
        f"--function-name {sh_quote(safe)} --direction inbound --format json"
    )


def sh_quote(s: str) -> str:
    """POSIX-ish single-quote wrapping."""
    return "'" + s.replace("'", "'\"'\"'") + "'"


def print_impact_suggestion(symbol_fqn: str, *, stream: Any = None) -> None:
    stream = stream or sys.stderr
    stream.write(
        "codebase-memory-mcp CLI not found. Install it from "
        "https://github.com/DeusData/codebase-memory-mcp or run:\n  "
        + format_blast_radius_cli(symbol_fqn)
        + "\n"
    )
