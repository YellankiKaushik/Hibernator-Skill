# Reversible staging design

## Product boundary

Production Hibernator supports only explicit, reversible staging and undo. It does **not** permanently delete, trash, empty, or overwrite project files. The owner alone performs final deletion in their file manager.

The legacy `apply` command is retained as a permanent-deletion refusal. Permanent-deletion regression helpers now live only under `tests/`, are excluded from the wheel, and run against registered disposable Git fixtures. The production package contains no deletion backend.

## Staging sequence

1. Read a schema-2 plan and require a direct interactive owner confirmation of its full digest.
2. Revalidate root identity, Git observations, rule version, current classifications, candidate identity and content fingerprints.
3. Create `HIBERNATOR_REVIEW/<run-id>` under the selected project root. Refuse an unrecognized existing review directory or destination collision.
4. Write a private transaction journal outside the project and run folder.
5. Persist candidate `MOVING` state, perform an atomic same-volume no-overwrite rename, confirm identity/content, then persist `STAGED` state.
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
