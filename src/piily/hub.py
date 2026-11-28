"""Download public files at a pinned revision into .cache/hub (no credentials, standard library only)."""

from __future__ import annotations

import hashlib
import re
import shutil
import urllib.request
from pathlib import Path

CACHE = Path(__file__).resolve().parents[2] / ".cache" / "hub"
_SHA = re.compile(r"[0-9a-f]{40}")
_USER_AGENT = "piily-eval"


def _download(url: str, target: Path) -> Path:
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as out:
        shutil.copyfileobj(response, out, length=1 << 20)
    partial.rename(target)
    return target


def hf_file(repo: str, revision: str, filename: str, repo_type: str = "model") -> Path:
    """Fetch one file of a Hugging Face repo. `revision` must be a full commit hash."""
    if not _SHA.fullmatch(revision):
        raise ValueError(f"revision must be a 40-character commit hash, got {revision!r}")
    if repo_type not in ("model", "dataset"):
        raise ValueError(f"unknown repo_type {repo_type!r}")
    prefix = "datasets/" if repo_type == "dataset" else ""
    url = f"https://huggingface.co/{prefix}{repo}/resolve/{revision}/{filename}"
    return _download(url, CACHE / repo_type / repo.replace("/", "__") / revision / filename)


def url_file(url: str, sha256: str) -> Path:
    """Fetch a file from any URL and check its SHA-256."""
    target = _download(url, CACHE / "url" / sha256 / url.rsplit("/", 1)[-1])
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != sha256:
        raise ValueError(f"{url}: SHA-256 is {digest}, expected {sha256}")
    return target
