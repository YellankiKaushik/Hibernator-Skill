#!/usr/bin/env python3
"""Benchmark Hibernator on disposable synthetic npm projects only."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
import venv
from pathlib import Path
from unittest.mock import patch

# Allow the benchmark to run from a fresh checkout without installing first.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hibernator.plans import make_plan
from hibernator.staging import stage_plan, undo_transaction, verify_transaction
from hibernator.discovery import scan


def timed(operation):
    start = time.perf_counter()
    result = operation()
    return result, time.perf_counter() - start


def filesystem_type(path: Path) -> str:
    system = platform.system()
    if system == "Windows":
        from ctypes import wintypes

        name = ctypes.create_unicode_buffer(261)
        root = str(path.anchor or path)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            root, None, 0, None, None, None, name, len(name)
        )
        return name.value if ok else "unknown"
    if system == "Darwin":
        command = ["stat", "-f", "%T", str(path)]
    else:
        command = ["stat", "-f", "-c", "%T", str(path)]
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        return result.stdout.strip() or "unknown"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def peak_rss_bytes() -> tuple[int | None, str]:
    if platform.system() == "Windows":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel32 = ctypes.WinDLL("Kernel32.dll", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL("Psapi.dll", use_last_error=True)
        get_memory_info = psapi.GetProcessMemoryInfo
        get_memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        get_memory_info.restype = wintypes.BOOL
        ok = get_memory_info(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return (int(counters.PeakWorkingSetSize), "peak working set") if ok else (None, "unavailable")
    try:
        import resource

        maximum = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if platform.system() != "Darwin":
            maximum *= 1024
        return maximum, "peak resident set"
    except (ImportError, OSError, ValueError):
        return None, "unavailable"


def git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.DEVNULL)


def create_project(
    root: Path,
    file_count: int,
    payload_bytes: int,
    *,
    layout: str = "npm",
    tree_depth: int = 0,
    large_file_bytes: int = 0,
    progress=None,
) -> int:
    root.mkdir()
    git("init", "-q", cwd=root)
    git("config", "user.name", "Hibernator benchmark", cwd=root)
    git("config", "user.email", "benchmark@example.invalid", cwd=root)
    git("config", "maintenance.auto", "false", cwd=root)
    git("config", "gc.auto", "0", cwd=root)
    package = {
        "name": "hibernator-benchmark",
        "version": "1.0.0",
        "dependencies": {"bench-pkg": "1.0.0"},
    }
    lock = {
        "name": package["name"],
        "lockfileVersion": 3,
        "packages": {
            "": {"name": package["name"], "dependencies": {"bench-pkg": "1.0.0"}},
            "node_modules/bench-pkg": {"name": "bench-pkg", "version": "1.0.0"},
        },
    }
    package_root_dir = root
    if layout == "monorepo":
        package_root_dir = root / "apps" / "web"
        package_root_dir.mkdir(parents=True)
    (package_root_dir / "package.json").write_text(json.dumps(package), encoding="utf-8")
    (package_root_dir / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "app.js").write_text("export const synthetic = true;\n", encoding="utf-8")
    git("add", "src/app.js", cwd=root)
    git("add", str((package_root_dir / "package.json").relative_to(root)), str((package_root_dir / "package-lock.json").relative_to(root)), cwd=root)
    git("commit", "-qm", "synthetic benchmark fixture", cwd=root)

    package_root = package_root_dir / "node_modules" / "bench-pkg"
    payload_root = package_root / "payload"
    for index in range(tree_depth):
        payload_root = payload_root / f"deep-{index:02d}"
    payload_root.mkdir(parents=True)
    (package_root / "package.json").write_text(
        '{"name":"bench-pkg","version":"1.0.0"}\n', encoding="utf-8"
    )
    payload = b"x" * payload_bytes
    for index in range(file_count):
        (payload_root / f"file-{index:07d}.js").write_bytes(payload)
        if progress and (index + 1) % 10_000 == 0:
            progress(f"Generated {index + 1:,}/{file_count:,} synthetic dependency files.")
    if large_file_bytes:
        (payload_root / "large-artifact.js").write_bytes(b"x" * large_file_bytes)
    candidate_bytes = file_count * payload_bytes + large_file_bytes + (package_root / "package.json").stat().st_size
    if layout == "mixed":
        (root / "requirements.txt").write_text("# synthetic benchmark environment\n", encoding="utf-8")
        git("add", "requirements.txt", cwd=root)
        git("commit", "-qm", "synthetic Python project marker", cwd=root)
        venv.EnvBuilder(with_pip=True, symlinks=False).create(root / ".venv")
    return candidate_bytes


def run_trial(
    file_count: int,
    payload_bytes: int,
    state: Path,
    *,
    layout: str,
    tree_depth: int,
    large_file_bytes: int,
    scan_only: bool,
    progress,
) -> dict:
    with tempfile.TemporaryDirectory(prefix="hibernator-synthetic-bench-") as temporary:
        root = Path(temporary) / "project"
        candidate_bytes = create_project(root, file_count, payload_bytes, layout=layout, tree_depth=tree_depth, large_file_bytes=large_file_bytes, progress=progress)
        report, scan_seconds = timed(lambda: scan(root, progress=progress))
        if scan_only:
            candidates = [item for item in report.items if item.decision == "REGENERABLE"]
            if not candidates:
                raise RuntimeError("Synthetic fixture did not produce a verified candidate")
            return {
                "layout": layout,
                "file_count": file_count,
                "payload_bytes_per_file": payload_bytes,
                "tree_depth": tree_depth,
                "large_file_bytes": large_file_bytes,
                "candidate_count": len(candidates),
                "candidate_paths": [item.path for item in candidates],
                "candidate_logical_bytes": sum(item.logical_bytes for item in candidates),
                "scan_seconds": round(scan_seconds, 4),
            }
        plan, plan_seconds = timed(lambda: make_plan(root, progress=progress))
        if not plan["candidates"] or any(item["decision"] != "REGENERABLE" for item in plan["candidates"]):
            raise RuntimeError("Synthetic fixture did not produce verified candidates")
        recovery_root = state / f"trial-{time.time_ns()}"
        with patch("hibernator.staging.report_directory", return_value=recovery_root / "reports"):
            manifest, stage_seconds = timed(lambda: stage_plan(plan, approved_digest=plan["digest"], progress=progress))
            verification, verify_seconds = timed(lambda: verify_transaction(Path(manifest["manifest_path"]), progress=progress))
            undo, undo_seconds = timed(lambda: undo_transaction(Path(manifest["manifest_path"]), progress=progress))
        if verification["state"] != "STAGED" or undo["state"] != "UNDONE":
            raise RuntimeError("Synthetic stage/verify/undo lifecycle did not complete cleanly")
        return {
            "layout": layout,
            "file_count": file_count,
            "payload_bytes_per_file": payload_bytes,
            "tree_depth": tree_depth,
            "large_file_bytes": large_file_bytes,
            "candidate_logical_bytes": sum(item["logical_bytes"] for item in plan["candidates"]),
            "scan_seconds": round(scan_seconds, 4),
            "plan_seconds": round(plan_seconds, 4),
            "stage_seconds": round(stage_seconds, 4),
            "verify_seconds": round(verify_seconds, 4),
            "undo_seconds": round(undo_seconds, 4),
            "reclaimed_bytes": manifest["reclaimed_bytes"],
            "recovery_state": undo["state"],
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=10_000)
    parser.add_argument("--payload-bytes", type=int, default=128)
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--layout", choices=("npm", "mixed", "monorepo"), default="npm")
    parser.add_argument("--tree-depth", type=int, default=0, help="Nest npm payload files beneath this many directories")
    parser.add_argument("--large-file-bytes", type=int, default=0, help="Add one large synthetic .js artifact file")
    parser.add_argument("--scan-only", action="store_true", help="Measure discovery/classification without planning, staging, or undo")
    args = parser.parse_args()
    def progress(message: str) -> None:
        print(f"[hibernator-benchmark] {message}", file=sys.stderr, flush=True)

    if (
        args.files < 1 or args.files > 100_000 or args.payload_bytes < 0
        or args.trials < 1 or args.tree_depth < 0 or args.tree_depth > 32
        or args.large_file_bytes < 0 or args.large_file_bytes > 256 * 1024 * 1024
        or args.files * args.payload_bytes + args.large_file_bytes > 512 * 1024 * 1024
    ):
        parser.error("Bounded limits: 1–100,000 files, depth 0–32, large file <=256 MiB, total payload <=512 MiB; payload and trials must be valid.")
    with tempfile.TemporaryDirectory(prefix="hibernator-benchmark-state-") as state_dir:
        state = Path(state_dir)
        trials = [run_trial(args.files, args.payload_bytes, state, layout=args.layout, tree_depth=args.tree_depth, large_file_bytes=args.large_file_bytes, scan_only=args.scan_only, progress=progress) for _ in range(args.trials)]
    peak_bytes, peak_label = peak_rss_bytes()
    report = {
        "benchmark": "synthetic project generated under a temporary directory; no project code is executed",
        "os": platform.platform(),
        "filesystem": filesystem_type(Path(tempfile.gettempdir())),
        "python": sys.version.split()[0],
        "git": subprocess.run(["git", "--version"], check=True, capture_output=True, text=True).stdout.strip(),
        "trial_count": args.trials,
        "peak_memory_bytes": peak_bytes,
        "peak_memory_measure": peak_label,
        "trials": trials,
        "staging_reclaims_storage": False,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
