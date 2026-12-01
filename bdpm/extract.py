"""Get a version of the BDPM files: the reference snapshot kept in the repository, or the live files."""

from __future__ import annotations

import hashlib
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from bdpm.sources import DATA_DIR, FILES, REFERENCE_SHA256, REFERENCE_SNAPSHOT, SNAPSHOTS_DIR

USER_AGENT = "Mozilla/5.0 (data quality monitoring; portfolio project)"


class SnapshotIntegrityError(Exception):
    """A reference file does not have the expected SHA-256: the reference has been altered."""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def reference_snapshot() -> Path:
    """Unzip the reference snapshot (once) and verify every file against its checksum."""
    target = DATA_DIR / REFERENCE_SNAPSHOT
    if not all((target / f.file).exists() for f in FILES):
        target.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(SNAPSHOTS_DIR / f"bdpm_{REFERENCE_SNAPSHOT}.zip") as archive:
            archive.extractall(target)
    for name, expected in REFERENCE_SHA256.items():
        actual = sha256_of(target / name)
        if actual != expected:
            raise SnapshotIntegrityError(f"{name}: expected {expected}, got {actual}")
    return target


def live_snapshot(day: date | None = None) -> tuple[str, Path]:
    """Download today's official files. Returns the snapshot name and its folder."""
    name = f"live-{(day or date.today()).isoformat()}"
    target = DATA_DIR / name
    target.mkdir(parents=True, exist_ok=True)
    for source in FILES:
        request = urllib.request.Request(source.url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=120) as response:
            (target / source.file).write_bytes(response.read())
    return name, target


def get_snapshot(source: str) -> tuple[str, Path]:
    """source = "reference" (repository) or "live" (official website)."""
    if source == "reference":
        return REFERENCE_SNAPSHOT, reference_snapshot()
    if source == "live":
        return live_snapshot()
    raise ValueError(f"Unknown source '{source}': use 'reference' or 'live'")
