from __future__ import annotations

import hashlib
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def identity(path: Path) -> dict[str, int]:
    info = path.lstat()
    return {"device": int(info.st_dev), "inode": int(info.st_ino), "mode": int(info.st_mode), "size": int(info.st_size)}


def windows_component_is_unsafe(part: str) -> bool:
    """Reject ambiguous Win32 names that can alias or address device streams."""
    if part.endswith((" ", ".")) or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in part):
        return True
    stem = part.split(".", 1)[0].upper()
    reserved = {"CON", "PRN", "AUX", "NUL"}
    reserved.update(f"COM{index}" for index in range(1, 10))
    reserved.update(f"LPT{index}" for index in range(1, 10))
    reserved.update({"COM¹", "COM²", "COM³", "LPT¹", "LPT²", "LPT³"})
    return stem in reserved


def is_reparse_point(info: os.stat_result) -> bool:
    attrs = getattr(info, "st_file_attributes", 0)
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attrs & reparse)


def is_regular_nofollow(path: Path) -> bool:
    """Return true only for a regular, non-link/non-reparse directory entry."""
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and not is_reparse_point(info)


def is_directory_nofollow(path: Path) -> bool:
    """Return true only for a real directory entry, never a link or reparse point."""
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode) and not is_reparse_point(info)


def tree_observation(path: Path, *, progress: Callable[[str], None] | None = None) -> tuple[str, int]:
    """Return a content fingerprint and logical bytes from one no-follow walk."""
    from .paths import open_observed, same_open_file

    rows: list[tuple] = []
    total = 0
    stack = [path]
    visited = 0
    while stack:
        current = stack.pop()
        visited += 1
        if progress and visited % 5000 == 0:
            progress(f"Fingerprinting candidate contents: inspected {visited:,} entries so far.")
        info = current.lstat()
        if current == path and stat.S_ISREG(info.st_mode):
            total += info.st_size
            hasher = hashlib.sha256()
            with open_observed(current, info) as handle:
                before = os.fstat(handle.fileno())
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    hasher.update(chunk)
                after = os.fstat(handle.fileno())
            if not same_open_file(before, after):
                raise OSError(f"File changed while fingerprinting: {current}")
            rows.append(("", int(info.st_mode), int(info.st_dev), int(info.st_ino), int(info.st_size),
                         int(info.st_mtime_ns), hasher.hexdigest()))
        if current != path:
            rel = current.relative_to(path).as_posix()
            rows.append((rel, int(info.st_mode), int(info.st_dev), int(info.st_ino), int(info.st_size), int(info.st_mtime_ns)))
        if stat.S_ISDIR(info.st_mode) and not is_reparse_point(info):
            with os.scandir(current) as entries:
                for entry in entries:
                    child = Path(entry.path)
                    visited += 1
                    if progress and visited % 5000 == 0:
                        progress(f"Fingerprinting candidate contents: inspected {visited:,} entries so far.")
                    child_info = child.lstat()
                    if stat.S_ISLNK(child_info.st_mode) or is_reparse_point(child_info):
                        rows.append((child.relative_to(path).as_posix(), int(child_info.st_mode), int(child_info.st_dev), int(child_info.st_ino), int(child_info.st_size), int(child_info.st_mtime_ns)))
                    elif stat.S_ISDIR(child_info.st_mode):
                        stack.append(child)
                    else:
                        file_hash = None
                        if stat.S_ISREG(child_info.st_mode):
                            total += child_info.st_size
                            hasher = hashlib.sha256()
                            with open_observed(child, child_info) as handle:
                                before = os.fstat(handle.fileno())
                                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                                    hasher.update(chunk)
                                after = os.fstat(handle.fileno())
                            if not same_open_file(before, after):
                                raise OSError(f"File changed while fingerprinting: {child}")
                            file_hash = hasher.hexdigest()
                        rows.append((child.relative_to(path).as_posix(), int(child_info.st_mode), int(child_info.st_dev), int(child_info.st_ino), int(child_info.st_size), int(child_info.st_mtime_ns), file_hash))
    rows.sort()
    return hashlib.sha256(canonical_json(rows)).hexdigest(), total


def tree_fingerprint(path: Path, *, progress: Callable[[str], None] | None = None) -> str:
    """Hash names, types, identities, sizes, and contents without following links."""
    return tree_observation(path, progress=progress)[0]


def logical_size(
    path: Path,
    *,
    boundary_device: int | None = None,
    exclude_top_level: set[str] | None = None,
    progress: Callable[[str], None] | None = None,
) -> int:
    total = 0
    excluded = {name.casefold() for name in (exclude_top_level or set())}
    if boundary_device is None:
        boundary_device = int(path.lstat().st_dev)
    stack = [path]
    visited = 0
    while stack:
        current = stack.pop()
        visited += 1
        if progress and visited % 2000 == 0:
            progress(f"Measuring project contents: visited {visited:,} directories so far.")
        info = current.lstat()
        if int(info.st_dev) != boundary_device:
            continue
        if stat.S_ISLNK(info.st_mode) or is_reparse_point(info):
            continue
        if stat.S_ISDIR(info.st_mode):
            with os.scandir(current) as entries:
                for entry in entries:
                    child = Path(entry.path)
                    if current == path and child.name.casefold() in excluded:
                        continue
                    child_info = child.lstat()
                    if int(child_info.st_dev) != boundary_device:
                        continue
                    if stat.S_ISDIR(child_info.st_mode) and not stat.S_ISLNK(child_info.st_mode) and not is_reparse_point(child_info):
                        stack.append(child)
                    elif stat.S_ISREG(child_info.st_mode):
                        total += child_info.st_size
        elif stat.S_ISREG(info.st_mode):
            total += info.st_size
    return total
