from __future__ import annotations

import os
import re
import stat
import json
import base64
import csv
import hashlib
import importlib.util
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse
from urllib.request import url2pathname

from .errors import ScanFailure, UnsupportedRoot
from .git_state import GitState, read_git_state
from .models import Item, ScanReport
from .rules import rule_for, technology_for_directory
from .util import identity, is_directory_nofollow, is_reparse_point, is_regular_nofollow, logical_size, tree_fingerprint, tree_observation, utc_now


SECRET_NAMES = {".env", ".env.local", ".env.development", ".env.production", "id_rsa", "id_ed25519", "credentials.json"}
DATA_SUFFIXES = {".sqlite", ".sqlite3", ".db", ".dump", ".bak", ".onnx", ".pt", ".pth", ".safetensors", ".bin", ".parquet", ".csv", ".zip", ".tar", ".gz"}
USER_DIR_NAMES = {"uploads", "datasets", "dataset", "models", "model", "data", "checkpoints", "weights"}
SOURCE_DIRS = {"src", "source", "app", "tests", "test", "docs", "scripts"}
SKIP_SCAN = {".git", ".hg", ".svn"}
REVIEW_DIRECTORY = "hibernator_review"
MAX_CACHE_ENTRIES = 100_000


def canonical_root(value: str | os.PathLike[str]) -> Path:
    supplied = Path(value).expanduser()
    try:
        supplied_info = supplied.lstat()
        if stat.S_ISLNK(supplied_info.st_mode) or is_reparse_point(supplied_info):
            raise UnsupportedRoot("Project root cannot be a symlink or reparse point.")
        root = supplied.resolve(strict=True)
    except OSError as exc:
        raise UnsupportedRoot("Project root does not exist or cannot be resolved.") from exc
    if not root.is_dir() or root.is_symlink():
        raise UnsupportedRoot("Project root must be an existing real directory, not a link.")
    if root.parent == root:
        raise UnsupportedRoot("Filesystem root cannot be used as a project.")
    try:
        if root == Path.home().resolve(strict=True):
            raise UnsupportedRoot("The user home directory cannot be used as a project root.")
    except OSError:
        pass
    return root


def _tracked_under(path: Path, root: Path, git: GitState) -> bool:
    rel = path.relative_to(root).as_posix().rstrip("/")
    prefix = rel + "/"
    return any(item == rel or item.startswith(prefix) for item in git.tracked)


def _same_device(path: Path, device: int) -> bool:
    try:
        return int(path.lstat().st_dev) == device
    except OSError:
        return False


