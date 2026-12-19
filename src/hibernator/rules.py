"""Conservative, versioned positive-evidence artifact rules."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Callable

from . import RULE_PACK_VERSION
from .paths import open_observed
from .util import is_regular_nofollow, is_reparse_point


RULES = [
    {"id": "python-venv-v1", "paths": [".venv", "venv"], "kind": "dependency", "context": ["pyproject.toml", "requirements.txt", "Pipfile", "setup.py"], "restore": "Create a virtual environment, then install from the preserved project manifest."},
    {"id": "python-bytecode-file-v1", "paths": ["__pycache__/*.pyc"], "kind": "cache-file", "context": ["matching adjacent source .py"], "restore": "Python recreates this individual bytecode file from its matching source file when the project runs."},
    {"id": "node-dependencies-v1", "paths": ["node_modules"], "kind": "dependency", "requires": ["package.json"], "context": ["package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml"], "restore": "Use the preserved package manager lockfile (for example npm ci, yarn install --immutable, or pnpm install --frozen-lockfile)."},
    {"id": "next-cache-v1", "paths": [".next/cache"], "kind": "cache", "context": ["next.config.js", "next.config.mjs", "next.config.ts", "package.json:next"], "restore": "Next.js recreates this build cache."},
    {"id": "vite-cache-v1", "paths": ["node_modules/.vite"], "kind": "cache", "context": ["vite.config.js", "vite.config.ts", "package.json:vite"], "restore": "Vite recreates its dependency optimization cache."},
    {"id": "pytest-cache-v1", "paths": [".pytest_cache"], "kind": "cache", "context": ["pytest.ini", "pyproject.toml", "setup.cfg"], "restore": "Pytest recreates its cache on the next run."},
]


def _package_json(path: Path) -> dict:
    try:
        info = path.lstat()
        if is_reparse_point(info) or info.st_size > 4 * 1024 * 1024:
            return {}
        with open_observed(path, info) as stream:
            value = json.loads(stream.read((4 * 1024 * 1024) + 1))
        return value if isinstance(value, dict) else {}
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        return {}


def _marker_exists(marker: str, start: Path, project_root: Path) -> bool:
    current = start
    while True:
        if marker.startswith("package.json:"):
            package = current / "package.json"
            if is_regular_nofollow(package):
                data = _package_json(package)
                dependency = marker.split(":", 1)[1]
                groups = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
                if any(dependency in data.get(group, {}) for group in groups if isinstance(data.get(group, {}), dict)):
                    return True
        elif "*" in marker:
            if any(is_regular_nofollow(candidate) for candidate in current.glob(marker)):
                return True
        elif is_regular_nofollow(current / marker):
            return True
        if current == project_root or current.parent == current:
            return False
        try:
            current.relative_to(project_root)
        except ValueError:
            return False
        current = current.parent


def rule_for(path: Path, project_root: Path) -> tuple[dict | None, str | None]:
    try:
        relative_parts = path.relative_to(project_root).parts
    except ValueError:
        return None, None
    for rule in RULES:
        if not any(
            len(relative_parts) >= len(rule_parts := tuple(pattern.split("/")))
            and relative_parts[-len(rule_parts) :] == rule_parts
            for pattern in rule["paths"]
        ):
            continue
        required = rule.get("requires", [])
        if not all(_marker_exists(marker, path.parent, project_root) for marker in required):
            return None, "A required project manifest is missing; the directory name alone is insufficient evidence."
        context = rule["context"]
        if any(_marker_exists(marker, path.parent, project_root) for marker in context):
            return rule, None
        return None, "A regeneration marker or lockfile is missing; the directory name alone is insufficient evidence."
    return None, None


def technology_for_directory(base: Path, files: list[str] | tuple[str, ...]) -> set[str]:
    """Classify technology from already enumerated, regular project markers."""
    names = {name for name in files if is_regular_nofollow(base / name)}
    found: set[str] = set()
    if names & {"pyproject.toml", "requirements.txt", "Pipfile", "setup.py"}:
        found.add("Python")
    if "package.json" in names:
        found.add("Node.js")
        package = base / "package.json"
        value = _package_json(package)
        groups = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
        dependencies = {
            name
            for group in groups
            for name in (value.get(group, {}) if isinstance(value, dict) else {})
        }
        if dependencies & {"react", "react-dom"}:
            found.add("React")
        if "next" in dependencies or any(is_regular_nofollow(base / marker) for marker in ("next.config.js", "next.config.mjs", "next.config.ts")):
            found.add("Next.js")
        if "vite" in dependencies or any(is_regular_nofollow(base / marker) for marker in ("vite.config.js", "vite.config.ts")):
            found.add("Vite")
    return found


def technology_markers(
    root: Path,
    progress: Callable[[str], None] | None = None,
    *,
    observed: dict[Path, set[str]] | None = None,
) -> list[str]:
    found: set[str] = set()
    if observed is not None:
        skip = {".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__", "hibernator_review"}
        for base, names in observed.items():
            if any(part.casefold() in skip for part in base.relative_to(root).parts):
                continue
            found.update(technology_for_directory(base, names))
        return sorted(found)
    skip = {".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__", "hibernator_review"}
    root_device = int(root.lstat().st_dev)

    def fail_on_walk_error(error: OSError) -> None:
        raise error

    visited = 0
    for current, dirs, files in os.walk(root, topdown=True, onerror=fail_on_walk_error, followlinks=False):
        visited += 1
        if progress and visited % 2000 == 0:
            progress(f"Checking project technology markers: visited {visited:,} directories so far.")
        base = Path(current)
        if base != root and (base / ".git").exists():
            dirs[:] = []
            continue
        relative = base.relative_to(root).parts
        if any(part.casefold() in skip for part in relative):
            dirs[:] = []
            continue
        found.update(technology_for_directory(base, files))
        safe_dirs = []
        for name in dirs:
            child = base / name
            try:
                info = child.lstat()
            except OSError:
                continue
            if name.casefold() not in skip and stat.S_ISDIR(info.st_mode) and not is_reparse_point(info) and int(info.st_dev) == root_device:
                safe_dirs.append(name)
        dirs[:] = safe_dirs
    return sorted(found)


def protected_secret(name: str) -> bool:
    """Shared secret-name guard used by both scan and retirement inventories."""
    name = name.casefold()
    return (name == ".env" or name.startswith(".env.") or name in {
        "id_rsa", "id_ed25519", "credentials.json", ".netrc", ".npmrc", ".pypirc",
        "pip.conf", "pip.ini", "secrets.json", ".yarnrc", ".yarnrc.yml",
    } or Path(name).suffix in {".pem", ".key", ".pfx", ".p12", ".kdbx"})
