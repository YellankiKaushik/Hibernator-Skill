"""Reversible, plan-bound moves into a project-local review folder.

Staging never removes candidate content.  The private transaction journal lives
outside both the project and the disposable review folder so recovery guidance
survives if the owner manually deletes the staged run.
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile
import uuid
from pathlib import Path, PureWindowsPath
from typing import Any, Callable, Iterator

from .discovery import canonical_root, scan
from .errors import ApplyRefused, InvalidPlan
from .git_state import read_git_state
from .plans import validate_current, validate_plan
from .reports import report_directory
from .util import canonical_json, digest, identity, is_directory_nofollow, is_reparse_point, is_regular_nofollow, tree_fingerprint, utc_now, windows_component_is_unsafe


REVIEW_NAME = "HIBERNATOR_REVIEW"
TRANSACTION_SCHEMA = "1"
_RUN_ID = re.compile(r"^[0-9a-f]{32}$")


def _project_key(root: Path) -> str:
    return hashlib.sha256(os.fsencode(str(root))).hexdigest()


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _entry_exists(path: Path) -> bool:
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _directory_identity(path: Path) -> dict[str, int]:
    info = path.lstat()
    return {"device": int(info.st_dev), "inode": int(info.st_ino)}


def _check_directory_components(path: Path) -> None:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or is_reparse_point(info) or not stat.S_ISDIR(info.st_mode):
            raise ApplyRefused(f"Recovery-record path contains a link, reparse point, or non-directory: {current}")


def transaction_directory(root: Path, *, create: bool = True) -> Path:
    root = canonical_root(root)
    base = Path(os.path.abspath(report_directory().parent / "transactions"))
    try:
        _check_directory_components(base)
        resolved_base = base.resolve(strict=False)
        if _inside(resolved_base, root):
            raise ValueError
    except (OSError, ValueError):
        base = root.parent / ".hibernator-state" / "transactions"
        _check_directory_components(base)
        resolved_base = base.resolve(strict=False)
    if _inside(resolved_base, root):
        raise ApplyRefused("Cannot find a private recovery-record directory outside the selected project.")
    directory = resolved_base / _project_key(root)
    if create:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        _check_directory_components(directory)
        directory = directory.resolve(strict=True)
    else:
        _check_directory_components(directory)
        directory = directory.resolve(strict=False)
    if _inside(directory, root) or (_entry_exists(directory) and not is_directory_nofollow(directory)):
        raise ApplyRefused("The recovery-record directory is unsafe or inside the selected project.")
    if create and os.name == "posix":
        directory.chmod(0o700)
    return directory


def _manifest_digest(value: dict[str, Any]) -> str:
    return digest({key: item for key, item in value.items() if key != "manifest_digest"})


def _flush_parent(path: Path) -> None:
    if os.name != "posix":
        return
    if not hasattr(os, "O_DIRECTORY"):
        raise OSError("Directory flush is unavailable; the transaction journal cannot be made durable.")
    flags = os.O_RDONLY | os.O_DIRECTORY
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    fd = os.open(path.parent, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save_manifest(value: dict[str, Any], directory: Path) -> Path:
    value["updated_at"] = utc_now()
    value["manifest_digest"] = _manifest_digest(value)
    target = directory / f"transaction-{value['run_id']}.json"
    fd, temporary = tempfile.mkstemp(prefix=".hibernator-transaction-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(canonical_json(value) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        _flush_parent(target)
        if os.name == "posix":
            target.chmod(0o600)
        return target
    finally:
        try:
            Path(temporary).unlink(missing_ok=True)
        except OSError:
            pass


def _validate_relative(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or "\0" in value:
        raise InvalidPlan(f"Transaction {label} is invalid.")
    path = Path(value)
    win_path = PureWindowsPath(value)
    parts = path.parts
    win_parts = win_path.parts
    if (
        path.is_absolute() or win_path.is_absolute() or win_path.drive or "\\" in value
        or ".." in parts or ".." in win_parts or not parts
        or any(part in {"", "."} for part in parts)
        or (os.name == "nt" and any(windows_component_is_unsafe(part) for part in win_parts))
    ):
        raise InvalidPlan(f"Transaction {label} escapes the project root.")
    return value


def validate_manifest(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or value.get("schema_version") != TRANSACTION_SCHEMA:
        raise InvalidPlan("Unsupported or malformed transaction manifest.")
    if not _RUN_ID.fullmatch(str(value.get("run_id", ""))) or value.get("manifest_digest") != _manifest_digest(value):
        raise InvalidPlan("Transaction manifest identifier or integrity digest is invalid.")
    if not isinstance(value.get("root"), str) or not isinstance(value.get("candidates"), list):
        raise InvalidPlan("Transaction manifest is incomplete.")
    def valid_identity(observation: Any, required: tuple[str, ...]) -> bool:
        return isinstance(observation, dict) and all(type(observation.get(key)) is int and observation[key] >= 0 for key in required)

    if not valid_identity(value.get("root_identity"), ("device", "inode")):
        raise InvalidPlan("Transaction project identity observation is malformed.")
    for name in ("review_root_identity", "run_root_identity"):
        observation = value.get(name)
        if observation is not None and not valid_identity(observation, ("device", "inode")):
            raise InvalidPlan(f"Transaction {name} observation is malformed.")
    if not isinstance(value.get("created_at"), str) or not isinstance(value.get("updated_at"), str):
        raise InvalidPlan("Transaction timestamps are missing or malformed.")
    allowed_states = {"PREPARING", "STAGING", "STAGED", "ROLLING_BACK", "ROLLED_BACK", "PARTIAL", "UNDOING", "UNDONE", "PARTIAL_UNDO"}
    if value.get("state") not in allowed_states:
        raise InvalidPlan("Transaction state is invalid.")
    observed_paths: list[str] = []
    for candidate in value["candidates"]:
        if not isinstance(candidate, dict) or candidate.get("decision") != "REGENERABLE":
            raise InvalidPlan("Transaction candidate is malformed or ineligible.")
        original = _validate_relative(candidate.get("original_path"), "original path")
        original_parts = Path(original).parts
        if any(part.casefold() == ".git" for part in original_parts) or original_parts[0].casefold() == REVIEW_NAME.casefold():
            raise InvalidPlan("Transaction original path contains protected Git or review data.")
        normalized = original.replace("\\", "/").casefold()
        if any(normalized == other or normalized.startswith(other + "/") or other.startswith(normalized + "/") for other in observed_paths):
            raise InvalidPlan("Transaction candidate paths overlap or are duplicated.")
        observed_paths.append(normalized)
        staged = _validate_relative(candidate.get("staged_path"), "staged path")
        expected = f"{REVIEW_NAME}/{value['run_id']}/{original}"
        if staged.replace("\\", "/").casefold() != expected.casefold():
            raise InvalidPlan("Transaction staged path does not match its original path and run identifier.")
        if candidate.get("status") not in {"PENDING", "MOVING", "STAGED", "RESTORING", "RESTORED", "MISSING", "COLLISION", "UNKNOWN"}:
            raise InvalidPlan("Transaction candidate state is invalid.")
        item_type = candidate.get("item_type", "directory")
        if not isinstance(item_type, str) or item_type not in {"directory", "file"}:
            raise InvalidPlan("Transaction candidate filesystem entry type is invalid.")
        if type(candidate.get("logical_bytes")) is not int or candidate["logical_bytes"] < 0:
            raise InvalidPlan("Transaction candidate size is invalid.")
        if not valid_identity(candidate.get("identity"), ("device", "inode", "mode", "size")) or not isinstance(candidate.get("tree_digest"), str) or not re.fullmatch(r"[0-9a-f]{64}", candidate["tree_digest"]):
            raise InvalidPlan("Transaction candidate integrity observations are missing.")
        if item_type == "file":
            evidence = candidate.get("source_evidence")
            if candidate.get("rule_id") != "python-bytecode-file-v1" or not isinstance(evidence, dict):
                raise InvalidPlan("File transaction candidate is missing its verified bytecode source evidence.")
            evidence_path = _validate_relative(evidence.get("path"), "bytecode source path")
            try:
                expected_source = Path(importlib.util.source_from_cache(str(Path(*PureWindowsPath(original).parts)))).as_posix()
            except (ValueError, NotImplementedError):
                try:
                    expected_source = Path(importlib.util.source_from_cache(str(Path(*Path(original).parts)))).as_posix()
                except (ValueError, NotImplementedError):
                    raise InvalidPlan("Transaction file candidate is not a recognized Python bytecode cache path.")
            if evidence_path != expected_source:
                raise InvalidPlan("Transaction source evidence does not match its bytecode filename.")
            if not valid_identity(evidence.get("identity"), ("device", "inode", "mode", "size")) or not isinstance(evidence.get("tree_digest"), str) or not re.fullmatch(r"[0-9a-f]{64}", evidence["tree_digest"]):
                raise InvalidPlan("Transaction bytecode source integrity observations are malformed.")
            for observation, label in ((candidate.get("parent_identity"), "candidate parent"), (evidence.get("parent_identity"), "source parent")):
                if not valid_identity(observation, ("device", "inode")):
                    raise InvalidPlan(f"Transaction {label} identity observation is malformed.")
        elif "source_evidence" in candidate or "parent_identity" in candidate:
            raise InvalidPlan("Directory transaction candidate cannot contain file source evidence.")
    return value


def _load_manifest_file(path: Path, root: Path | None = None) -> dict[str, Any]:
    try:
        entry = path.lstat()
        if not is_regular_nofollow(path) or entry.st_size > 64 * 1024 * 1024:
            raise InvalidPlan("Transaction manifest must be a regular, non-link file.")
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if (entry.st_dev, entry.st_ino) != (opened.st_dev, opened.st_ino):
                raise InvalidPlan("Transaction manifest changed while opening; inspect it manually.")
            encoded = stream.read(64 * 1024 * 1024 + 1)
        if len(encoded) > 64 * 1024 * 1024:
            raise InvalidPlan("Transaction manifest exceeds the verification limit.")
        value = json.loads(encoded.decode("utf-8"))
    except InvalidPlan:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise InvalidPlan(f"Cannot read a valid transaction manifest: {exc}") from exc
    value = validate_manifest(value)
    resolved = path.resolve(strict=True)
    manifest_root = canonical_root(value["root"])
    if root is not None and canonical_root(root) != manifest_root:
        raise InvalidPlan("Transaction manifest belongs to a different project root.")
    expected_directory = transaction_directory(manifest_root, create=False)
    if resolved.parent != expected_directory or resolved.name != f"transaction-{value['run_id']}.json":
        raise InvalidPlan("Transaction manifest is not in its private recovery-record location.")
    return value


def load_manifest(path: Path) -> dict[str, Any]:
    return _load_manifest_file(path)


def manifest_path(root: Path, run_id: str) -> Path:
    if not _RUN_ID.fullmatch(run_id):
        raise InvalidPlan("Transaction identifier must be 32 lowercase hexadecimal characters.")
    return transaction_directory(root) / f"transaction-{run_id}.json"


def _safe_project_path(root: Path, relative: str, *, require_parents: bool = True) -> Path:
    relative = _validate_relative(relative, "candidate path")
    parts = Path(relative).parts
    if any(part.casefold() == ".git" for part in parts) or parts[0].casefold() == REVIEW_NAME.casefold():
        raise InvalidPlan("Transaction path contains a protected administrative or review directory.")
    current = root
    for part in parts[:-1]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if require_parents:
                raise ApplyRefused(f"A candidate parent is missing: {relative}")
            return root.joinpath(*parts)
        if stat.S_ISLNK(info.st_mode) or is_reparse_point(info) or not stat.S_ISDIR(info.st_mode):
            raise ApplyRefused(f"A candidate parent is linked or unsafe: {relative}")
        if not is_directory_nofollow(current):
            raise ApplyRefused(f"A candidate parent is missing, linked, or unsafe: {relative}")
        if int(current.lstat().st_dev) != int(root.lstat().st_dev):
            raise ApplyRefused(f"A candidate crosses a filesystem boundary: {relative}")
    return root.joinpath(*parts)


def _ensure_project_parents(root: Path, relative: str) -> Path:
    """Create only missing real-directory parents during a safe undo."""
    relative = _validate_relative(relative, "candidate path")
    parts = Path(relative).parts
    current = root
    root_device = int(root.lstat().st_dev)
    for part in parts[:-1]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            try:
                current.mkdir(mode=0o700)
            except FileExistsError:
                pass
            info = current.lstat()
            _flush_parent(current)
        if stat.S_ISLNK(info.st_mode) or is_reparse_point(info) or not stat.S_ISDIR(info.st_mode):
            raise ApplyRefused(f"An original parent is linked or unsafe: {relative}")
        if int(info.st_dev) != root_device:
            raise ApplyRefused(f"An original parent crosses a filesystem boundary: {relative}")
    return root.joinpath(*parts)


def _assert_candidate_matches(root: Path, candidate: dict[str, Any]) -> Path:
    source = _safe_project_path(root, candidate["path"])
    item_type = candidate.get("item_type", "directory")
    if not _candidate_entry_type_matches(source, item_type, root):
        raise ApplyRefused(f"Candidate is no longer the expected safe filesystem entry: {candidate['path']}")
    if item_type == "file" and _directory_identity(source.parent) != candidate.get("parent_identity"):
        raise ApplyRefused(f"Candidate parent directory changed after approval: {candidate['path']}")
    current_id = identity(source)
    if current_id != candidate.get("identity"):
        raise ApplyRefused(f"Candidate identity changed after approval: {candidate['path']}")
    if item_type == "file" and tree_fingerprint(source) != candidate.get("tree_digest"):
        raise ApplyRefused(f"Candidate file content changed after approval: {candidate['path']}")
    _assert_source_evidence(root, candidate)
    return source


def _candidate_entry_type_matches(path: Path, item_type: str, root: Path) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    if int(info.st_dev) != int(root.lstat().st_dev) or is_reparse_point(info):
        return False
    if item_type == "file":
        return stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode) and info.st_nlink == 1
    return stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)


def _assert_source_evidence(root: Path, candidate: dict[str, Any]) -> None:
    evidence = candidate.get("source_evidence")
    if evidence is None:
        return
    source = _safe_project_path(root, evidence["path"])
    if not is_regular_nofollow(source) or int(source.lstat().st_dev) != int(root.lstat().st_dev):
        raise ApplyRefused(f"Bytecode source evidence is no longer a safe regular file: {evidence['path']}")
    if _directory_identity(source.parent) != evidence.get("parent_identity"):
        raise ApplyRefused(f"Bytecode source parent changed after approval: {evidence['path']}")
    if identity(source) != evidence["identity"] or tree_fingerprint(source) != evidence["tree_digest"]:
        raise ApplyRefused(f"Bytecode source evidence changed after approval: {evidence['path']}")


def _destination_root(root: Path, run_id: str, known_review_identity: dict[str, int] | None) -> tuple[Path, Path, dict[str, int]]:
    review_root = root / REVIEW_NAME
    try:
        review_info = review_root.lstat()
    except FileNotFoundError:
        review_root.mkdir(mode=0o700)
        _flush_parent(review_root)
        review_id = _directory_identity(review_root)
    else:
        if not stat.S_ISDIR(review_info.st_mode) or stat.S_ISLNK(review_info.st_mode) or is_reparse_point(review_info):
            raise ApplyRefused(f"Existing {REVIEW_NAME} is a link, reparse point, or non-directory; it was left untouched.")
        review_id = _directory_identity(review_root)
        if known_review_identity is None or review_id != known_review_identity:
            raise ApplyRefused(f"Existing {REVIEW_NAME} has no matching Hibernator transaction record; it was left untouched.")
    run_root = review_root / run_id
    run_root.mkdir(mode=0o700, exist_ok=False)
    _flush_parent(run_root)
    return review_root, run_root, review_id


def _known_review_identity(root: Path) -> dict[str, int] | None:
    directory = transaction_directory(root)
    if not directory.exists():
        return None
    matches: list[dict[str, int]] = []
    for record in directory.glob("transaction-*.json"):
        try:
            value = _load_manifest_file(record, root)
        except (OSError, InvalidPlan):
            continue
        observed = value.get("review_root_identity")
        if isinstance(observed, dict) and value.get("state") in {"STAGING", "STAGED", "ROLLING_BACK", "ROLLED_BACK", "PARTIAL", "UNDOING", "UNDONE", "PARTIAL_UNDO"}:
            matches.append(observed)
    return matches[-1] if matches else None


@contextlib.contextmanager
def _project_lock(root: Path) -> Iterator[None]:
    directory = transaction_directory(root)
    path = directory / ".lock"
    stream = path.open("a+b")
    try:
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, BlockingIOError) as exc:
            raise ApplyRefused("Another Hibernator stage or undo transaction is active for this project.") from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
    finally:
        stream.close()


def _rename_no_replace(source: Path, destination: Path) -> None:
    """Same-volume rename with an atomic no-overwrite guarantee where available."""
    if os.name == "nt":
        os.rename(source, destination)  # Windows rename refuses an existing destination.
        return
    old_name, new_name = os.fsencode(source), os.fsencode(destination)
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform.startswith("linux"):
        renameat2 = getattr(libc, "renameat2", None)
        if renameat2 is None:
            raise ApplyRefused("This Linux runtime lacks atomic no-overwrite rename support; no files were moved.")
        renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
        renameat2.restype = ctypes.c_int
        result = renameat2(-100, old_name, -100, new_name, 1)  # AT_FDCWD, RENAME_NOREPLACE
    elif sys.platform == "darwin":
        renamex_np = getattr(libc, "renamex_np", None)
        if renamex_np is None:
            raise ApplyRefused("This macOS runtime lacks atomic no-overwrite rename support; no files were moved.")
        renamex_np.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        renamex_np.restype = ctypes.c_int
        result = renamex_np(old_name, new_name, 0x00000004)  # RENAME_EXCL
    else:
        raise ApplyRefused("Atomic no-overwrite rename is not verified on this platform; no files were moved.")
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))


def _new_manifest(plan: dict[str, Any], run_id: str) -> dict[str, Any]:
    candidates = []
    for item in plan["candidates"]:
        relative = _validate_relative(item.get("path"), "plan candidate")
        staged = f"{REVIEW_NAME}/{run_id}/{relative}"
        candidates.append({
            "original_path": relative,
            "staged_path": staged,
            "decision": item["decision"],
            "item_type": item.get("item_type", "directory"),
            "category": item.get("category", "unknown"),
            "classification_reason": item.get("reason", ""),
            "classification_warnings": item.get("warnings", []),
            "rule_id": item.get("rule_id"),
            "restore_hint": item.get("restore_hint", "Recovery not verified; preserved."),
            "logical_bytes": item.get("logical_bytes", 0),
            "identity": item.get("identity", {}),
            "tree_digest": item.get("tree_digest"),
            "status": "PENDING",
        })
        if "source_evidence" in item:
            candidates[-1]["source_evidence"] = item["source_evidence"]
            candidates[-1]["parent_identity"] = item["parent_identity"]
    now = utc_now()
    return {
        "schema_version": TRANSACTION_SCHEMA,
        "transaction_type": "staging",
        "run_id": run_id,
        "created_at": now,
        "updated_at": now,
        "state": "PREPARING",
        "root": plan["root"],
        "root_identity": plan["root_identity"],
        "plan_id": plan["plan_id"],
        "plan_digest": plan["digest"],
        "rule_pack_version": plan["rule_pack_version"],
        "review_root_identity": None,
        "run_root_identity": None,
        "candidates": candidates,
        "estimated_logical_bytes": sum(item["logical_bytes"] for item in candidates),
        "staged_logical_bytes": 0,
        "reclaimed_bytes": 0,
        "recovery_guidance": {
            "before_manual_deletion": "Use hibernator undo --report <manifest> to restore staged files. Undo refuses collisions and never overwrites.",
            "after_manual_deletion": "Use hibernator restore --project <project-root> --dry-run to get install guidance from preserved manifests and lockfiles. This does not recover unique local data or run installers.",
            "installers_executed": False,
        },
    }


def stage_plan(plan: dict[str, Any], *, approved_digest: str, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Revalidate and stage precisely the candidate paths in an approved plan."""
    validate_plan(plan)
    if not isinstance(approved_digest, str) or approved_digest != plan.get("digest"):
        raise ApplyRefused("Staging approval must exactly match the plan digest; nothing was moved.")
    root = canonical_root(plan["root"])
    root_observation = identity(root)
    if root != Path(plan["root"]) or {key: root_observation[key] for key in ("device", "inode")} != plan["root_identity"]:
        raise InvalidPlan("Selected project identity changed; create a fresh plan.")
    if not plan["candidates"]:
        raise ApplyRefused("The approved plan has no staging candidates.")
    rels = [item["path"].replace("\\", "/").casefold() for item in plan["candidates"]]
    if len(rels) != len(set(rels)) or any(a.startswith(b + "/") or b.startswith(a + "/") for i, a in enumerate(rels) for b in rels[i + 1:]):
        raise InvalidPlan("Plan candidates overlap or contain duplicate paths; create a fresh plan.")
    for item in plan["candidates"]:
        _validate_relative(item.get("path"), "plan candidate")
        if item["decision"] != "REGENERABLE":
            raise InvalidPlan("Plan contains a candidate that is not classified REGENERABLE.")

    with _project_lock(root):
        # Recompute classification, Git state, identity, and candidate content
        # after the owner approves, so the moved set remains bound to the digest.
        if progress:
            progress("Revalidating the approved plan and candidate contents.")
        validate_current(plan, progress=progress)
        run_id = uuid.uuid4().hex
        manifest = _new_manifest(plan, run_id)
        records = transaction_directory(root)
        manifest["manifest_path"] = str(records / f"transaction-{run_id}.json")
        record_path = save_manifest(manifest, records)
        try:
            review_root, run_root, review_id = _destination_root(root, run_id, _known_review_identity(root))
            manifest["review_root_identity"] = review_id
            manifest["run_root_identity"] = _directory_identity(run_root)
            manifest["state"] = "STAGING"
            manifest["review_path"] = str(review_root)
            manifest["run_path"] = str(run_root)
            save_manifest(manifest, records)
        except BaseException as exc:
            manifest["state"] = "PARTIAL"
            manifest["error"] = f"Staging destination setup failed before any candidate move: {type(exc).__name__}: {exc}"
            save_manifest(manifest, records)
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            return manifest

        moved: list[int] = []
        try:
            for index, candidate in enumerate(plan["candidates"]):
                if progress:
                    progress(f"Moving candidate {index + 1}/{len(plan['candidates'])}: {candidate['path']}")
                source = _assert_candidate_matches(root, candidate)
                relative = _validate_relative(candidate["path"], "candidate path")
                entry = manifest["candidates"][index]
                destination = _ensure_staged_parent(
                    root,
                    entry["staged_path"],
                    manifest["review_root_identity"],
                    manifest["run_root_identity"],
                ) / Path(entry["staged_path"]).parts[-1]
                manifest["candidates"][index]["status"] = "MOVING"
                save_manifest(manifest, records)
                # The journal flush can take time. Revalidate both path chains
                # immediately before the platform rename to narrow substitution races.
                source = _assert_candidate_matches(root, candidate)
                destination = _safe_staged_path(
                    root,
                    entry["staged_path"],
                    expected_review_identity=manifest["review_root_identity"],
                    expected_run_identity=manifest["run_root_identity"],
                )
                if not is_directory_nofollow(destination.parent) or int(destination.parent.lstat().st_dev) != int(root.lstat().st_dev):
                    raise ApplyRefused(f"Staging destination parent changed or crossed a filesystem boundary: {entry['staged_path']}")
                _rename_no_replace(source, destination)
                moved.append(index)
                moved_identity = identity(destination)
                if moved_identity != candidate["identity"]:
                    raise OSError(f"Candidate identity changed during same-volume move: {relative}")
                if tree_fingerprint(destination, progress=progress) != candidate.get("tree_digest"):
                    raise OSError(f"Candidate content changed during staging; safe rollback was attempted: {relative}")
                if source.exists() or source.is_symlink():
                    raise OSError(f"Original candidate path remains after move: {relative}")
                manifest["candidates"][index]["status"] = "STAGED"
                manifest["candidates"][index]["staged_identity"] = moved_identity
                manifest["staged_logical_bytes"] += candidate["logical_bytes"]
                save_manifest(manifest, records)
            git = read_git_state(root)
            if git.tracked_snapshot != plan["tracked_snapshot"]:
                raise ApplyRefused("Tracked Git state changed during staging; safe rollback was attempted.")
        except BaseException as exc:
            manifest["state"] = "ROLLING_BACK"
            manifest["error"] = f"Staging stopped: {type(exc).__name__}: {exc}"
            save_manifest(manifest, records)
            rollback_errors = []
            rollback_indices = [
                index for index, entry in enumerate(manifest["candidates"])
                if index in moved or entry["status"] in {"MOVING", "STAGED"}
            ]
            for index in reversed(rollback_indices):
                entry = manifest["candidates"][index]
                try:
                    original = _safe_project_path(root, entry["original_path"], require_parents=False)
                    staged = _safe_staged_path(root, entry["staged_path"])
                    if not _entry_exists(staged):
                        if _entry_exists(original) and _candidate_entry_type_matches(original, entry.get("item_type", "directory"), root) and identity(original) == entry["identity"] and tree_fingerprint(original, progress=progress) == entry["tree_digest"]:
                            entry["status"] = "RESTORED"
                            save_manifest(manifest, records)
                            continue
                        rollback_errors.append(f"Neither recorded content nor a verified original is present for {entry['original_path']}")
                        entry["status"] = "UNKNOWN"
                        save_manifest(manifest, records)
                        continue
                    if _entry_exists(original):
                        rollback_errors.append(f"Original path now exists: {entry['original_path']}")
                        entry["status"] = "COLLISION"
                        continue
                    if not _candidate_entry_type_matches(staged, entry.get("item_type", "directory"), root) or identity(staged) != entry.get("staged_identity", entry["identity"]):
                        rollback_errors.append(f"Staged identity cannot be verified: {entry['staged_path']}")
                        entry["status"] = "UNKNOWN"
                        continue
                    if tree_fingerprint(staged, progress=progress) != entry["tree_digest"]:
                        rollback_errors.append(f"Staged content changed during rollback: {entry['staged_path']}")
                        entry["status"] = "UNKNOWN"
                        continue
                    _rename_no_replace(staged, original)
                    entry["status"] = "RESTORED"
                except BaseException as rollback_exc:
                    rollback_errors.append(f"{entry['original_path']}: {rollback_exc}")
                    entry["status"] = "UNKNOWN"
                save_manifest(manifest, records)
            manifest["state"] = "PARTIAL" if rollback_errors else "ROLLED_BACK"
            if rollback_errors:
                manifest["rollback_errors"] = rollback_errors
            manifest["staged_logical_bytes"] = sum(entry["logical_bytes"] for entry in manifest["candidates"] if entry["status"] == "STAGED")
            save_manifest(manifest, records)
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
        else:
            manifest["state"] = "STAGED"
            save_manifest(manifest, records)
        return manifest


