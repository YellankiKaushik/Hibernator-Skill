# CLI reference

Hibernator targets one exact local Git working-tree root. `scan`, `plan`, `retire`, `status`, `verify`, and `restore --dry-run` never move or delete target files. `stage` moves only current, approved candidates into `HIBERNATOR_REVIEW/<run-id>`. `undo` moves staged entries back only when the original paths are free. No production command permanently deletes files.

Use `python -m hibernator` in place of `hibernator` when the console command is not on `PATH`.

## Commands

```text
hibernator doctor [--format text|json]
hibernator scan --project PATH [--save-report] [--show-paths] [--format text|json]
hibernator retire --project PATH [--exclude RELATIVE_PATH ...] [--output DIRECTORY] [--format text|json]
hibernator plan --project PATH [--exclude RELATIVE_PATH ...] [--output PLAN] [--format text|json]
hibernator stage --plan PLAN [--format text|json]
hibernator status --project PATH [--format text|json]
hibernator verify --report TRANSACTION_MANIFEST [--format text|json]
hibernator undo --report TRANSACTION_MANIFEST [--format text|json]
hibernator restore --project PATH --dry-run [--show-paths] [--format text|json]
hibernator report (--id 32_HEX_ID | --file PATH | --retirement-file PATH) [--format text|json]
hibernator rules list [--format text|json]
hibernator apply --plan PLAN [--format text|json]
```

`retire` is the existing read-only retirement-report workflow. It saves a private report pair in an outside local state directory or the selected `--output DIRECTORY`. `plan` creates the immutable exact staging plan used by `stage`; its `--output PLAN` is a file path and must be outside the selected project. Plans include the absolute root, exact disjoint candidates, classifications, reasons, warnings, logical sizes, root/Git observations, rule version, and a SHA-256 fingerprint. Keep reports and plans private because they include project paths.

`scan` and `plan` may include individual Python `.pyc` files as file-level candidates. A candidate must be directly in a real `__pycache__`, use a recognized PEP 3147/488 name (including `.opt-1` and `.opt-2`), map to its exact adjacent regular `.py` source, have a single-link regular file identity, and remain untracked. Plans include the candidate file fingerprint, the source file fingerprint and identity, and the candidate/source parent identities. Mixed cache folders are not moved as a directory: only listed `.pyc` entries are eligible; `requirements.txt` and all other entries are preserved. The directory itself remains a review item.

The plan file schema remains version 2, but the rule-pack version advances when bytecode classification changes. A saved plan using an older rule pack is clearly refused as stale and must be recreated.

## Staging and approval

`stage` requires a direct interactive terminal. It prints the exact project root, candidate paths, sizes, warnings, and plan fingerprint, then requests `STAGE <full-fingerprint>`. The owner must enter the phrase. The command revalidates the project, Git state, candidate classifications, identities, and fingerprints after approval. A stale plan or changed candidate is refused.

Each directory or individual bytecode file candidate is moved with a same-volume, no-overwrite rename. File candidates are rechecked for regular-file type, single-link status, identity, content fingerprint, source identity/content, and observed parent identity immediately before the move. There is no copy-and-delete fallback. If destination setup collides, the journal is returned in `PARTIAL` state before any candidate move. If a rename fails, Hibernator attempts to roll back moves it can still restore safely and records each outcome. Multi-candidate staging is journaled but is not an atomic transaction across filesystems or directories.

```powershell
hibernator plan --project "C:\work\My App" --output "$env:TEMP\hibernator-plan.json"
hibernator stage --plan "$env:TEMP\hibernator-plan.json"
hibernator status --project "C:\work\My App"
hibernator verify --report "<private-manifest-path>"
hibernator undo --report "<private-manifest-path>"
```

The review folder is `PROJECT_ROOT\HIBERNATOR_REVIEW\<run-id>`. Every staged path retains its original relative directory structure. Existing unowned `HIBERNATOR_REVIEW` folders are never reused or changed. Subsequent Hibernator scans exclude review contents and classify the folder itself as protected. Git status may show the review folder as untracked; existing ignore rules such as `node_modules/` can also hide staged descendants. Hibernator does not edit `.gitignore` or local Git excludes. Use `git check-ignore -v <review-path>` to see which rule applies.

## Recovery records

Each transaction manifest is stored outside the project and outside `HIBERNATOR_REVIEW`, under the local Hibernator state directory. On Windows this defaults to `%LOCALAPPDATA%\hibernator\transactions`; on Linux and macOS it defaults to `$XDG_STATE_HOME/hibernator/transactions` or `~/.local/state/hibernator/transactions`. If the configured location is inside the project, Hibernator uses a sibling state folder; if it cannot find a safe outside location, staging refuses.

`status` reads transaction summaries without hashing staged payloads. `verify` performs deeper content fingerprint checks. If a staged run is manually deleted, the manifest remains available and `verify` reports missing staged entries. Undo never overwrites; it refuses collisions and reports partial recovery if some staged entries are missing.

## Storage accounting

- `total_logical_bytes`: file lengths observed in the selected project, excluding `HIBERNATOR_REVIEW`.
- `estimated_logical_bytes`: logical file lengths in the plan's eligible candidates.
- `staged_logical_bytes`: logical bytes moved into the review folder.
- `reclaimed_bytes`: always zero for Hibernator staging and undo.

Moving files within the same volume does not reclaim disk space. Filesystem allocation, compression, snapshots, hard links, and unrelated activity affect actual storage.

## Compatibility `apply`

`apply` remains a permanent-deletion refusal for older scripts. It cannot be used to stage files, remove folders, or invoke another cleanup tool. Use `stage` for reversible moves.

## Exit codes

| Code | Meaning |
|---:|---|
| 0 | Operation completed or transaction verified |
| 2 | Invalid or unsupported project path or input |
| 3 | Unsupported or incomplete operation |
| 4 | Invalid, tampered, stale, or unreadable plan/manifest |
| 5 | Approval missing, declined, or operation refused |
| 6 | Partial stage, rollback, verification, or undo outcome |
| 7 | Reserved critical integrity failure |
| 8 | Internal or filesystem I/O error |

All output supports text and JSON. JSON paths are local machine metadata; review and redact them before sharing.

Git process and repository failures use sanitized JSON error codes such as `GIT_EXEC_MISSING`, `GIT_EXEC_PERMISSION_DENIED`, `GIT_TIMEOUT`, `GIT_REPOSITORY_OWNERSHIP`, `GIT_PERMISSION_DENIED`, and `GIT_NOT_REPOSITORY`. Hibernator does not print arbitrary Git stderr, add a safe-directory exception, retry through a shell, or elevate permissions.

Long scans, plans, staging revalidation, staged-content verification and undo print progress to standard error. This keeps `--format json` output on standard output valid for scripts and agents.
