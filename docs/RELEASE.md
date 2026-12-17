# Release checklist

Version 0.2.0 implements reversible, exact-plan staging and undo. Use current test and release-gate records rather than historical preview-only CI. The live Codex acceptance on a disposable synthetic project passed; first personal-project acceptance remains pending. No GitHub Release, tag, or PyPI package is part of this publication.

## Before considering a release

- [x] Run the final local synthetic fixture suite (145 tests: 132 passed, 13 skipped); record platform-specific skips as unverified.
- [x] Build/install checks, CLI startup, and packaged Skill verification passed in a fresh local wheel environment; see the testing record.
- [x] Complete a separate-session Codex Skill runtime test on a synthetic project, including exact-plan approval, staging, verification, undo, and protected-file comparisons.
- [x] Run the updated Windows, Ubuntu, and macOS 15 Intel × Python 3.10–3.14 GitHub Actions matrix; all 18 jobs passed in [run 50134508218](https://github.com/YellankiKaushik/Hibernator-Skill/actions/runs/50134508218).
- Record relevant skips as unverified, especially Windows junction/reparse behavior.
- Review staging/undo behavior on each intended filesystem and obtain independent review of the exact supported threat model.
- [x] Complete end-to-end owner acceptance on the disposable synthetic project.
- [ ] Complete first personal-project acceptance; do not treat synthetic acceptance as evidence for a personal project.
- Confirm the README, Skill, CLI, dependency support matrix, safety model, recovery guide, and changelog match the measured behavior.
- [x] Owner authorized feature branch publication, pull request, and merge after successful CI.

Permanent deletion remains unavailable, regardless of release status. The owner alone decides and performs final deletion.