def _safe_staged_path(
    root: Path,
    relative: str,
    *,
    expected_review_identity: dict[str, int] | None = None,
    expected_run_identity: dict[str, int] | None = None,
) -> Path:
    relative = _validate_relative(relative, "staged path")
    current = root
    parts = Path(relative).parts
    for index, part in enumerate(parts):
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        else:
            if stat.S_ISLNK(info.st_mode) or is_reparse_point(info):
                raise ApplyRefused(f"A staged path contains a link or reparse point: {relative}")
            if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
                raise ApplyRefused(f"A staged path has a non-directory parent: {relative}")
            if int(info.st_dev) != int(root.lstat().st_dev):
                raise ApplyRefused(f"A staged path crosses a filesystem boundary: {relative}")
            if index == 0 and expected_review_identity is not None and _directory_identity(current) != expected_review_identity:
                raise ApplyRefused("The Hibernator review folder identity changed during staging.")
            if index == 1 and expected_run_identity is not None and _directory_identity(current) != expected_run_identity:
                raise ApplyRefused("The Hibernator run folder identity changed during staging.")
    return root.joinpath(*Path(relative).parts)


def _ensure_staged_parent(
    root: Path,
    relative: str,
    expected_review_identity: dict[str, int],
    expected_run_identity: dict[str, int],
) -> Path:
    """Create candidate parents one component at a time without following links."""
    relative = _validate_relative(relative, "staged path")
    parts = Path(relative).parts
    if len(parts) < 3 or parts[0] != REVIEW_NAME:
        raise InvalidPlan("Staged path does not have a review folder and run identifier.")
    current = root
    root_device = int(root.lstat().st_dev)
    for index, part in enumerate(parts[:-1]):
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if index < 2:
                raise ApplyRefused("The recorded review or run folder disappeared during staging.")
            try:
                current.mkdir(mode=0o700)
            except FileExistsError:
                pass
            info = current.lstat()
            _flush_parent(current)
        except OSError as exc:
            raise ApplyRefused(f"Cannot safely inspect staged parent {current}: {exc}") from exc
        if stat.S_ISLNK(info.st_mode) or is_reparse_point(info) or not stat.S_ISDIR(info.st_mode):
            raise ApplyRefused(f"A staged parent is linked or unsafe: {current}")
        if int(info.st_dev) != root_device:
            raise ApplyRefused(f"A staged parent crosses a filesystem boundary: {current}")
        if index == 0 and _directory_identity(current) != expected_review_identity:
            raise ApplyRefused("The Hibernator review folder identity changed during staging.")
        if index == 1 and _directory_identity(current) != expected_run_identity:
            raise ApplyRefused("The Hibernator run folder identity changed during staging.")
    return current


