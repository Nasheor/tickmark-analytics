"""Download the two Upworthy Research Archive package files from OSF into ``data/`` (gitignored).

The archive is published under CC BY 4.0 (see LICENCE_CHECK.md). Each file is checked against the
sha256 recorded below, and a mismatch stops the run.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "upworthy"

FILES = {
    "exploratory": {
        "name": "upworthy-archive-exploratory-packages-03.12.2020.csv",
        "url": "https://osf.io/download/3vqmp/",
        "sha256": "8368313b060f4015a0c6fb34e6d788163cee29554144aba9390b14922eb9d8ce",
    },
    "confirmatory": {
        "name": "upworthy-archive-confirmatory-packages-03.12.2020.csv",
        "url": "https://osf.io/download/vy8mj/",
        "sha256": "b2a88288c88f2b67d40413c9bdbebe79a1c0b5d9a9354180549f59f3bfff685f",
    },
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def path_for(split: str) -> Path:
    return DATA / FILES[split]["name"]


def ensure(split: str) -> Path:
    """Return the local path of one split, downloading and checking it first if it is missing."""
    spec = FILES[split]
    target = path_for(split)
    if target.exists() and sha256(target) == spec["sha256"]:
        return target
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    with httpx.stream("GET", spec["url"], follow_redirects=True, timeout=300,
                      headers={"User-Agent": "research-download-client"}) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
    got = sha256(tmp)
    if got != spec["sha256"]:
        tmp.unlink()
        raise RuntimeError(f"sha256 mismatch for {spec['name']}: {got}")
    tmp.replace(target)
    return target


def ensure_all() -> dict[str, Path]:
    return {s: ensure(s) for s in FILES}