def _npm_lock_context(candidate: Path, root: Path) -> tuple[Path | None, dict | None, str | None]:
    """Load bounded npm v2/v3 lock evidence, without executing project code."""
    current = candidate.parent
    while True:
        for name in ("npm-shrinkwrap.json", "package-lock.json"):
            lockfile = current / name
            try:
                info = lockfile.lstat()
            except FileNotFoundError:
                continue
            except OSError:
                return None, None, f"Unable to inspect npm lockfile evidence at {lockfile.relative_to(root).as_posix()}."
            if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or is_reparse_point(info):
                return None, None, f"npm lockfile evidence is linked or not a regular file ({lockfile.relative_to(root).as_posix()})."
            if info.st_size > 16 * 1024 * 1024:
                return None, None, f"npm lockfile is too large for bounded verification ({lockfile.relative_to(root).as_posix()})."
            try:
                value = json.loads(lockfile.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                return None, None, f"npm lockfile cannot be parsed safely ({lockfile.relative_to(root).as_posix()})."
            if isinstance(value, dict) and type(value.get("lockfileVersion")) is int and value["lockfileVersion"] >= 2 and isinstance(value.get("packages"), dict):
                return current, value["packages"], None
            # npm v1 has no path-indexed package metadata; recovery is still
            # supported, but installed package versions cannot be compared.
            return None, None, None
        if current == root or current.parent == current:
            return None, None, None
        try:
            current.relative_to(root)
        except ValueError:
            return None, None, None
        current = current.parent


def _check_npm_package(
    package_dir: Path,
    relative: str,
    candidate: Path,
    lock_root: Path,
    lock_packages: dict,
    hidden_packages: dict | None = None,
) -> str | None:
    metadata = package_dir / "package.json"
    if not is_regular_nofollow(metadata):
        return f"Installed npm package metadata is missing or unsafe ({relative}); preserving the dependency tree."
    try:
        info = metadata.lstat()
        if info.st_size > 1024 * 1024:
            return f"Installed npm package metadata exceeds the verification limit ({relative}); preserving the dependency tree."
        value = json.loads(metadata.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return f"Installed npm package metadata cannot be parsed safely ({relative}); preserving the dependency tree."
    if not isinstance(value, dict) or not isinstance(value.get("name"), str) or not isinstance(value.get("version"), str):
        return f"Installed npm package metadata lacks a name or version ({relative}); preserving the dependency tree."
    lock_base = candidate.relative_to(lock_root).as_posix()
    lock_key = f"{lock_base}/{relative}"
    expected = lock_packages.get(lock_key)
    if not isinstance(expected, dict):
        return f"Installed npm package has no corresponding entry in package-lock.json ({relative}); preserving the dependency tree."
    if expected.get("name") and expected["name"] != value["name"]:
        return f"Installed npm package name differs from package-lock.json ({relative}); preserving the dependency tree."
    if expected.get("version") and expected["version"] != value["version"]:
        return f"Installed npm package version differs from package-lock.json ({relative}); preserving the dependency tree."
    if hidden_packages is not None:
        installed = hidden_packages.get(f"node_modules/{relative}")
        if not isinstance(installed, dict):
            return f"npm hidden installed lock has no entry for the installed package ({relative}); preserving the dependency tree."
        for field in ("name", "version", "resolved", "integrity"):
            if expected.get(field) is not None and installed.get(field) != expected.get(field):
                return f"npm hidden installed lock disagrees with package-lock.json for {field} ({relative}); preserving the dependency tree."
    return None


def _npm_hidden_lock(candidate: Path, root: Path) -> tuple[dict | None, str | None]:
    """Read npm's hidden install lock when available and require valid structure."""
    lockfile = candidate / ".package-lock.json"
    try:
        info = lockfile.lstat()
    except FileNotFoundError:
        return None, None
    except OSError:
        return None, "Unable to inspect npm's hidden installed lockfile."
    if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or is_reparse_point(info):
        return None, "npm's hidden installed lockfile is linked or not a regular file."
    if info.st_size > 16 * 1024 * 1024:
        return None, "npm's hidden installed lockfile exceeds the verification limit."
    try:
        value = json.loads(lockfile.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None, "npm's hidden installed lockfile cannot be parsed safely."
    if not isinstance(value, dict) or type(value.get("lockfileVersion")) is not int or value["lockfileVersion"] < 2 or not isinstance(value.get("packages"), dict):
        return None, "npm's hidden installed lockfile has an unsupported structure."
    return value["packages"], None


def _verified_editable_pth(path: Path, candidate: Path, root: Path) -> bool:
    """Recognize only pip's generated editable-install .pth backed by local metadata."""
    if path.suffix.lower() != ".pth" or not is_regular_nofollow(path):
        return False
    if "site-packages" not in {part.lower() for part in path.parts}:
        return False
    try:
        lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeError):
        return False
    if len(lines) != 1:
        return False
    match = re.fullmatch(r"import (__editable__[A-Za-z0-9_]+_finder); \1\.install\(\)", lines[0])
    if not match:
        return False
    finder = path.parent / f"{match.group(1)}.py"
    if not is_regular_nofollow(finder):
        return False
    editable_name = path.stem.removeprefix("__editable__.").replace("_", "-").casefold()
    for metadata in path.parent.glob("*.dist-info"):
        if not is_directory_nofollow(metadata):
            continue
        metadata_name = metadata.name[: -len(".dist-info")].replace("_", "-").casefold()
        if metadata_name != editable_name:
            continue
        direct_url = metadata / "direct_url.json"
        if not is_regular_nofollow(direct_url):
            continue
        try:
            value = json.loads(direct_url.read_text(encoding="utf-8"))
            parsed = urlparse(value.get("url", ""))
            if parsed.scheme != "file" or parsed.netloc not in {"", "localhost"}:
                continue
            if value.get("dir_info", {}).get("editable") is not True:
                continue
            source = Path(url2pathname(parsed.path)).resolve(strict=True)
            try:
                source.relative_to(root)
            except ValueError:
                continue
            try:
                source.relative_to(candidate)
            except ValueError:
                if any(is_regular_nofollow(source / name) for name in ("pyproject.toml", "setup.py")):
                    return True
                continue
            # The editable source itself is under the venv candidate; deleting
            # the environment would remove the source too, so do not exempt it.
            continue
        except (OSError, UnicodeError, json.JSONDecodeError, AttributeError, TypeError):
            continue
    return False


def _python_environment_reason(candidate: Path, root: Path, site_packages: list[Path]) -> str | None:
    """Require virtualenv structure and verify installed wheel RECORD evidence where present."""
    config = candidate / "pyvenv.cfg"
    if not is_regular_nofollow(config):
        return "Python environment lacks a regular pyvenv.cfg; its environment provenance is uncertain."
    try:
        if config.lstat().st_size > 64 * 1024:
            return "pyvenv.cfg exceeds the verification limit; preserving the environment."
        settings = {}
        for line in config.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                settings[key.strip().casefold()] = value.strip()
    except (OSError, UnicodeError):
        return "pyvenv.cfg cannot be read safely; preserving the environment."
    if not settings.get("home"):
        return "pyvenv.cfg does not identify the original Python toolchain; preserving the environment."
    if os.name == "nt":
        interpreter = candidate / "Scripts" / "python.exe"
    else:
        interpreter = candidate / "bin" / "python"
    if not is_regular_nofollow(interpreter):
        return "Virtual environment interpreter is missing, linked, or not a regular file; preserving the environment."
    if not site_packages:
        return "Virtual environment has no verified site-packages directory; preserving it for review."

    environment_root = Path(os.path.abspath(candidate))
    recorded_files: set[str] = set()
    hashed_files: set[str] = set()
    distribution_count = 0
    record_entries = 0
    for site in site_packages:
        try:
            entries = list(site.iterdir())
        except OSError:
            return f"Unable to inspect Python packages under {site.relative_to(root).as_posix()}; preserving the environment."
        for metadata in entries:
            if not metadata.name.casefold().endswith(".dist-info"):
                continue
            if not is_directory_nofollow(metadata):
                return f"Python distribution metadata is linked or unsafe ({metadata.relative_to(root).as_posix()})."
            distribution_count += 1
            if not is_regular_nofollow(metadata / "METADATA"):
                return f"Python distribution metadata is incomplete ({metadata.relative_to(root).as_posix()}); preserving the environment."
            record = metadata / "RECORD"
            if not is_regular_nofollow(record):
                return f"Python distribution has no verifiable RECORD ({metadata.relative_to(root).as_posix()}); preserving the environment."
            try:
                record_info = record.lstat()
                if record_info.st_size > 16 * 1024 * 1024:
                    return f"Python distribution RECORD exceeds the verification limit ({metadata.name})."
                with record.open("r", encoding="utf-8", newline="") as stream:
                    rows = csv.reader(stream)
                    for row in rows:
                        record_entries += 1
                        if record_entries > 500_000:
                            return "Python RECORD inventory exceeds the safety limit; preserving the environment."
                        if len(row) != 3 or not row[0]:
                            return f"Python distribution RECORD is malformed ({metadata.name})."
                        target = Path(os.path.abspath(site / row[0]))
                        try:
                            target.relative_to(environment_root)
                        except ValueError:
                            return f"Python RECORD points outside its virtual environment ({row[0]})."
                        try:
                            target_info = target.lstat()
                        except OSError:
                            return f"Python RECORD references a missing installed file ({row[0]})."
                        if stat.S_ISLNK(target_info.st_mode) or is_reparse_point(target_info) or not stat.S_ISREG(target_info.st_mode):
                            return f"Python RECORD references a linked or non-regular file ({row[0]})."
                        recorded_files.add(os.path.normcase(str(target)))
                        if row[2]:
                            try:
                                if int(row[2]) != target_info.st_size:
                                    return f"Installed Python file size differs from RECORD ({row[0]})."
                            except ValueError:
                                return f"Python RECORD has an invalid file size ({row[0]})."
                        if row[1]:
                            algorithm, separator, encoded = row[1].partition("=")
                            if not separator or algorithm not in {"sha256", "sha384", "sha512"}:
                                return f"Python RECORD has an unsupported integrity entry ({row[0]})."
                            try:
                                expected = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
                                digest = hashlib.new(algorithm)
                                with target.open("rb") as installed:
                                    for chunk in iter(lambda: installed.read(1024 * 1024), b""):
                                        digest.update(chunk)
                                if digest.digest() != expected:
                                    return f"Installed Python file integrity differs from RECORD ({row[0]})."
                                hashed_files.add(os.path.normcase(str(target)))
                            except (OSError, ValueError, TypeError):
                                return f"Unable to verify installed Python file against RECORD ({row[0]})."
            except (OSError, UnicodeError, csv.Error):
                return f"Unable to parse Python distribution RECORD ({metadata.name}); preserving the environment."
            direct_url = metadata / "direct_url.json"
            if is_regular_nofollow(direct_url):
                try:
                    if direct_url.lstat().st_size > 64 * 1024:
                        return f"Python direct_url metadata exceeds the verification limit ({metadata.name})."
                    origin = json.loads(direct_url.read_text(encoding="utf-8"))
                    url = origin.get("url", "") if isinstance(origin, dict) else ""
                    editable = origin.get("dir_info", {}).get("editable") is True if isinstance(origin, dict) else False
                    parsed = urlparse(url)
                    if parsed.scheme == "file":
                        if parsed.netloc not in {"", "localhost"}:
                            return f"Python distribution references a remote or UNC local dependency ({metadata.name})."
                        source = Path(url2pathname(parsed.path)).resolve(strict=False)
                        try:
                            source.relative_to(root)
                        except ValueError:
                            return f"Python distribution references a local dependency outside the project ({metadata.name})."
                        if editable:
                            return f"Python editable installation depends on local project files ({metadata.name}); preserving for review."
                except (OSError, UnicodeError, json.JSONDecodeError, AttributeError, TypeError):
                    return f"Python direct_url metadata is malformed ({metadata.name}); preserving the environment."

    for site in site_packages:
        for current, dirs, files in os.walk(site, topdown=True, followlinks=False):
            current_path = Path(current)
            dirs[:] = [name for name in dirs if is_directory_nofollow(current_path / name)]
            for name in files:
                path = current_path / name
                relative_parts = {part.casefold() for part in path.relative_to(site).parts}
                if name.casefold().endswith(".pyc") or "__pycache__" in relative_parts:
                    continue
                normalized_path = os.path.normcase(str(Path(os.path.abspath(path))))
                if normalized_path not in recorded_files:
                    return f"Python site-packages contains an unrecorded file ({path.relative_to(candidate).as_posix()}); preserving the environment."
                if path.suffix.casefold() == ".pth":
                    if normalized_path not in hashed_files:
                        return f"Python path configuration has no matching RECORD hash ({path.relative_to(candidate).as_posix()}); preserving the environment."
                    try:
                        if path.lstat().st_size > 64 * 1024:
                            return f"Python path configuration exceeds the verification limit ({path.relative_to(candidate).as_posix()})."
                        lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.lstrip().startswith("#")]
                    except (OSError, UnicodeError):
                        return f"Python path configuration cannot be read safely ({path.relative_to(candidate).as_posix()})."
                    for line in lines:
                        if line.startswith("import "):
                            continue
                        target = Path(line)
                        if not target.is_absolute():
                            target = Path(os.path.abspath(path.parent / target))
                        try:
                            target.relative_to(environment_root)
                        except ValueError:
                            return f"Python path configuration references an external directory ({path.relative_to(candidate).as_posix()})."
                        try:
                            target_info = target.lstat()
                        except FileNotFoundError:
                            continue
                        except OSError:
                            return f"Python path configuration target cannot be inspected ({path.relative_to(candidate).as_posix()})."
                        if stat.S_ISLNK(target_info.st_mode) or is_reparse_point(target_info):
                            return f"Python path configuration references a link or reparse point ({path.relative_to(candidate).as_posix()})."
    return None


def _danger_reason(path: Path, candidate: Path, root: Path, progress: Callable[[str], None] | None = None) -> str | None:
    try:
        root_device = int(root.lstat().st_dev)
        candidate_info = candidate.lstat()
        if stat.S_ISLNK(candidate_info.st_mode) or is_reparse_point(candidate_info):
            return "Candidate is a symlink or reparse point; preserving it."
        if int(candidate_info.st_dev) != root_device:
            return "Candidate crosses a filesystem boundary."
        npm_lock_root = None
        npm_lock_packages = None
        npm_hidden_packages = None
        if candidate.name.casefold() == "node_modules":
            npm_lock_root, npm_lock_packages, npm_lock_error = _npm_lock_context(candidate, root)
            if npm_lock_error:
                return npm_lock_error
            if npm_lock_root is not None and npm_lock_packages is not None:
                npm_hidden_packages, hidden_error = _npm_hidden_lock(candidate, root)
                if hidden_error:
                    return hidden_error
        npm_mismatch = None
        python_sites: list[Path] = []

        def fail_on_walk_error(error):
            raise error

        walked_entries = 0
        for current, dirs, files in os.walk(path, topdown=True, onerror=fail_on_walk_error, followlinks=False):
            current_path = Path(current)
            try:
                if not _same_device(current_path, int(candidate_info.st_dev)):
                    return "Candidate crosses a filesystem boundary."
                for name in dirs + files:
                    walked_entries += 1
                    if progress and walked_entries % 5000 == 0:
                        progress(f"Checking candidate safety: inspected {walked_entries:,} entries under {path.relative_to(root).as_posix()}.")
                    child = current_path / name
                    info = child.lstat()
                    if stat.S_ISLNK(info.st_mode) or is_reparse_point(info):
                        return f"Contains a symlink or reparse point ({child.relative_to(root).as_posix()}); preserving the whole directory."
                    if stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
                        return f"Contains a hard-linked file ({child.relative_to(root).as_posix()}); preserving the whole directory."
                    if child.name == ".git":
                        return f"Contains a nested Git boundary ({child.relative_to(root).as_posix()})."
                    lower = child.name.lower()
                    if lower in SECRET_NAMES or lower.startswith(".env."):
                        return f"Contains a secret-like file ({child.relative_to(root).as_posix()})."
                    inside_python_site = False
                    if candidate.name.casefold() in {".venv", "venv"}:
                        for site_root in python_sites:
                            try:
                                child.relative_to(site_root)
                            except ValueError:
                                continue
                            inside_python_site = True
                            break
                    if lower in USER_DIR_NAMES and not inside_python_site:
                        return f"Contains a user-data directory ({child.relative_to(root).as_posix()})."
                    verified_editable_metadata = (
                        candidate.name.lower() in {".venv", "venv"}
                        and child.suffix.lower() == ".pth"
                        and _verified_editable_pth(child, candidate, root)
                    )
                    verified_recorded_python_path = (
                        candidate.name.casefold() in {".venv", "venv"}
                        and child.suffix.casefold() == ".pth"
                    )
                    if child.suffix.lower() in DATA_SUFFIXES and not verified_editable_metadata and not verified_recorded_python_path:
                        return f"Contains local data or an unverified download ({child.relative_to(root).as_posix()})."
                    rel_parts = child.relative_to(candidate).parts
                    if candidate.name == "__pycache__" and stat.S_ISREG(info.st_mode) and child.suffix.lower() != ".pyc":
                        return f"Contains a non-bytecode file in __pycache__ ({child.relative_to(root).as_posix()})."
                    if candidate.name == "__pycache__" and stat.S_ISDIR(info.st_mode):
                        return f"Contains an unrecognized directory in __pycache__ ({child.relative_to(root).as_posix()})."
                    if candidate.name == ".pytest_cache":
                        allowed_cache_file = child.name in {"README.md", "CACHEDIR.TAG"} or (
                            len(rel_parts) == 3 and rel_parts[:2] == ("v", "cache") and rel_parts[2] in {"nodeids", "lastfailed", "stepwise"}
                        )
                        allowed_cache_dir = stat.S_ISDIR(info.st_mode) and rel_parts in {("v",), ("v", "cache")}
                        if not allowed_cache_file and not allowed_cache_dir:
                            return f"Contains an unrecognized pytest cache entry ({child.relative_to(root).as_posix()})."
                    if candidate.name.casefold() in {".venv", "venv"} and stat.S_ISDIR(info.st_mode) and child.name.casefold() == "site-packages":
                        python_sites.append(child)
                    if stat.S_ISDIR(info.st_mode) and not _same_device(child, int(candidate_info.st_dev)):
                        return "Candidate crosses a filesystem boundary."
                    if not stat.S_ISDIR(info.st_mode) and not stat.S_ISREG(info.st_mode):
                        return f"Contains an unsupported filesystem entry ({child.relative_to(root).as_posix()}); preserving the directory."
                if npm_lock_root is not None and npm_lock_packages is not None and current_path.name.casefold() == "node_modules":
                    for name in dirs:
                        if name.casefold() in {".bin", ".vite"}:
                            continue
                        package_parent = current_path / name
                        if name.startswith("@"):
                            if not is_directory_nofollow(package_parent):
                                continue
                            try:
                                scoped_packages = list(package_parent.iterdir())
                            except OSError:
                                return f"Unable to inspect npm package scope ({package_parent.relative_to(root).as_posix()}); preserving the dependency tree."
                            for scoped in scoped_packages:
                                if not is_directory_nofollow(scoped):
                                    continue
                                relative = scoped.relative_to(candidate).as_posix()
                                mismatch = _check_npm_package(scoped, relative, candidate, npm_lock_root, npm_lock_packages, npm_hidden_packages)
                                if mismatch and npm_mismatch is None:
                                    npm_mismatch = mismatch
                        elif is_directory_nofollow(package_parent):
                            relative = package_parent.relative_to(candidate).as_posix()
                            mismatch = _check_npm_package(package_parent, relative, candidate, npm_lock_root, npm_lock_packages, npm_hidden_packages)
                            if mismatch and npm_mismatch is None:
                                npm_mismatch = mismatch
            except OSError:
                return f"Unable to inspect every child under {path.relative_to(root).as_posix()}; preserving it."
            dirs[:] = [d for d in dirs if d not in SKIP_SCAN]
        if npm_mismatch:
            return npm_mismatch
        if candidate.name.casefold() in {".venv", "venv"}:
            python_reason = _python_environment_reason(candidate, root, python_sites)
            if python_reason:
                return python_reason
    except OSError:
        return "Unable to inspect every descendant; preserving the candidate."
    return None


def _walk_dirs(root: Path, progress: Callable[[str], None] | None = None, technologies: set[str] | None = None):
    def fail_on_walk_error(error):
        raise error

    root_device = int(root.lstat().st_dev)
    visited = 0
    for current, dirs, files in os.walk(root, topdown=True, onerror=fail_on_walk_error, followlinks=False):
        visited += 1
        if progress and visited % 2000 == 0:
            progress(f"Discovering project directories: visited {visited:,} directories so far.")
        base = Path(current)
        if base != root and (base / ".git").exists():
            dirs[:] = []
            continue
        if technologies is not None:
            ignored_for_technology = {".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__", "hibernator_review"}
            if not any(part.casefold() in ignored_for_technology for part in base.relative_to(root).parts):
                technologies.update(technology_for_directory(base, files))
        descend: list[str] = []
        for name in list(dirs):
            child = base / name
            if name in SKIP_SCAN or name.casefold() == REVIEW_DIRECTORY:
                continue
            try:
                info = child.lstat()
            except OSError:
                continue
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or is_reparse_point(info):
                continue
            # Yield mount roots so a same-named candidate can be reported as
            # blocked, but never enumerate their contents.
            yield child
            if _same_device(child, root_device):
                descend.append(name)
        dirs[:] = descend


def _inside_any(path: Path, parents: list[Path]) -> bool:
    return any(path == parent or path.is_relative_to(parent) for parent in parents)


def _cache_container_item(cache: Path, root: Path) -> Item:
    relative = cache.relative_to(root).as_posix()
    return Item(
        relative,
        "cache-container",
        "REVIEW",
        0,
        "The __pycache__ directory is not staged as a whole; individual bytecode files are assessed separately and every other entry is preserved.",
        restore_hint="Python can recreate matching bytecode from its source files.",
    )


def _preserved_cache_entry(path: Path, root: Path, info: os.stat_result) -> Item:
    relative = path.relative_to(root).as_posix()
    if stat.S_ISLNK(info.st_mode) or is_reparse_point(info) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        return Item(relative, "local-content", "BLOCKED", 0, "Linked or unsupported cache content is preserved.")
    if stat.S_ISDIR(info.st_mode):
        return Item(relative, "local-content", "REVIEW", 0, "Nested cache directories are not inspected as Python bytecode candidates and are preserved.")
    if info.st_nlink > 1:
        return Item(relative, "local-content", "BLOCKED", info.st_size, "Hard-linked cache content is preserved.")
    from .rules import protected_secret

    if protected_secret(path.name):
        return Item(relative, "local-data", "KEEP", info.st_size, "Secret-like cache content is protected.")
    if path.name.casefold() in {"requirements.txt", "pyproject.toml", "setup.py", "setup.cfg"} or path.suffix.casefold() in {".py", ".pyi", ".toml", ".cfg", ".ini"}:
        return Item(relative, "source", "KEEP", info.st_size, "Source or project configuration is preserved.")
    if path.suffix.casefold() in DATA_SUFFIXES:
        return Item(relative, "local-data", "REVIEW", info.st_size, "Local data or a downloaded file has no verified recovery source.")
    return Item(relative, "local-content", "REVIEW", info.st_size, "Unknown cache-folder content is preserved by default.")


def _bytecode_items(
    root: Path,
    git: GitState,
    cache_directories: list[Path],
    directory_candidates: list[Path],
    *,
    progress: Callable[[str], None] | None = None,
) -> list[Item]:
    """Return file-level candidates only for standard pyc names with exact source evidence."""
    root_device = int(root.lstat().st_dev)
    result: list[Item] = []
    for cache in cache_directories:
        if cache.name != "__pycache__" or _inside_any(cache, directory_candidates):
            continue
        try:
            cache_info = cache.lstat()
            if not stat.S_ISDIR(cache_info.st_mode) or stat.S_ISLNK(cache_info.st_mode) or is_reparse_point(cache_info):
                continue
            if int(cache_info.st_dev) != root_device:
                result.append(Item(cache.relative_to(root).as_posix(), "cache-container", "BLOCKED", 0, "The cache folder crosses a filesystem boundary and was not inspected."))
                continue
            with os.scandir(cache) as entries:
                children = []
                for entry in entries:
                    if len(children) >= MAX_CACHE_ENTRIES:
                        children = None
                        break
                    children.append(Path(entry.path))
        except OSError:
            result.append(Item(cache.relative_to(root).as_posix(), "cache-container", "BLOCKED", 0, "The cache folder could not be inspected completely; it was preserved."))
            continue

        if children is None:
            result.append(Item(cache.relative_to(root).as_posix(), "cache-container", "BLOCKED", 0, "The cache folder exceeded the per-directory inspection limit; no entries were selected."))
            continue

        result.append(_cache_container_item(cache, root))
        for path in children:
            try:
                info = path.lstat()
            except OSError:
                result.append(Item(path.relative_to(root).as_posix(), "local-content", "BLOCKED", 0, "Cache entry could not be inspected; it was preserved."))
                continue
            if path.suffix.casefold() != ".pyc":
                result.append(_preserved_cache_entry(path, root, info))
                continue

            relative = path.relative_to(root).as_posix()
            reason = None
            source_path: Path | None = None
            if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or is_reparse_point(info):
                reason = "Bytecode entry is linked or not a regular file; it is preserved."
            elif int(info.st_dev) != root_device or int(cache_info.st_dev) != root_device:
                reason = "Bytecode entry crosses a filesystem boundary; it is preserved."
            elif info.st_nlink != 1:
                reason = "Hard-linked bytecode is preserved."
            elif git.protects(relative):
                reason = "Git-tracked or staged bytecode is protected."
            else:
                try:
                    source_path = Path(importlib.util.source_from_cache(str(path)))
                except (ValueError, NotImplementedError):
                    reason = "Bytecode filename does not follow a recognized PEP 3147/488 cache form."
                if reason is None and (source_path.parent != cache.parent or source_path.suffix != ".py"):
                    reason = "Bytecode does not map to an exact adjacent .py source file."
                if reason is None:
                    try:
                        source_info = source_path.lstat()
                    except OSError:
                        reason = "The exact adjacent .py source is missing or cannot be inspected."
                    else:
                        if not stat.S_ISREG(source_info.st_mode) or stat.S_ISLNK(source_info.st_mode) or is_reparse_point(source_info):
                            reason = "The exact adjacent .py source is linked or not a regular file."
                        elif int(source_info.st_dev) != root_device:
                            reason = "The exact adjacent .py source crosses a filesystem boundary."

            if reason:
                decision = "KEEP" if "tracked" in reason.casefold() else "BLOCKED"
                result.append(Item(relative, "cache-file", decision, info.st_size if stat.S_ISREG(info.st_mode) else 0, reason, "python-bytecode-file-v1"))
                continue

            try:
                source_digest, _ = tree_observation(source_path, progress=progress)
                candidate_digest, size = tree_observation(path, progress=progress)
                item_identity = identity(path)
                evidence = {
                    "path": source_path.relative_to(root).as_posix(),
                    "identity": identity(source_path),
                    "parent_identity": {"device": int(source_path.parent.lstat().st_dev), "inode": int(source_path.parent.lstat().st_ino)},
                    "tree_digest": source_digest,
                }
            except (OSError, ValueError):
                result.append(Item(relative, "cache-file", "BLOCKED", info.st_size, "Bytecode or source changed during observation; both are preserved.", "python-bytecode-file-v1"))
                continue
            result.append(Item(
                relative,
                "cache-file",
                "REGENERABLE",
                size,
                "Recognized PEP 3147/488 bytecode with a regular, exact adjacent .py source; only this file is eligible and other cache entries remain untouched.",
                "python-bytecode-file-v1",
                "Python can regenerate this bytecode file from the preserved adjacent source.",
                identity=item_identity,
                tree_digest=candidate_digest,
                item_type="file",
                source_evidence=evidence,
                parent_identity={"device": int(cache_info.st_dev), "inode": int(cache_info.st_ino)},
            ))
    return result


def scan(project: str | os.PathLike[str], *, progress: Callable[[str], None] | None = None) -> ScanReport:
    root = canonical_root(project)
    git = read_git_state(root)
    try:
        root_identity = identity(root)
        root_device = int(root.lstat().st_dev)
        if progress:
            progress("Measuring project contents and excluding HIBERNATOR_REVIEW.")
        total = logical_size(root, boundary_device=root_device, exclude_top_level={"HIBERNATOR_REVIEW"}, progress=progress)
        tech_found: set[str] = set()
    except OSError as exc:
        raise ScanFailure(f"Unable to inspect project completely: {exc}") from exc

    items: list[Item] = []
    candidate_roots: list[Path] = []
    candidates = []
    cache_directories: list[Path] = []
    for path in _walk_dirs(root, progress=progress, technologies=tech_found):
        if path.name == "__pycache__":
            cache_directories.append(path)
        rule, missing = rule_for(path, root)
        if rule:
            candidates.append((path, rule))
        elif missing:
            rel = path.relative_to(root).as_posix()
            items.append(Item(rel, "unknown", "REVIEW", logical_size(path, boundary_device=root_device), missing, restore_hint="No verified recreation procedure."))

    tech = sorted(tech_found)
    for path, rule in sorted(candidates, key=lambda pair: (len(pair[0].parts), str(pair[0]))):
        if any(parent == path or parent in path.parents for parent in candidate_roots):
            continue
        rel = path.relative_to(root).as_posix()
        why = None
        if _tracked_under(path, root, git):
            why = "Contains Git-tracked content; tracked artifacts are always preserved."
        elif any((path / marker).exists() for marker in (".git",)):
            why = "Contains a nested Git boundary."
        else:
            why = _danger_reason(path, path, root, progress=progress)
        try:
            item_id = identity(path)
            if why:
                size = logical_size(path, boundary_device=root_device, progress=progress)
                tree_hash = None
            else:
                tree_hash, size = tree_observation(path, progress=progress)
        except OSError:
            size, item_id, tree_hash = 0, {}, None
            why = "Unable to inspect candidate completely; preserving it."
        decision = "KEEP" if why and "tracked" in why.lower() else ("BLOCKED" if why else "REGENERABLE")
        warnings = []
        if rule["id"] == "node-dependencies-v1":
            warnings.append("npm package metadata, lock entries, and npm's hidden install lock are compared when available; these do not prove installed files match the registry archive, so review local patches before manual deletion.")
        elif rule["id"] == "python-venv-v1":
            warnings.append("Where pip RECORD hashes are available they are checked for local modifications; review the original Python toolchain, manifests, local packages, and environment-specific data before manual deletion.")
        if why:
            items.append(Item(rel, rule["kind"], decision, size, why, rule["id"], rule["restore"], warnings=warnings, identity=item_id, tree_digest=tree_hash))
        else:
            candidate_roots.append(path)
            reason = "Recognized artifact with matching project manifest/lockfile; no protected descendants detected."
            if rule["id"] == "python-venv-v1":
                reason = "Valid pyvenv.cfg and interpreter layout; installed wheel RECORD hashes match where provided; no editable or external local dependency was detected."
            items.append(Item(rel, rule["kind"], decision, size, reason, rule["id"], rule["restore"], warnings=warnings, identity=item_id, tree_digest=tree_hash))

    bytecode_items = _bytecode_items(root, git, cache_directories, candidate_roots, progress=progress)
    for item in bytecode_items:
        items.append(item)
        if item.decision == "REGENERABLE":
            candidate_roots.append(root / item.path)

    # Explicitly surface top-level unknowns and local data without traversing links.
    for child in root.iterdir():
        if child.name in SKIP_SCAN or any(parent == child or parent in child.parents for parent in candidate_roots):
            continue
        if any(item.path == child.name for item in items):
            continue
        if child.name.casefold() == REVIEW_DIRECTORY:
            items.append(Item(child.name, "hibernator-review", "KEEP", 0, "Reserved review data is excluded from scans and preserved.", restore_hint="Use hibernator status to inspect transactions; use undo before manual deletion."))
            continue
        low = child.name.lower()
        try:
            size = logical_size(child, boundary_device=root_device)
        except OSError:
            size = 0
        if low in SECRET_NAMES or low.startswith(".env."):
            items.append(Item(child.name, "local-data", "KEEP", size, "Secret-like content is protected."))
        elif low in USER_DIR_NAMES or child.suffix.lower() in DATA_SUFFIXES:
            items.append(Item(child.name, "download" if child.suffix.lower() in DATA_SUFFIXES else "local-data", "REVIEW", size, "Local data or download has no verified recovery source."))
        elif child.name in SOURCE_DIRS or _tracked_under(child, root, git):
            items.append(Item(child.name, "source", "KEEP", size, "Source, configuration, or Git-tracked content is preserved."))
        else:
            items.append(Item(child.name, "unknown", "REVIEW", size, "Unknown project content is preserved by default."))

    if identity(root) != root_identity:
        raise ScanFailure("Project root identity changed during scan; no result is trusted.")
    items.sort(key=lambda item: (item.path.casefold(), item.path))
    return ScanReport("1", str(root), str(git.root), utc_now(), tech, total, "logical bytes (file lengths; links not followed)", git.snapshot, git.tracked_snapshot, items)
