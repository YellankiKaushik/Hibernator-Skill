# Safety model

Hibernator may stage only an exact, current, owner-approved list of `REGENERABLE` candidate directories and individually verified Python `.pyc` files. Staging moves those entries into a project-local review folder for inspection. **Hibernator never permanently deletes files or empties that folder.** Only the owner decides whether to manually delete staged files or run `undo`.

## Default protections

- Only the exact selected Git working-tree root is accepted. Filesystem roots, home directories, linked/reparse roots, parents and subdirectories are refused.
- Git-tracked content and Git administrative files are protected. A candidate containing tracked files is not eligible. Index, HEAD and tracked working-tree observations are checked before staging.
- Source, configuration, dependency manifests, lockfiles, secrets, databases, uploads, user data, local downloads and unknown files are preserved or classified `KEEP`, `REVIEW` or `BLOCKED`.
- Git ignore rules and familiar names such as `node_modules`, `.venv`, `cache`, or `build` are never sufficient by themselves.
- A `.pyc` file is considered individually only when it is directly under a real `__pycache__`, has a recognized standard cache filename, and maps to an exact adjacent regular `.py` source. The plan binds the bytecode and source fingerprints plus parent identities. Tracked/staged bytecode, hard-linked files, malformed names, missing/linked/unreadable source, and other cache content are kept or blocked. A `__pycache__` directory is never itself a staging candidate; unrelated text such as `requirements.txt` remains in place.
- A directory candidate containing a symlink, Windows reparse point/junction, hard-linked regular file, nested Git boundary, unsupported special entry, unreadable descendant, or filesystem crossing is blocked. File candidates must be regular, single-link files. Hibernator stages selected entries by rename and does not follow candidate links; any link or reparse point causes the candidate to be preserved.
- Nested project candidates are disjoint. An eligible parent suppresses an overlapping child so files cannot be counted or moved twice.
- npm shrinkwrap takes precedence over package-lock. npm v2/v3 package name/version metadata is compared with installed package files, and npm's hidden install lock is cross-checked for resolved/integrity values when present. This does not authenticate extracted files against a registry archive. Python environments require `pyvenv.cfg`, a regular interpreter, and `site-packages`; available RECORD hashes are checked. Modified, unrecorded, editable, external-local, link-based, or unverifiable environment content is blocked. Yarn and pnpm link-heavy layouts are usually blocked. See [classification](DEPENDENCY_CLASSIFICATION.md).
- `HIBERNATOR_REVIEW` is reserved, excluded from future inventories and restore-manifest discovery, and displayed as protected. An existing folder is reused only when its filesystem identity matches a prior Hibernator transaction. Unknown existing review folders are left untouched and block staging.
- Hibernator never edits the target project's `.gitignore`, manifests, lockfiles, or other configuration.

## Plan approval and staging

The saved plan fingerprint covers the selected root, candidate paths, identities, content fingerprints, Git state, classifications, and rule version. The terminal displays the exact root and complete candidate list. The owner must confirm the full digest in a direct interactive terminal. After confirmation, Hibernator revalidates the plan and candidate state before moving anything.

Every candidate is moved with a same-volume, no-overwrite rename. Candidate and destination parents are checked again immediately before the rename. Cross-device moves fail; Hibernator never silently copies and deletes. The operation writes a private journal before and after each move. If an operation fails or is interrupted, the journal records the uncertain candidate and Hibernator attempts rollback only when the original destination is free and the staged identity still matches. No multi-directory atomicity is claimed.

Undo first checks for collisions and refuses to overwrite. It verifies staged identities and content, then restores each candidate with a no-overwrite rename. A collision or missing stage entry remains in the journal for owner review.

## Recovery and storage

Transaction records are stored outside the project and the review folder. They preserve original paths, staged paths, identities, content fingerprints, classifications, reasons, logical sizes, state and dependency recovery suggestions. If the owner manually deletes a staged run, the private record remains and `verify` reports which paths are missing. It cannot recreate unique local content.

Moving within a volume reclaims zero bytes. Hibernator reports logical file lengths and always reports `reclaimed_bytes: 0` for stage and undo. Filesystem allocation, snapshots, compression, hard links, Recycle Bin/Trash behavior, or unrelated processes affect actual free space.

## Observation limits

Git and filesystem metadata are observations taken over time; concurrent writers can still race with validation. Hibernator checks candidate identities and fingerprints and uses platform no-overwrite rename primitives, but it is not certified against every filesystem, network share, mount namespace, reparse tag, antivirus, or hostile same-user process. POSIX journal directory flush is performed where available. Windows flush and ACL durability follow platform behavior and are not claimed equivalent to POSIX `fsync`.

The private transaction digest detects accidental changes, not a malicious local user who can rewrite both a manifest and its digest. Keep the report directory private and treat manifests as local project metadata. No agent host's permission prompts replace the CLI's deterministic filesystem checks.

Production permanent deletion is unavailable. The legacy `apply` command refuses, and the test-only removal prototype is limited to registered synthetic fixtures.
