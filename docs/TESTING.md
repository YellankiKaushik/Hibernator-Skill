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

The workflow builds and installs the wheel in a fresh environment, starts the installed console command, verifies the packaged Agent Skill, and checks file-level bytecode classification and mixed-cache preservation through the installed CLI. Review actual command results; a built wheel is not a publish authorization.

## Staging and undo coverage

The synthetic suite covers exact-plan approval, stale candidates, no-overwrite moves, preserved relative paths, a pre-existing unowned review folder, repeated scans excluding `HIBERNATOR_REVIEW`, transaction manifests outside the project, verify after staging, collision refusal during undo, manual-deletion recovery reporting, and a forced multi-candidate move failure with safe rollback.

V3 regressions also cover Git commands launched with the validated project root as `cwd` and no `-C`; distinct machine-readable missing-executable, timeout, ownership, and permission diagnostics with path redaction; two individually planned `.pyc` files in a mixed `__pycache__` with protected `requirements.txt`; optimization-tagged cache names; tracked, malformed, unmatched-source, and hard-linked bytecode; source changes after planning; file-level stage/verify/undo; and refusal to overwrite an original-path collision. The mixed-cache test hashes protected source/configuration/text files and compares Git status before staging and after undo.

Existing fixtures also cover tracked and staged changes, unknown files, secrets, databases, uploads, nested Git repositories, hard links, symlinks, mocked reparse points and filesystem boundaries, junction substitutions, candidate content changes, restore guidance and monorepo selection. npm v2/v3 installed package metadata mismatch is separately blocked in synthetic fixtures.

Test scenarios should preserve hashes of tracked files, manifests, secrets, local data, Git metadata and outside sentinels before and after operations. Permission-denied and true cross-device cases depend on host privileges; injected failures supplement but do not replace platform tests.

## Platform evidence limits

The CI matrix covers Windows, Ubuntu and macOS with Python 3.10–3.14. The revised staging/undo code must pass that matrix before claiming cross-platform validation. A local Windows run does not validate Windows junction creation, all reparse tags, ACLs, locked files, network filesystems, or race conditions. Tests skipped for missing symlink/junction privilege are unverified, not passes. Linux no-overwrite rename uses `renameat2(RENAME_NOREPLACE)`; macOS uses `renamex_np(RENAME_EXCL)`; unsupported runtimes refuse staging. Windows uses `os.rename`, which fails if a destination exists.

The transaction journal fsyncs files and parent directories on POSIX. Windows file flush, ACL inheritance, and power-loss durability are governed by platform behavior and are not claimed equivalent. No independent filesystem security review has been performed for this revision.

## Local validation record

The earlier local publication check on Windows/Python 3.13.14 ran 145 tests: 132 passed and 13 skipped. After the V3 working-tree changes, the complete `python -m unittest discover -v` suite ran 159 tests on Python 3.13.14: 146 passed and 13 skipped. The same 159-test unittest suite passed on Python 3.11 and 3.14, with 13 skipped and zero failures on each. Pytest 9.1.1 on Python 3.13.14 reported 148 passed, 13 skipped, and 43 passing unittest subtests in 133.12 seconds. `python -m compileall -q src tests` passed with warnings treated as errors. The Windows batch-fixture literal was corrected before the final run. The 13 skips are listed below and remain unverified. A fresh wheel (`hibernator_skill-0.2.0-py3-none-any.whl`, SHA-256 `d7e133f25772efdcbc43aa4e5759e71b8ca082869ced4541f460922cebaf08b8`) was built from a sanitized temporary snapshot, installed into an isolated temporary virtual environment, and exercised through its module and console entry points. CLI help, the packaged Skill, absence of the deletion backend, synthetic mixed-cache scan and plan, and the noninteractive refusal to stage passed. The wheel smoke test also compared the disposable project and outside sentinel before and after read-only commands. Source-checkout CLI help, `doctor`, and `rules list` also passed with `PYTHONPATH=src`. The local V3 changes are uncommitted and have not run in GitHub Actions; historical CI below validates only its recorded committed baseline.

### Current acceptance follow-up — 2026-12-19

