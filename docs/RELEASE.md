# Release checklist

The local `0.3.0a1` preview candidate adds reversible file-level Python bytecode staging to the prior exact-plan workflow. It has no GitHub tag, GitHub Release, or PyPI publication. Production deletion remains disabled. The owner's disposable synthetic stage/undo acceptance is reported complete; the preview implementation commit passed 18/18 cross-platform jobs in [GitHub Actions run #45](https://github.com/YellankiKaushik/Hibernator-Skill/actions/runs/50519496551). Fresh Codex Desktop invocation and independent filesystem-security review remain incomplete.

## Before considering a release

- [x] Run the complete local automated suite and packaging smoke on the `0.3.0a1` source; record actual counts and skipped tests in `docs/TESTING.md`.
- [x] Build and install a sanitized wheel from this exact source into a new isolated environment; compare installed module and Skill hashes.
- [ ] Verify a fresh Codex Desktop session discovers the current user Skill and invokes the isolated CLI. Previous Codex CLI attempts were blocked by the Windows app runtime provisioning service before CLI commands ran.
- [x] Record the owner's direct PowerShell approval, stage, verify, undo, and post-undo verification on a disposable synthetic project. See `docs/TESTING.md`; the fixture was not altered during this follow-up.
- [x] Run the full Windows, Linux, and macOS matrix on the preview implementation commit; [run #45](https://github.com/YellankiKaushik/Hibernator-Skill/actions/runs/50519496551) passed 18/18 jobs. This run is tied to commit `e532166`; later documentation-only commits do not change the tested implementation.
- Record relevant skips as unverified, especially Windows junction/reparse behavior.
- Obtain independent filesystem-security review for the exact supported threat model; this remains open.
- [ ] If desired later, separately conduct a carefully chosen personal-project evaluation; synthetic acceptance is not evidence for personal-project behavior.
- [x] Confirm the README, Skill, CLI, dependency support matrix, safety model, recovery guide, and changelog match the measured behavior.
- Historical C-01 through C-08 publication and merge are recorded in the prior release evidence; no GitHub operation was performed for this local follow-up.

The preview implementation commit passed the push-triggered Actions matrix; the linked workflow validates that exact source revision. A documentation-only follow-up records the run. Production deletion remains disabled; the preview changes do not enable it. A successful CI run does not substitute for a fresh Codex Desktop test or independent filesystem review.

Permanent deletion remains unavailable, regardless of release status. The owner alone decides and performs final deletion.
