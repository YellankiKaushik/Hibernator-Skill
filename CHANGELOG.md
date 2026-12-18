# Changelog

Changes for each unreleased version are recorded here. No GitHub Release, tag, or PyPI publication has been created.

## Unreleased — 0.2.0

- Replaced the preview-only retirement flow with exact-plan, owner-approved staging into `HIBERNATOR_REVIEW/<run-id>`, using same-volume no-overwrite moves and preserving relative paths.
- Added private durable transaction records, candidate verification, transaction status, undo with collision refusal, rollback journaling, and recovery guidance that remains after manual review-folder deletion.
- Kept permanent deletion unavailable in the production CLI and removed the old deletion prototype from the installed package; deletion-only regression helpers now live under `tests/`.
- Excluded review folders from future inventory and restore discovery, and refused staging plans produced from incomplete scans.
- Tightened npm lockfile v2/v3 installed package metadata checks and surfaced local modification limits for npm and Python environments.
- Added synthetic staging and recovery tests, wheel/CLI/skill packaging checks in CI, portable Agent Skill setup guidance, and a synthetic 10,000-file benchmark.
- Updated safety, architecture, CLI, recovery, dependency, installation, host-integration, and owner acceptance documentation.
- Fresh local Windows validation: 111 tests ran, 102 passed and 9 skipped (8 link/junction privilege skips and one POSIX-only fsync test). Wheel install, external-directory CLI startup, and packaged Skill checks passed. Synthetic scan-only benchmarks covered 50,000 and 100,000 files; a 10,000-file lifecycle staged and undid 40,960,040 logical bytes with zero reclaimed bytes. See `benchmarks/RESULTS.md` for timings and memory measurements. A disposable full lifecycle demo preserved protected hashes and Git state and retained its private recovery record after the test-only manual-deletion simulation.
- A separate live Codex Skill session completed the staging acceptance workflow on a disposable synthetic Git project: six candidates totaling 23,427,237 logical bytes were staged, verified, and restored. Hashes for 11 tracked files and 6 protected local files matched; Git HEAD, index, staged diff, and status matched; review-folder exclusion and non-mutating recovery guidance passed. Staging reclaimed zero bytes. No files were automatically deleted.
- Final local publication validation on 2026-12-18 ran 145 tests on Windows/Python 3.13.14: 132 passed and 13 skipped. Python compilation and fresh wheel installation/smoke checks passed, including safe refusal when staging approval input ends. The publication CI run passed all 18 jobs across Windows, Ubuntu, and macOS 15 Intel with Python 3.10–3.14; details and runner limitations are in `docs/RELEASE_GATE_MATRIX.md`.
- No personal project was staged; personal-project acceptance and other agent-host runtime tests remain pending. No GitHub Release, tag, or PyPI publication has been created.

- Documented starting from a GitHub link and how to proceed when the Skill, CLI, local Git root, or terminal access is unavailable.

## Historical — 0.1.0

- Consolidated C-01 through C-08 development into the existing implementation, preserving its commit history.
- Fixed nested cache matching and added realistic Node dependency-tree and Python editable-install classification coverage. Node package `data/` and unknown contents remain protected or for review unless safe regeneration is established.
- Hardened scan and restore-preview traversal around symlinks/reparse points, nested Git repositories, and filesystem-device boundaries; added outside-sentinel fixtures and monorepo restore guidance.
- Documented separate Agent Skill and Python CLI installation. Recorded actual Codex session testing and kept Gemini CLI and Antigravity invocation labeled unverified.
- Added an unwired POSIX descriptor-relative cleanup prototype restricted to registered synthetic test fixtures. Production deletion remains disabled.
- Made POSIX cleanup report replacement flush its parent directory and documented filesystem/security limitations.
- Updated the README, CLI/agent/release guidance, package license metadata, and hands-on preview test guide.
- Added the standard MIT License, copyright 2026 YellankiKaushik, as selected by the repository owner.
- Latest feature-branch validation passed 18/18 Windows/Ubuntu/macOS × Python 3.10–3.14 Actions jobs, including wheel install and CLI/skill package smoke checks. See the release matrix for test counts and unverified skips; final `main` CI will be recorded after consolidation.
- No production cleanup, GitHub Release, tag, or PyPI publication was performed.
