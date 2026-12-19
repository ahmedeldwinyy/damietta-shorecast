"""Raw-response cache.

Every network call goes through `fetch`. The raw body is written verbatim to
data/raw/<group>/<name>, and a manifest entry records the URL, HTTP status, fetch
time, byte count and SHA-256 of the body. `offline=True` replays the cache and
verifies the hash, so a rebuild can be audited and reproduced without a network.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_RAW

MANIFEST = DATA_RAW / "manifest.json"
USER_AGENT = "shorecast/1.0 (personal fishing-conditions research; contact: owner of the repo)"


class CacheMiss(RuntimeError):
    pass


class FetchError(RuntimeError):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {"entries": {}}


def save_manifest(m: dict) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(m, indent=1, sort_keys=True), encoding="utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch(url: str, group: str, name: str, *, offline: bool = False,
          retries: int = 3, timeout: int = 90, refresh: bool = False) -> bytes:
    """Return the body for `url`, from cache when offline, else download and cache it."""
    path = DATA_RAW / group / name
    manifest = load_manifest()
    key = f"{group}/{name}"

    if offline:
        if not path.exists():
            raise CacheMiss(f"offline mode but no cached body for {key} ({url})")
        body = path.read_bytes()
        entry = manifest["entries"].get(key)
        if entry is None:
            raise CacheMiss(f"offline mode but no manifest entry for {key}")
        if entry["sha256"] != sha256_bytes(body):
            raise FetchError(f"cache integrity failure for {key}: manifest hash does not match the file")
        return body

    entry = manifest["entries"].get(key)
    if path.exists() and entry and not refresh:
        body = path.read_bytes()
        if entry["sha256"] == sha256_bytes(body):
            return body

    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = resp.status
                body = resp.read()
            if status != 200:
                raise FetchError(f"HTTP {status} for {url}")
            if not body:
                raise FetchError(f"empty body for {url}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            manifest["entries"][key] = {
                "url": url,
                "status": status,
                "fetched_at": _now(),
                "bytes": len(body),
                "sha256": sha256_bytes(body),
                "path": str(path.relative_to(DATA_RAW.parent.parent)),
            }
            save_manifest(manifest)
            return body
        except (urllib.error.URLError, urllib.error.HTTPError, FetchError, TimeoutError) as exc:
            last_err = exc
            time.sleep(2 * (attempt + 1))
    raise FetchError(f"failed to fetch {url}: {last_err}")


def fetch_json(url: str, group: str, name: str, *, offline: bool = False) -> dict:
    body = fetch(url, group, name, offline=offline)
    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise FetchError(f"response for {url} is not JSON: {exc}") from exc
    if isinstance(data, dict) and data.get("error"):
        raise FetchError(f"API error for {url}: {data.get('reason')}")
    return data


def fetch_text(url: str, group: str, name: str, *, offline: bool = False) -> str:
    return fetch(url, group, name, offline=offline).decode("utf-8", errors="replace")
