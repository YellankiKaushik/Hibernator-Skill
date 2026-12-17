# Testing and validation

Run all move/undo tests only against generated Git repositories under test-owned temporary directories. Tests must not use this Hibernator repository or any personal project as a staging target.

## Local checks

From the repository root with Python 3.10+ and Git available:

```text
python -m unittest discover -v
python -m compileall -q src tests
python -m hibernator --help
python -m hibernator doctor
python -m hibernator rules list
python -m pip wheel --no-deps --wheel-dir dist .
```

Install the package into the active environment first with `python -m pip install -e .`, or set `PYTHONPATH=src` for the `python -m hibernator` commands.

The workflow builds and installs the wheel in a fresh environment, starts the installed console command, and verifies the packaged Agent Skill. Review actual command results; a built wheel is not a publish authorization.

## Staging and undo coverage

The synthetic suite covers exact-plan approval, stale candidates, no-overwrite moves, preserved relative paths, a pre-existing unowned review folder, repeated scans excluding `HIBERNATOR_REVIEW`, transaction manifests outside the project, verify after staging, collision refusal during undo, manual-deletion recovery reporting, and a forced multi-candidate move failure with safe rollback.

Existing fixtures also cover tracked and staged changes, unknown files, secrets, databases, uploads, nested Git repositories, hard links, symlinks, mocked reparse points and filesystem boundaries, junction substitutions, candidate content changes, restore guidance and monorepo selection. npm v2/v3 installed package metadata mismatch is separately blocked in synthetic fixtures.

Test scenarios should preserve hashes of tracked files, manifests, secrets, local data, Git metadata and outside sentinels before and after operations. Permission-denied and true cross-device cases depend on host privileges; injected failures supplement but do not replace platform tests.

## Platform evidence limits

The CI matrix covers Windows, Ubuntu and macOS with Python 3.10–3.14. The revised staging/undo code must pass that matrix before claiming cross-platform validation. A local Windows run does not validate Windows junction creation, all reparse tags, ACLs, locked files, network filesystems, or race conditions. Tests skipped for missing symlink/junction privilege are unverified, not passes. Linux no-overwrite rename uses `renameat2(RENAME_NOREPLACE)`; macOS uses `renamex_np(RENAME_EXCL)`; unsupported runtimes refuse staging. Windows uses `os.rename`, which fails if a destination exists.

The transaction journal fsyncs files and parent directories on POSIX. Windows file flush, ACL inheritance, and power-loss durability are governed by platform behavior and are not claimed equivalent. No independent filesystem security review has been performed for this revision.

## Local validation record

The final local publication check on Windows/Python 3.13.14 ran `python -m compileall -q src tests` and the complete `python -m unittest discover -q` suite: 145 tests, 132 passed and 13 skipped. A fresh wheel was built, installed into an isolated temporary virtual environment, and exercised through its module and console entry points; its packaged Skill, scan/plan commands, noninteractive stage refusal, status, verification, and read-only legacy retirement behavior passed.

The final [publication CI run](https://github.com/YellankiKaushik/Hibernator-Skill/actions/runs/50134508218) passed 18/18 jobs on commit `373b3af`: 15 Windows, Ubuntu, and macOS 15 Intel × Python 3.10–3.14 unit/package jobs and three adversarial-fixture jobs. Each unit/package job built and installed the wheel and verified the CLI and packaged Skill. The earlier `macos-latest` Apple silicon run could not acquire a runner and was canceled; Apple silicon remains unverified by CI. The Windows link/junction skips and other platform-specific limitations below remain unverified.

Staging tests also exercise hard links, mocked reparse points, path collisions, Unicode and spaces, long paths, locked-file outcomes, stale plans, partial failures, rollback, verify, undo, and recovery after manual deletion. Windows link/junction privilege skips and the POSIX-only fsync skip are not passes. Actual Windows ACL-denial and second-volume tests were unavailable; cross-volume behavior was covered with an injected `EXDEV` failure, and no hostile-writer race or power-loss claim is made.

## Separate live Codex Skill acceptance

On 2026-12-17, a separate Codex session discovered and invoked the installed Hibernator Skill and completed the full lifecycle on the owner's disposable synthetic Git project. The installed CLI was version 0.2.0. Six candidates totaling 23,427,237 logical bytes were staged, each verified intact at its preserved relative path, then restored by `undo`. SHA-256 comparisons matched for all 11 tracked files and 6 protected local files. Git HEAD, index hash, staged diff, and status matched the pre-stage baseline. A subsequent scan excluded review-folder contents; the private recovery record remained outside the review folder; `restore --dry-run` produced guidance without running installers. Staging reclaimed zero bytes, no files were automatically deleted, and no personal project was used.

This is synthetic Codex runtime evidence, not personal-project acceptance or evidence for other agent hosts. Codex is the only runtime-tested host. Claude Code, Gemini CLI, Google Antigravity, Cursor, and generic agents remain unverified. The full revised cross-platform CI result passed 18/18 jobs; the final workflow link and Apple silicon limitation are recorded above and in the release gate matrix.

## Benchmarking

Run `python benchmarks/benchmark_synthetic.py --files 10000 --payload-bytes 4096 --trials 1` from the checkout. The script builds a disposable Git npm project, measures scan, plan, stage, verification and undo, and removes only its own temporary fixtures when it exits. It reports OS, filesystem, Python/Git versions, candidate bytes and peak process memory. Keep benchmark outputs in `benchmarks/`; never point the benchmark at a personal project. Staging is a same-volume move and reports zero reclaimed bytes. The recorded one-trial Windows/NTFS runs for 1,000, 10,000, 50,000 and 100,000 files, mixed Node/Python layouts, nested monorepos, and a deep tree are in [benchmarks/RESULTS.md](../benchmarks/RESULTS.md). The 50,000- and 100,000-file trials are scan-only; no full lifecycle or cross-platform benchmark is claimed at those sizes.
