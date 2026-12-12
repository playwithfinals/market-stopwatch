"""Download official daily files and verify them against Binance's own CHECKSUM files.

Behaviour mirrors the official scripts (skip files that already exist) and adds:
sha256 verification, a manifest of what we downloaded and when, and a polite pause.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import requests

from .config import BASE_URL


class ChecksumError(RuntimeError):
    """A downloaded file does not match its official CHECKSUM."""


@dataclass(frozen=True)
class FetchResult:
    rel_path: str
    status: str  # "downloaded" | "cached" | "missing"
    sha256: str | None = None


def sha256_file(path: Path, block: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(block):
            h.update(chunk)
    return h.hexdigest()


def parse_checksum(text: str) -> tuple[str, str | None]:
    """Parse `sha256sum` output: '<64 hex>  <file name>' (README verifies with `sha256sum -c`)."""
    parts = text.strip().split()
    if not parts:
        raise ChecksumError("empty CHECKSUM file")
    digest = parts[0].lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ChecksumError(f"not a sha256 digest: {parts[0]!r}")
    name = parts[1].lstrip("*") if len(parts) > 1 else None
    return digest, name


def _get(session: requests.Session, url: str, *, timeout: float, stream: bool = False):
    """GET with 3 tries on network errors / 5xx. 404 is returned to the caller; other 4xx raise."""
    last: Exception | None = None
    for attempt in range(3):
        try:
            r = session.get(url, timeout=timeout, stream=stream)
        except requests.RequestException as exc:
            last = exc
        else:
            if r.status_code == 404 or r.ok:
                return r
            if 400 <= r.status_code < 500:
                raise requests.HTTPError(f"HTTP {r.status_code} for {url}", response=r)
            last = requests.HTTPError(f"HTTP {r.status_code} for {url}", response=r)
        if attempt < 2:
            time.sleep(2**attempt)
    raise RuntimeError(f"giving up on {url}: {last}")


def _log_manifest(manifest: Path, row: dict) -> None:
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")


def fetch_one(
    rel_path: str,
    out_dir: Path,
    *,
    base_url: str = BASE_URL,
    session: requests.Session | None = None,
    timeout: float = 60.0,
) -> FetchResult:
    """Fetch `rel_path` (+ its .CHECKSUM), verify, and keep both next to each other."""
    session = session or requests.Session()
    dest = out_dir / rel_path
    chk_dest = dest.with_name(dest.name + ".CHECKSUM")
    manifest = out_dir / "manifest.jsonl"
    now = datetime.now(UTC).isoformat()

    # Already have it? Re-verify instead of trusting the file system.
    if dest.exists() and chk_dest.exists():
        want, _ = parse_checksum(chk_dest.read_text())
        if sha256_file(dest) == want:
            return FetchResult(rel_path, "cached", want)
        dest.unlink()  # corrupted: fetch again

    r = _get(session, base_url + rel_path + ".CHECKSUM", timeout=timeout)
    if r.status_code == 404:
        _log_manifest(manifest, {"rel_path": rel_path, "status": "missing", "at_utc": now})
        return FetchResult(rel_path, "missing")
    want, _ = parse_checksum(r.text)

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    r = _get(session, base_url + rel_path, timeout=timeout, stream=True)
    if r.status_code == 404:
        _log_manifest(manifest, {"rel_path": rel_path, "status": "missing", "at_utc": now})
        return FetchResult(rel_path, "missing")
    h = hashlib.sha256()
    size = 0
    with open(part, "wb") as f:
        for chunk in r.iter_content(chunk_size=1 << 20):
            f.write(chunk)
            h.update(chunk)
            size += len(chunk)
    if h.hexdigest() != want:
        part.unlink()
        raise ChecksumError(f"sha256 mismatch for {rel_path}: got {h.hexdigest()}, want {want}")
    part.replace(dest)
    chk_dest.write_text(f"{want}  {dest.name}\n")
    _log_manifest(
        manifest,
        {
            "rel_path": rel_path,
            "status": "downloaded",
            "sha256": want,
            "bytes": size,
            "at_utc": now,
        },
    )
    return FetchResult(rel_path, "downloaded", want)


def head_size(
    rel_path: str,
    *,
    base_url: str = BASE_URL,
    session: requests.Session | None = None,
    timeout: float = 30.0,
) -> int | None:
    """Size in bytes from the server's Content-Length header, or None if the file is missing."""
    session = session or requests.Session()
    try:
        r = session.head(base_url + rel_path, timeout=timeout, allow_redirects=True)
    except requests.RequestException:
        return None
    if r.status_code == 404:
        return None
    if not r.ok:
        raise requests.HTTPError(f"HTTP {r.status_code} for {rel_path}", response=r)
    n = r.headers.get("Content-Length")
    return int(n) if n is not None else None
