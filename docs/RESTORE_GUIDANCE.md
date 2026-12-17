# Recovery guidance

`hibernator restore --project PATH --dry-run` scans supported manifests and lockfiles and prints dependency reconstruction suggestions. It does not access the network, execute package managers, create virtual environments, or modify the project. It skips `HIBERNATOR_REVIEW` and other generated/vendor directories while looking for manifests.

## Before the owner manually deletes a staged run

Run `hibernator undo --report PRIVATE_TRANSACTION_MANIFEST`. Undo restores staged paths to their original relative locations only when those locations are free and the recorded staged identity/fingerprint matches. It never overwrites. If an original path now exists with different content, undo stops and leaves staged content in place for review.

Use `hibernator verify --report PRIVATE_TRANSACTION_MANIFEST` to compare the staged entries with the saved journal. The manifest is stored outside the project and review folder. It includes each candidate's classification, reason, logical size, identity, integrity fingerprint and restore hint.

Multi-candidate undo is journaled but not atomic. An interruption can leave some paths restored and others staged; inspect `hibernator status --project PATH`, then verify or retry undo after resolving any collisions.

## After manual deletion

The private recovery record survives deletion of `HIBERNATOR_REVIEW/<run-id>`. `verify` reports missing staged entries, and `restore --dry-run` provides dependency suggestions based on manifests and lockfiles still in the project. It cannot restore unique source edits, secrets, databases, uploads, user data, private downloads, credentials, remote services, or custom files stored only in a staged directory. Reinstallation is not a backup.

Hibernator never runs the displayed commands. Before running one yourself, review the working directory, package-manager version, private registry credentials, toolchain, lifecycle scripts and project configuration. Avoid sharing command output that includes private paths.

## Monorepos

- Node projects use their nearest supported lockfile; multiple competing lockfiles are reported as ambiguous.
- Independently locked nested Node projects receive separate working-directory suggestions.
- Python projects receive per-project environment guidance when a supported manifest is found.
- Hibernator does not guess install commands for unsupported or ambiguous layouts.