def verify_transaction(
    manifest_or_path: dict[str, Any] | Path,
    *,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    manifest = _load_manifest_file(manifest_or_path) if isinstance(manifest_or_path, Path) else validate_manifest(manifest_or_path)
    root = canonical_root(manifest["root"])
    observed_root = identity(root)
    root_ok = {key: observed_root[key] for key in ("device", "inode")} == manifest["root_identity"]
    outcomes = []
    for entry in manifest["candidates"]:
        staged = _safe_staged_path(root, entry["staged_path"])
        original = _safe_project_path(root, entry["original_path"], require_parents=False)
        if _entry_exists(staged):
            if not _candidate_entry_type_matches(staged, entry.get("item_type", "directory"), root):
                status, reason = "UNSAFE", "Staged path is no longer the expected safe filesystem entry."
            elif identity(staged) != entry.get("staged_identity", entry["identity"]):
                status, reason = "CHANGED", "Staged identity differs from the journal observation."
            elif tree_fingerprint(staged, progress=progress) != entry["tree_digest"]:
                status, reason = "CHANGED", "Staged content fingerprint differs from the journal observation."
            else:
                status, reason = "STAGED_INTACT", "Identity and content fingerprint match."
        elif _entry_exists(original):
            if _candidate_entry_type_matches(original, entry.get("item_type", "directory"), root) and identity(original) == entry["identity"] and tree_fingerprint(original, progress=progress) == entry["tree_digest"]:
                status, reason = "RESTORED", "Original path is present with the recorded identity and fingerprint."
            else:
                status, reason = "ORIGINAL_COLLISION", "Original path exists but does not match the recorded content."
        else:
            status, reason = "MISSING", "Neither staged nor original content is present; the owner may have manually deleted the staged entry."
        outcomes.append({"path": entry["original_path"], "status": status, "reason": reason, "logical_bytes": entry["logical_bytes"]})
    all_intact = root_ok and all(item["status"] in {"STAGED_INTACT", "RESTORED"} for item in outcomes)
    folder_exists = (root / REVIEW_NAME / manifest["run_id"]).is_dir()
    return {
        "schema_version": TRANSACTION_SCHEMA,
        "report_type": "transaction_verification",
        "run_id": manifest["run_id"],
        "state": manifest["state"] if all_intact else "NEEDS_REVIEW",
        "root_identity_matches": root_ok,
        "review_folder_exists": folder_exists,
        "candidates": outcomes,
        "staged_logical_bytes": sum(item["logical_bytes"] for item in outcomes if item["status"] == "STAGED_INTACT"),
        "reclaimed_bytes": 0,
        "manifest_path": str(manifest_path(root, manifest["run_id"])),
        "recovery_guidance": manifest["recovery_guidance"],
    }


def transaction_status(root_value: str | Path) -> dict[str, Any]:
    root = canonical_root(root_value)
    directory = transaction_directory(root, create=False)
    transactions = []
    if not directory.is_dir():
        return {"schema_version": TRANSACTION_SCHEMA, "project": str(root), "transactions": [], "reclaimed_bytes": 0}
    for path in sorted(directory.glob("transaction-*.json"), key=lambda item: item.name):
        try:
            manifest = _load_manifest_file(path, root)
            run_folder = root / REVIEW_NAME / manifest["run_id"]
            candidates = []
            staged_bytes = 0
            needs_review = False
            for item in manifest["candidates"]:
                staged = _safe_staged_path(root, item["staged_path"])
                original = _safe_project_path(root, item["original_path"], require_parents=False)
                if _entry_exists(staged):
                    if _candidate_entry_type_matches(staged, item.get("item_type", "directory"), root) and identity(staged) == item.get("staged_identity", item["identity"]):
                        candidate_state = "STAGED"
                        staged_bytes += item["logical_bytes"]
                    else:
                        candidate_state = "CHANGED"
                        needs_review = True
                elif _entry_exists(original) and _candidate_entry_type_matches(original, item.get("item_type", "directory"), root) and identity(original) == item["identity"]:
                    candidate_state = "RESTORED"
                else:
                    candidate_state = "MISSING"
                    needs_review = True
                candidates.append({"path": item["original_path"], "status": candidate_state, "logical_bytes": item["logical_bytes"]})
            transactions.append({
                "run_id": manifest["run_id"],
                "state": "NEEDS_REVIEW" if needs_review else manifest["state"],
                "created_at": manifest["created_at"],
                "manifest_path": str(path),
                "review_path": manifest.get("run_path", str(root / REVIEW_NAME / manifest["run_id"])),
                "review_folder_exists": is_directory_nofollow(run_folder),
                "staged_logical_bytes": staged_bytes,
                "reclaimed_bytes": 0,
                "candidates": candidates,
            })
        except (OSError, InvalidPlan, ApplyRefused) as exc:
            transactions.append({"manifest_path": str(path), "state": "INVALID_RECORD", "error": str(exc), "reclaimed_bytes": 0})
    return {"schema_version": TRANSACTION_SCHEMA, "project": str(root), "transactions": transactions, "reclaimed_bytes": 0}


def undo_transaction(path: Path, *, progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    manifest = _load_manifest_file(path)
    root = canonical_root(manifest["root"])
    root_observation = identity(root)
    if {key: root_observation[key] for key in ("device", "inode")} != manifest["root_identity"]:
        raise ApplyRefused("Project root identity changed; refusing to restore into a different directory.")
    with _project_lock(root):
        manifest = _load_manifest_file(path, root)
        if manifest["state"] in {"UNDONE", "ROLLED_BACK"}:
            return verify_transaction(manifest, progress=progress)
        review_root = root / REVIEW_NAME
        if not is_directory_nofollow(review_root) or _directory_identity(review_root) != manifest.get("review_root_identity"):
            raise ApplyRefused("Review folder identity changed; no files were restored.")

        planned = []
        missing = []
        for entry in manifest["candidates"]:
            if progress:
                progress(f"Checking staged entry before undo: {entry['original_path']}")
            if entry["status"] in {"PENDING", "RESTORED"}:
                continue
            original = _safe_project_path(root, entry["original_path"], require_parents=False)
            staged = _safe_staged_path(root, entry["staged_path"])
            if _entry_exists(original):
                if _candidate_entry_type_matches(original, entry.get("item_type", "directory"), root) and identity(original) == entry["identity"] and tree_fingerprint(original, progress=progress) == entry["tree_digest"]:
                    entry["status"] = "RESTORED"
                    continue
                raise ApplyRefused(f"Undo collision at {entry['original_path']}; no staged files were restored.")
            if not _entry_exists(staged):
                entry["status"] = "MISSING"
                missing.append(entry["original_path"])
                continue
            if not _candidate_entry_type_matches(staged, entry.get("item_type", "directory"), root) or identity(staged) != entry.get("staged_identity", entry["identity"]):
                raise ApplyRefused(f"Staged path identity changed at {entry['staged_path']}; no files were restored.")
            if tree_fingerprint(staged, progress=progress) != entry["tree_digest"]:
                raise ApplyRefused(f"Staged content changed at {entry['staged_path']}; no files were restored.")
            planned.append((entry, staged, original))

        records = path.parent
        def refresh_staged_bytes() -> None:
            manifest["staged_logical_bytes"] = sum(
                entry["logical_bytes"]
                for entry in manifest["candidates"]
                if entry["status"] == "STAGED"
            )

        refresh_staged_bytes()
        manifest["state"] = "UNDOING"
        save_manifest(manifest, records)
        restored = []
        for entry, staged, original in planned:
            if progress:
                progress(f"Restoring candidate: {entry['original_path']}")
            original = _ensure_project_parents(root, entry["original_path"])
            if _entry_exists(original):
                entry["status"] = "COLLISION"
                manifest["state"] = "PARTIAL_UNDO"
                refresh_staged_bytes()
                save_manifest(manifest, records)
                raise ApplyRefused(f"Undo collision appeared at {entry['original_path']}; remaining staged files were left in place.")
            entry["status"] = "RESTORING"
            save_manifest(manifest, records)
            try:
                _rename_no_replace(staged, original)
                if not _candidate_entry_type_matches(original, entry.get("item_type", "directory"), root) or identity(original) != entry["identity"] or tree_fingerprint(original, progress=progress) != entry["tree_digest"]:
                    entry["status"] = "UNKNOWN"
                    manifest["state"] = "PARTIAL_UNDO"
                    refresh_staged_bytes()
                    save_manifest(manifest, records)
                    raise ApplyRefused(f"Restored content failed verification at {entry['original_path']}.")
                entry["status"] = "RESTORED"
                restored.append(entry["original_path"])
                refresh_staged_bytes()
                save_manifest(manifest, records)
            except OSError:
                entry["status"] = "UNKNOWN"
                manifest["state"] = "PARTIAL_UNDO"
                refresh_staged_bytes()
                save_manifest(manifest, records)
                raise
        manifest["state"] = "PARTIAL_UNDO" if missing else "UNDONE"
        if missing:
            manifest["missing_after_manual_deletion"] = missing
        refresh_staged_bytes()
        save_manifest(manifest, records)
        result = verify_transaction(manifest, progress=progress)
        result["restored_paths"] = restored
        if missing:
            result["warning"] = "Some staged entries are missing and cannot be reconstructed by undo; see restore --dry-run for dependency guidance."
        return result
