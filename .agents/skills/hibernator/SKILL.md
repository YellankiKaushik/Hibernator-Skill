---
name: hibernator
description: Inspect one local software project, explain verified regenerable artifacts, and prepare a reversible staging plan for owner-approved manual cleanup.
---

# Hibernator

Use the installed Hibernator CLI as the only source of filesystem classifications and candidate paths. AI reasoning may explain project context but never overrides a failed deterministic check. Do not read, quote, or send secret contents.

## Starting from GitHub or a missing installation

- A GitHub link supplies instructions. It does not install the Skill or CLI or grant access to local files. If Skill discovery fails, read this file directly from GitHub or install the canonical Skill using the [installation guide](https://github.com/YellankiKaushik/Hibernator-Skill/blob/main/docs/INSTALLATION.md).
- If the CLI is missing or doctor cannot identify the intended installation, stop and point the owner to the installation guide. If local terminal access is unavailable, give the owner the CLI instructions to run locally.
- If the workspace is a synced mirror, a non-Git folder, or a subdirectory rather than the selected Git root, stop and ask for the exact local Git root. Never substitute a different checkout. If local scan or plan fails, report the error and stop before staging.

## Workflow

1. Confirm the exact local project root with the owner. Do not choose a broader parent or a different project. Never use the Hibernator development checkout as the target. Scanning and planning are read-only with respect to the selected project.
2. Use the installed CLI command if it resolves. Otherwise use the exact executable path configured by the owner (on Windows, a dedicated install commonly uses `%LOCALAPPDATA%\Programs\Hibernator\Scripts\hibernator.exe`). Do not fall back to an arbitrary checkout or an unrelated Python environment. Run `doctor --format json` and confirm the executable/package location, then run `scan --project "<root>" --format json` followed by `plan --project "<root>" --format json --output "<private-plan-path>"`. The staging plan path must be outside the project. `retire` creates a separate read-only retirement report and is not a staging plan.
3. Read the structured plan. Explain each `KEEP`, `REGENERABLE`, `REVIEW`, and `BLOCKED` result using the CLI's reasons. Surface every warning, especially that lockfile metadata cannot prove installed dependency files were not locally modified. Python bytecode candidates are individual `.pyc` files with recorded adjacent-source evidence; that evidence does not prove the source itself is unmodified. Never treat a mixed `__pycache__` directory as a candidate or infer that its other entries are disposable. Unknown or uncertain content stays out of staging.
4. If no candidate remains, stop. Otherwise show the exact root, complete candidate path list, estimated logical bytes, and full plan digest. Explain that staging moves files for review and reclaims zero disk space.
5. Ask the owner whether they want this exact list staged. Do not infer approval from general intent or approve on their behalf. If the owner declines or changes any path, create a fresh plan; a subset must have its own new digest.
6. After the owner approves the list, run `<installed-hibernator> stage --plan "<private-plan-path>"` only when the CLI can present its prompt in a direct, owner-operated interactive terminal. The owner must type the prompt themselves. They do so by entering `STAGE <full-plan-digest>`. Chat approval, an agent's tool permission, or AI reasoning is not a substitute. If the owner cannot type the phrase directly, stop and give them the exact command to run locally.
7. Report the `HIBERNATOR_REVIEW/<run-id>` folder and private manifest path. Explain that original relative paths are preserved and `hibernator undo --report "<manifest-path>"` restores files if the original locations are still free. Mention that Git may show the folder as untracked or hide descendants under existing ignore rules; never edit `.gitignore` to expose it.
8. The owner can inspect the run folder and manually delete it in their file manager if satisfied. Hibernator and the agent never delete it. Staging itself reclaims no bytes.
9. `hibernator verify --report "<manifest-path>"` checks staged identities and content. If the owner manually deletes the staged folder, the private recovery record remains; `hibernator restore --project "<root>" --dry-run` gives dependency reconstruction guidance from preserved manifests and lockfiles. Do not run installers.
10. Stop after reporting the result. Reinstalling dependencies cannot recreate unique local edits, secrets, databases, uploads, private downloads, or other data that has no preserved source.

## Invocation examples

- “Use Hibernator on this project.”
- “Hibernate this codebase and show what could be staged for manual cleanup.”
- “Analyze this project and estimate the logical bytes in verified candidates.”
- “Undo the last Hibernator staging operation.”

Do not invent deletion commands, invoke `apply`, edit project configuration, or stage any path absent from the owner's approved plan.
