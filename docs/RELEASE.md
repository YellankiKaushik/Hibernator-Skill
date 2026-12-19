# Release checklist

The local `0.3.0a1` preview candidate adds reversible file-level Python bytecode staging to the prior exact-plan workflow. It has no GitHub tag, GitHub Release, or PyPI publication. Production deletion remains disabled. The owner's disposable synthetic stage/undo acceptance is reported complete; a fresh Codex Desktop invocation, cross-platform CI for this revision, and independent filesystem-security review remain unverified or incomplete.

## Before considering a release

- [x] Run the complete local automated suite and packaging smoke on the `0.3.0a1` source; record actual counts and skipped tests in `docs/TESTING.md`.
- [x] Build and install a sanitized wheel from this exact source into a new isolated environment; compare installed module and Skill hashes.
- [ ] Verify a fresh Codex Desktop session discovers the current user Skill and invokes the isolated CLI. Previous Codex CLI attempts were blocked by the Windows app runtime provisioning service before CLI commands ran.
- [x] Record the owner's direct PowerShell approval, stage, verify, undo, and post-undo verification on a disposable synthetic project. See `docs/TESTING.md`; the fixture was not altered during this follow-up.
- [ ] Run the full Windows, Linux, and macOS matrix on the exact pushed preview branch. Historical run 50134508218 validates only its recorded commit.
- Record relevant skips as unverified, especially Windows junction/reparse behavior.
- Obtain independent filesystem-security review for the exact supported threat model; this remains open.
- [ ] If desired later, separately conduct a carefully chosen personal-project evaluation; synthetic acceptance is not evidence for personal-project behavior.
- [x] Confirm the README, Skill, CLI, dependency support matrix, safety model, recovery guide, and changelog match the measured behavior.
- Historical C-01 through C-08 publication and merge are recorded in the prior release evidence; no GitHub operation was performed for this local follow-up.

This local preview branch has not run in GitHub Actions. The earlier 18/18 CI run validates the previously committed baseline only. Production deletion remains disabled; the preview changes do not enable it. A successful local preview validation does not substitute for the post-push Actions matrix or independent filesystem review.

Permanent deletion remains unavailable, regardless of release status. The owner alone decides and performs final deletion.