- The final serial Windows 11/Python 3.13.14 run of `python -m unittest discover -v` ran **160 tests: 147 passed, 13 skipped, 0 failed** in 369.359 seconds. Ten symlink/junction cases skipped because this account could not create the required links or junctions; three POSIX-only cases (directory fsync, hostile filenames, and fixture-only descriptor-relative cleanup) do not run on Windows. Every skip remains unverified.
- The newly added production CLI `delete`/`purge` absence regression also passed independently on Python 3.11.9 and 3.14.10. The earlier full 159-test suite records for those runtimes do not include this one added regression test.
- The full pytest run passed **149 tests, skipped 13, and passed 45 unittest subtests** in 375.65 seconds. The same platform-specific cases remain skipped and unverified.
- One earlier run with `PYTHONPYCACHEPREFIX` redirected to a temporary path produced a conservative block in the real-venv fixture because its pip bytecode cache was outside the fixture environment. The focused test passed with the normal environment, and the full suite passed after removing the override. No assertion or safety check was changed.
- `python -W error -m compileall -q src tests` passed. Local Markdown link validation passed for all 28 tracked Markdown files; `git diff --check` passed.
- Built the final `hibernator_skill-0.2.0-py3-none-any.whl` from a sanitized 75-file temporary snapshot; SHA-256: `004f2c8b1c994b4f5e82dba3ee63f818a3dcfd8d4aa4c7601370ba4512904003`. Installed it into a new isolated Python 3.13.14 environment without replacing the older installation. `doctor` identified the isolated console script and package path, rule pack `2026.12.2`, Git availability, and permanent deletion as unavailable. All 21 installed Python modules matched the source hashes. The wheel smoke passed through the installed console script and module entry point, checked the packaged Skill, and confirmed no deletion backend was packaged.
- With that environment's `Scripts` directory temporarily prepended to the child process `PATH`, `Get-Command hibernator` resolved to the isolated console script. This proves local path resolution, not that Codex itself invoked it.
- Two fresh ephemeral Codex CLI sessions attempted to read the updated Skill and run the installed CLI. The Windows command runner failed before `doctor` or `scan` with `app runtime provisioning service is unavailable; refusing helper fallback`. An alternate process-capture route required approval that this session cannot grant. No bypass was attempted; current Codex host discovery/invocation is therefore **not verified**. The updated user-level Skill file now matches the repository copy, with the prior file preserved in a uniquely named backup; the desktop host was not reloaded.
- On a disposable synthetic Git project, the isolated CLI classified one real compiled `src/__pycache__/module.cpython-313.pyc` as `REGENERABLE` (261 logical bytes), the exact 44-byte `requirements.txt` as `KEEP`, an orphan `.pyc` as `BLOCKED`, and the mixed cache directory as `REVIEW`. Tracked source and the outside-root sentinel were preserved. The plan was saved outside the project with digest `e6e664f87f0095cb4a8dab4a5e2cc95768d768272724311f1b98058257d27d41`. A closed-input stage attempt returned exit 5 and `APPLY_REFUSED`; hashes for source, both bytecode files, the requirements sentinel, and the outside sentinel were unchanged. At the time of that check, owner approval was still pending; the owner later reported completing the lifecycle, as recorded below.
- The production `apply` command returned exit 5 / `APPLY_UNSUPPORTED`; the CLI still exposes no `delete` or `purge` command. At the time these local checks ran, the working tree had not yet been pushed; the resulting Actions run is recorded below.

### Owner-operated acceptance on a disposable project — 2026-12-19

The owner reports approving the exact saved plan in PowerShell and staging one verified 261-byte `.pyc`. Transaction status became `STAGED`; verification reported the staged candidate intact; `undo` produced `UNDONE`; post-undo verification reported `RESTORED` with matching identity and fingerprint. The protected 44-byte `requirements.txt` remained present, orphan bytecode stayed `BLOCKED`, and no project files were permanently deleted. This is owner-reported evidence; the acceptance fixture was not opened or modified during this follow-up at the owner's request.

The local automated CLI regression independently exercises `PLAN → interactive approval → STAGE → VERIFY while STAGED → UNDO → VERIFY while UNDONE` on a test-owned temporary Git fixture. It asserts the final restored identity and content fingerprint, keeps protected mixed-cache text intact, and leaves orphan bytecode blocked. Automated terminal approval uses a mocked prompt and is not a substitute for owner input.

### Preview candidate revalidation — 2026-12-19

- `python -m unittest discover -v`: **160 run, 147 passed, 13 skipped, 0 failed** on Windows/Python 3.13.14 (157.047 seconds). The full suite includes the updated CLI lifecycle regression.
- `python -m pytest -q -rs`: **149 passed, 13 skipped, 45 unittest subtests passed** (155.36 seconds). Both runners' skips remain unverified: ten Windows symlink/junction cases or subcases could not create links due account privilege limits; three POSIX-only cases cover directory fsync, hostile filenames, and the fixture-only descriptor-relative cleanup prototype.
- `python -W error -m compileall -q src tests`, source `--version`/help, `doctor`, `rules list`, and internal Markdown links (28 tracked Markdown files) passed. `git diff --check` passed after final edits.
- Built `hibernator_skill-0.3.0a1-py3-none-any.whl` from the sanitized snapshot with the final preview and Actions documentation. SHA-256: `6cde3b468337d324f14869315d5f551401c2fde75be51943dfc8a53e48a717a7`. The fresh isolated Python 3.13.14 install reported `Hibernator 0.3.0a1`, rule pack `2026.12.2`, Git available, and permanent deletion unavailable by product policy. All 21 installed Python module files hash-matched `src/hibernator`; the packaged Skill and installed user-level Skill both hash-matched the repository Skill.
- The fresh wheel smoke passed both installed module and console-script entry points, version/metadata agreement, packaged Skill equality, no packaged deletion backend, synthetic mixed-cache scan/plan/report/restore checks, noninteractive stage refusal, and outside-sentinel/project immutability. This environment is isolated and not on PATH by default. The existing default per-user CLI remains version `0.2.0` with rule pack `2026.12.1`; `Get-Command hibernator` does not resolve a command. A fresh Codex session must be explicitly directed to the isolated `0.3.0a1` executable, or the owner must separately configure its invocation.
- The prior local report predates publication of the preview branch. The push-triggered Actions run and its exact skip counts are recorded below. A fresh Codex Desktop session has not yet invoked the current user Skill with the new executable.

