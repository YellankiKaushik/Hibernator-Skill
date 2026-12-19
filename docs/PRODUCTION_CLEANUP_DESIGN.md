# Reversible staging design

## Product boundary

Production Hibernator supports only explicit, reversible staging and undo. It does **not** permanently delete, trash, empty, or overwrite project files. The owner alone performs final deletion in their file manager.

The legacy `apply` command is retained as a permanent-deletion refusal. Permanent-deletion regression helpers now live only under `tests/`, are excluded from the wheel, and run against registered disposable Git fixtures. The production package contains no deletion backend.

## Staging sequence

1. Read a schema-2 plan and require a direct interactive owner confirmation of its full digest.
2. Revalidate root identity, Git observations, rule version, current classifications, typed candidate identity and content fingerprints. File-level bytecode candidates additionally revalidate source identity/content and observed parent identities.
3. Create `HIBERNATOR_REVIEW/<run-id>` under the selected project root. Refuse an unrecognized existing review directory or destination collision.
4. Write a private transaction journal outside the project and run folder.
5. Persist candidate `MOVING` state, perform an atomic same-volume no-overwrite rename for the selected directory or file, confirm type/identity/content, then persist `STAGED` state.
6. On a failure, stop and attempt rollback only where the original path is absent and the staged identity can be verified. Keep partial outcomes in the journal.

No cross-device copy fallback exists. Cross-device rename errors stop the operation. A multi-candidate sequence is not claimed atomic; crashes or concurrent writers can leave partial state.

## Undo sequence

Undo loads the private record, verifies project and review-root identities, checks every target for collision, and verifies staged identity/fingerprint before restoring. It uses no-overwrite rename, journals progress, and never removes the review folder. If any destination is occupied, it refuses rather than replacing data.

The manifest survives manual deletion of the review run. `verify` can report missing entries and `restore --dry-run` can suggest dependency reconstruction from project manifests. Neither can recreate unique local data or execute installers.

## Platform operations and limitations

- Windows uses `os.rename`, which refuses an existing destination. Reparse points, junction identity, ACLs, locked-file behavior, and power-loss durability still need real platform testing.
- Linux uses `renameat2` with `RENAME_NOREPLACE`; runtimes without the syscall refuse.
- macOS uses `renamex_np` with `RENAME_EXCL`; runtimes without it refuse.
- POSIX journal files and parent directories are flushed. Windows uses file flush and atomic replacement where available; directory durability equivalence is not claimed.
- Candidate trees are fingerprinted to detect changes, but an uncooperative concurrent process can still race filesystem observations. The implementation has not received an independent filesystem-security review for every filesystem or mount type.

The public staging operation is a reversible namespace move. It should be used only after reviewing the exact plan and understanding that classification is evidence-based, not proof that every file is wanted or universally reproducible.

## Separate permanent-deletion gate — design only, not implemented

There is no production `delete`, `purge`, or delete-plan operation. `apply` remains an explicit refusal, and the POSIX removal prototype is confined to registered disposable test fixtures. This design is not connected to the installed CLI. Do not add a production command or route `apply` to a deletion backend as part of routine feature work.

### Proposed scope and user contract

If the owner separately approves permanent cleanup policy, begin with a narrowly scoped, opt-in operation that removes only individually validated regular files already moved into a Hibernator review transaction. Do not recursively delete a user-selected directory, accept globs, follow links, elevate privileges, or remove arbitrary paths from a hand-edited list. A future interface could expose a read-only `delete --dry-run --report <manifest>` and a separate destructive command, but its names and semantics require product approval. The existing `apply` command must continue to refuse until that decision and independent review are complete.

The destructive command must display the canonical project root, transaction identifier, every exact relative file path, file count, measured bytes, and a digest over the validated plan. It must require the owner to type the full transaction-specific confirmation in a real interactive terminal immediately before the first removal. Agent approval, chat text, environment variables, redirected input, or a prior staging confirmation are not authorization. Any changed observation invalidates the approval.

### Required implementation properties

1. **Capability remains off by default.** The package exposes no production delete backend or CLI route until the owner makes a separate policy decision and all review gates pass. A build-time flag or environment variable must not silently enable it.
2. **Supported filesystem declaration.** Define and test an explicit OS, filesystem, and runtime support matrix. Unknown, network, virtual, overlay, or otherwise unreviewed filesystems fail closed. `st_dev` equality alone is not proof that two paths share a safe namespace.
3. **Handle-relative traversal.** Open the selected root once, verify its recorded identity, and traverse every component relative to verified directory handles with no-follow semantics. On POSIX, use descriptor-relative operations (`openat`/`unlinkat` equivalents) and `O_NOFOLLOW` where supported. On Windows, use handles opened with reparse-point semantics, inspect reparse tags and volume/file identifiers, and perform handle-based disposition without re-resolving an attacker-controlled path. If the runtime cannot provide these semantics, refuse.
4. **Containment and link policy.** Reject absolute paths, traversal components, alternate data streams, device names, mount/reparse transitions, nested repository metadata, hard links, symlinks, and non-regular files. Recheck containment from handles immediately before disposition. Never follow a candidate or parent link to an outside-root sentinel.
5. **Exact stale-plan and replay rejection.** Bind approval to a canonical digest of root and parent identities, transaction/manifest identity, relative paths, file IDs, sizes, content digests, rule version, and plan schema. Reject stale observations, consumed transaction IDs, journal digest mismatch, and repeated approval tokens. Approval must not be transferable to another root or transaction.
6. **Durable journal and partial outcomes.** Before the first removal, persist and flush an intent record outside the project using a private, verified directory. Record each candidate as `PENDING`, `REMOVING`, `REMOVED`, or `UNKNOWN`; flush the file and parent directory where the supported platform guarantees it. On startup, detect incomplete work and report it without replaying deletion. Never claim a whole transaction is atomic.
7. **No-overwrite and no fallback behavior.** No path-based recursive deletion, copy/delete fallback, shell command, trash abstraction, or cleanup-on-error is permitted. A syscall failure, unsupported flag, identity mismatch, or journal failure stops the run and preserves every remaining item. Report a removed file only when post-operation evidence and journal state agree.
8. **Direct human confirmation and least privilege.** Require a trusted TTY and exact typed confirmation after displaying the final revalidated list. Never run elevated. Do not execute package managers, scripts, hooks, or network calls.
9. **Privacy and reporting.** Redact absolute user paths by default. Reports distinguish bytes observed, bytes removed, and bytes actually reclaimed; do not promise filesystem space recovery. Do not include file contents, secrets, or tokens.

### Required test and review gates

Before enabling any implementation, add platform-specific disposable fixtures for root replacement, parent replacement, symlink/junction/reparse attacks, hard links, mount or volume crossings, nested Git boundaries, stale and replayed plans, journal corruption/flush failures, interrupted removal, permission errors, hostile filenames, concurrent writers, and outside-root sentinel preservation. Assert both the expected refusal and byte-for-byte preservation of all protected files. A skipped adversarial test remains unverified and blocks support for that platform/filesystem.

Run the full matrix on every declared OS and filesystem. Obtain an independent filesystem-security review of the exact source revision, tests, and supported-filesystem declarations; record the reviewer, revision, findings, and remediation evidence. The owner must separately approve the product policy and final enablement after reviewing that evidence. Local synthetic tests, CI, or code inspection alone cannot satisfy independent review.

Until every gate above is met, the production state remains **DISABLED**: no irreversible operation is available, `apply` refuses, and only the owner can manually remove staged content outside Hibernator.
