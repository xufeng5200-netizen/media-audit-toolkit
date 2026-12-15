"""Directory scanning and duplicate detection."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable, Iterable

from .models import VideoInfo
from .probe import probe_file

VIDEO_EXTENSIONS = {
    ".mp4", ".m4v", ".mov", ".mkv", ".avi", ".wmv", ".flv", ".webm",
    ".mpg", ".mpeg", ".ts", ".m2ts", ".mts", ".3gp", ".ogv", ".vob",
    ".rmvb", ".asf", ".f4v", ".mxf",
}

PARTIAL_CHUNK = 1024 * 1024  # 1 MiB from head and tail


def find_video_files(root: str | Path, recursive: bool = True) -> list[Path]:
    """List video files under root (or root itself if it is a file), sorted."""
    root = Path(root)
    if root.is_file():
        return [root] if root.suffix.lower() in VIDEO_EXTENSIONS else []
    if not root.is_dir():
        raise FileNotFoundError(f"path does not exist or is not a directory: {root}")
    pattern = "**/*" if recursive else "*"
    return sorted(
        (p for p in root.glob(pattern)
         if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS),
        key=lambda p: str(p).lower(),
    )


def scan_directory(
    root: str | Path,
    recursive: bool = True,
    ffprobe: str = "ffprobe",
    probe_func: Callable[[Path], VideoInfo] | None = None,
) -> list[VideoInfo]:
    """Probe every video file under root. probe_func is injectable for tests."""
    if probe_func is None:
        probe_func = lambda p: probe_file(p, ffprobe=ffprobe)  # noqa: E731
    return [probe_func(p) for p in find_video_files(root, recursive=recursive)]


def _hash_full(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _hash_partial(path: Path, size: int) -> str:
    """Hash size + first and last 1 MiB. Fast, but two different files that
    share head/tail/size collide, so treat partial matches as *candidates*."""
    digest = hashlib.sha256()
    digest.update(str(size).encode())
    with path.open("rb") as fh:
        digest.update(fh.read(PARTIAL_CHUNK))
        if size > PARTIAL_CHUNK:
            fh.seek(max(0, size - PARTIAL_CHUNK))
            digest.update(fh.read(PARTIAL_CHUNK))
    return digest.hexdigest()


def find_duplicates(
    files: Iterable[str | Path], hash_mode: str = "full"
) -> list[list[str]]:
    """Group duplicate files.

    Strategy: group by exact size first (cheap), then hash only same-size
    files. ``hash_mode="full"`` hashes whole files (authoritative).
    ``hash_mode="partial"`` hashes size + head/tail 1 MiB (fast on huge
    files; possible false positives, confirm before deleting anything).
    Returns groups of >=2 paths, sorted.
    """
    if hash_mode not in ("full", "partial"):
        raise ValueError(f"hash_mode must be 'full' or 'partial', got {hash_mode!r}")
    by_size: dict[int, list[Path]] = {}
    for item in files:
        p = Path(item)
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size == 0:
            continue  # empty files are "unreadable", not meaningful duplicates
        by_size.setdefault(size, []).append(p)

    groups: list[list[str]] = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[str]] = {}
        for p in paths:
            try:
                key = _hash_full(p) if hash_mode == "full" else _hash_partial(p, size)
            except OSError:
                continue
            by_hash.setdefault(key, []).append(str(p))
        for group in by_hash.values():
            if len(group) >= 2:
                groups.append(sorted(group))
    return sorted(groups)