### Push-triggered GitHub Actions — run #45

[Run #45](https://github.com/YellankiKaushik/Hibernator-Skill/actions/runs/50519496551) validated implementation commit `e532166baabbff6b208f3fb1a58ca821c9f69749`; GitHub reported **18/18 jobs successful**. The 15 Windows/Ubuntu/macOS 15 Intel × Python 3.10–3.14 unit/package jobs each ran 160 tests and passed. All three adversarial-fixture jobs each ran 140 tests and passed. Every runtime job also built and installed the wheel, exercised the CLI, and checked the packaged Skill.

Platform-specific skips remained in green jobs and are not passes: unit jobs skipped 9 cases on Windows (six junction-related test cases/subcases and three POSIX-only cases) and 10 Windows-only cases on Ubuntu/macOS. The adversarial jobs skipped 8 cases on Windows (six junction-related and two POSIX-only cases) and 10 Windows-specific cases on Ubuntu/macOS. Windows CI did exercise symlink fixtures that were unavailable in the local account; Windows junction cases still skipped. macOS coverage used Intel runners, not Apple silicon. Run #45 validates implementation commit `e532166`; later documentation-only commits do not change that tested source implementation.

The final [publication CI run](https://github.com/YellankiKaushik/Hibernator-Skill/actions/runs/50134508218) passed 18/18 jobs on commit `373b3af`: 15 Windows, Ubuntu, and macOS 15 Intel × Python 3.10–3.14 unit/package jobs and three adversarial-fixture jobs. Each unit/package job built and installed the wheel and verified the CLI and packaged Skill. The earlier `macos-latest` Apple silicon run could not acquire a runner and was canceled; Apple silicon remains unverified by CI. The Windows link/junction skips and other platform-specific limitations below remain unverified.

Staging tests also exercise hard links, mocked reparse points, path collisions, Unicode and spaces, long paths, locked-file outcomes, stale plans, partial failures, rollback, verify, undo, and recovery after manual deletion. Windows link/junction privilege skips and the POSIX-only fsync skip are not passes. Actual Windows ACL-denial and second-volume tests were unavailable; cross-volume behavior was covered with an injected `EXDEV` failure, and no hostile-writer race or power-loss claim is made.

## Separate live Codex Skill acceptance

On 2026-12-17, a separate Codex session discovered and invoked the installed Hibernator Skill and completed the full lifecycle on the owner's disposable synthetic Git project. The installed CLI was version 0.2.0. Six candidates totaling 23,427,237 logical bytes were staged, each verified intact at its preserved relative path, then restored by `undo`. SHA-256 comparisons matched for all 11 tracked files and 6 protected local files. Git HEAD, index hash, staged diff, and status matched the pre-stage baseline. A subsequent scan excluded review-folder contents; the private recovery record remained outside the review folder; `restore --dry-run` produced guidance without running installers. Staging reclaimed zero bytes, no files were automatically deleted, and no personal project was used.

This is synthetic Codex runtime evidence, not personal-project acceptance or evidence for other agent hosts. Codex is the only runtime-tested host. Claude Code, Gemini CLI, Google Antigravity, Cursor, and generic agents remain unverified. The historical cross-platform CI result passed 18/18 jobs for its recorded commit; it does not validate the current uncommitted V3 working tree. The workflow link and Apple silicon limitation are recorded above and in the release gate matrix.

## Benchmarking

Run `python benchmarks/benchmark_synthetic.py --files 10000 --payload-bytes 4096 --trials 1` from the checkout. The script builds a disposable Git npm project, measures scan, plan, stage, verification and undo, and removes only its own temporary fixtures when it exits. It reports OS, filesystem, Python/Git versions, candidate bytes and peak process memory. Keep benchmark outputs in `benchmarks/`; never point the benchmark at a personal project. Staging is a same-volume move and reports zero reclaimed bytes. The recorded one-trial Windows/NTFS runs for 1,000, 10,000, 50,000 and 100,000 files, mixed Node/Python layouts, nested monorepos, and a deep tree are in [benchmarks/RESULTS.md](../benchmarks/RESULTS.md). The 50,000- and 100,000-file trials are scan-only; no full lifecycle or cross-platform benchmark is claimed at those sizes.
