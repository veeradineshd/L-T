"""Policy integrity hashes and verification.

Policy configuration checksum
    SHA-256 of canonical JSON (sorted keys, no insignificant whitespace, UTF-8, null kept as null). The input is the
    effective configuration only. It contains no timestamps or runtime values.

Rego bundle checksum (local)
    1. Take every *.rego file under the regional and organisation policy directories, in the order of REGO_REGIONS,
       then by file name.
    2. For each file, record its path relative to the policy directory (forward slashes) and the SHA-256 of its bytes.
    3. The bundle checksum is the SHA-256 of the canonical JSON of that list.

CLI mode verification
    The bytes of every file are read once into a private snapshot directory. The checksum is computed from those
    bytes, and OPA is run on the snapshot only. After evaluation the snapshot is hashed again. The bundle is marked
    verified only when the snapshot is unchanged, so the checksum describes the rules that OPA was given.

Server mode
    OPA loaded from files exposes no policy revision or bundle revision in GET /v1/policies, which returns source text.
    The server's loaded sources can therefore be compared with the local files, and they can be compared before and
    after an evaluation, but nothing binds a particular evaluation to a particular policy state. Server-mode bundles
    are reported as NOT verified. A matching source list is recorded as evidence only. A successful evaluation request
    is never treated as verification.
"""
import shutil
import tempfile
from pathlib import Path

import httpx

from app.utils.hashing import sha256_bytes, sha256_json

REGO_REGIONS = ("india", "eu", "us", "organisation")


def policy_config_checksum(config: dict) -> str:
    return sha256_json(config)


def rego_files(policy_dir: str | Path) -> list[tuple[str, Path]]:
    root = Path(policy_dir)
    files = []
    for region in REGO_REGIONS:
        for path in sorted((root / region).glob("*.rego")):
            files.append((f"{region}/{path.name}", path))
    return files


def rego_bundle_checksum(policy_dir: str | Path) -> tuple[str | None, dict]:
    """Return (checksum, details). checksum is None when it cannot be computed; details says why."""
    try:
        files = rego_files(policy_dir)
    except OSError as exc:
        return None, {"error": f"policy files could not be read: {type(exc).__name__}"}
    if not files:
        return None, {"error": "no Rego files were found"}
    entries = []
    for rel, path in files:
        try:
            entries.append({"path": rel, "sha256": sha256_bytes(path.read_bytes())})
        except OSError as exc:
            return None, {"error": f"{rel} could not be read: {type(exc).__name__}"}
    return sha256_json(entries), {"files": len(entries), "regions": list(REGO_REGIONS)}


def snapshot_rego_bundle(policy_dir: str | Path, dest: str | Path) -> tuple[str | None, dict]:
    """Copy each Rego file's bytes once into dest, keeping the region layout, and checksum those same bytes.

    OPA is then run on dest, so the checksum describes exactly the rules that OPA read.
    """
    try:
        files = rego_files(policy_dir)
    except OSError as exc:
        return None, {"error": f"policy files could not be read: {type(exc).__name__}"}
    if not files:
        return None, {"error": "no Rego files were found"}
    entries = []
    for rel, path in files:
        try:
            data = path.read_bytes()
        except OSError as exc:
            return None, {"error": f"{rel} could not be read: {type(exc).__name__}"}
        target = Path(dest) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        entries.append({"path": rel, "sha256": sha256_bytes(data)})
    return sha256_json(entries), {"files": len(entries), "regions": list(REGO_REGIONS)}


def verify_snapshot_unchanged(dest: str | Path, expected: str | None) -> bool:
    """True only when the snapshot still hashes to the checksum computed from the bytes given to OPA."""
    if expected is None:
        return False
    checksum, _ = rego_bundle_checksum(dest)
    return checksum == expected


def local_source_hashes(policy_dir: str | Path) -> list[str] | None:
    """Sorted SHA-256 of each local Rego source (names are not compared; only the sources themselves)."""
    try:
        files = rego_files(policy_dir)
        return sorted(sha256_bytes(path.read_bytes()) for _rel, path in files)
    except OSError:
        return None


def inspect_remote_sources(opa_url: str, policy_dir: str | Path, timeout: float = 10) -> dict:
    """Fetch the policy sources an OPA server has loaded and compare them with the local files. Never raises.

    Returns {"available": bool, "sources_match": bool, "remote_checksum": str | None, "reason": str}.
    remote_checksum is a content identity of the loaded sources (sorted SHA-256 list). It identifies the content the
    server reports; it is not a revision the server issued.
    """
    local = local_source_hashes(policy_dir)
    if not local:
        return {"available": False, "sources_match": False, "remote_checksum": None,
                "reason": "local Rego sources are unavailable"}
    try:
        res = httpx.get(f"{opa_url.rstrip('/')}/v1/policies", timeout=timeout)
        res.raise_for_status()
        body = res.json()
        sources = body["result"]
        if not isinstance(sources, list):
            raise ValueError("unexpected policy list")
        remote = sorted(sha256_bytes(str(entry["raw"]).encode("utf-8")) for entry in sources)
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return {"available": False, "sources_match": False, "remote_checksum": None,
                "reason": "OPA policy inspection endpoint unavailable or malformed"}
    remote_checksum = sha256_json(remote)
    if not remote:
        return {"available": True, "sources_match": False, "remote_checksum": remote_checksum,
                "reason": "OPA server reports no loaded policy sources"}
    if remote != local:
        return {"available": True, "sources_match": False, "remote_checksum": remote_checksum,
                "reason": "OPA server policy sources do not match the local Rego files"}
    return {"available": True, "sources_match": True, "remote_checksum": remote_checksum,
            "reason": "OPA server sources match local files"}


def make_snapshot_dir() -> str:
    return tempfile.mkdtemp(prefix="originx-rego-")


def remove_snapshot_dir(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)
