# Frequently asked questions

## Does Hibernator delete files?

Hibernator can move approved `REGENERABLE` candidates into `HIBERNATOR_REVIEW/<run-id>` so you can inspect them. It never permanently deletes or empties staged files. You can undo before manual deletion; you alone perform any final deletion in your file manager.

## Does staging reclaim disk space?

No. Same-volume moves reclaim zero bytes. Logical file lengths are not physical allocation measurements.

## Does an ignored or generated-looking folder become eligible automatically?

No. Ignore status and names such as `build`, `cache`, `.venv`, or `node_modules` are not enough. Rules require project evidence and preserve candidates containing tracked data, secrets, links, local data, unknown content, or unreadable entries.

## Can Hibernator overwrite an original path during undo?

No. Undo refuses if the original path is occupied. It restores only when the staged identity and fingerprint can be validated. A multi-candidate transaction can be partially restored after interruption; inspect the journal and resolve collisions before retrying.

## What if I manually delete the review folder?

The private transaction manifest remains outside the project and review folder. `verify --report MANIFEST` reports missing staged entries. `restore --dry-run` can suggest dependency reconstruction from preserved manifests and lockfiles. Unique local edits, secrets, databases, uploads, and other unrecorded data cannot be recovered this way.

## Will restore reinstall dependencies?

No. `restore --dry-run` prints suggestions only. Review the working directory, private registry credentials, package-manager versions, and lifecycle scripts before running an installer yourself.

## Does scanning work offline?

Scan, planning, stage revalidation, status, verify, undo, and restore make no network calls. Package installation may need the declared build dependency from a local cache or package index.

## Which coding agents can use the Skill?

The canonical file is `.agents/skills/hibernator/SKILL.md`. Codex, Gemini CLI, and Antigravity document relevant Agent Skills discovery paths; Claude Code documents `.claude/skills/`; Cursor's official release notes document Skills but its current discovery path is unverified. Hibernator has a successful separate-session Codex runtime test on a disposable synthetic project. Gemini CLI, Antigravity, Claude Code, Cursor, and other hosts remain runtime-unverified. See [Agent setup](AGENTS.md) for the documented/tested split.

## Why was staging refused?

Check the exact root, plan fingerprint, and CLI error. Common causes include a stale plan, local changes after planning, an existing unowned `HIBERNATOR_REVIEW` folder, a link/reparse point, a hard link, a nested Git repository, a filesystem boundary, a path collision, or unavailable atomic no-overwrite rename support. Do not bypass a refusal; inspect and create a fresh plan if appropriate.

## Can I run this on a hosted notebook to clean my laptop?

No. A hosted notebook can only access files mounted into that runtime. It cannot reclaim storage from a laptop filesystem it cannot access.
