# Filesystem security review and remaining gates

Approved reversible staging is implemented in `src/hibernator/staging.py`. This document records remaining platform and threat-model limits; it is not an independent security certification. Permanent deletion remains unavailable regardless of review status.

## Evidence required for broader owner use

| Gate | Evidence to collect |
|---|---|
| Root and scope | Exact canonical Git root, root identity checks, no outside-root moves, protected sentinel hashes. |
| No-follow traversal | Real symlink, junction, reparse, hard-link, nested Git, mount and permission cases on each supported OS. |
| Approval binding | Exact plan digest, project root, full path list, owner-operated terminal entry, stale-plan refusal. |
| No-overwrite | Existing source/destination collisions and race injection; verify source bytes and Git metadata remain intact. |
| Transaction recovery | Failure before/after every journal write and rename, interrupted operation, partial rollback, repeated stage, undo, and manual review-folder deletion. |
| Durability | Record actual filesystem, OS, Python version, and power-loss behavior. POSIX and Windows directory durability are not equivalent claims. |
| Independence | A reviewer other than the implementer examines the exact source revision, tests, supported filesystems, and threat assumptions. |

## Known limits

- A same-user process can race path-based checks. Staging checks plan identity/content and uses no-overwrite rename primitives, but this is not a descriptor-relative security proof for every platform.
- Windows junction/reparse behavior, antivirus interference, ACLs, file sharing modes, UNC paths, and volume mount points require platform-specific validation.
- Network shares, unusual filesystems, same-device bind mounts, snapshots, overlays, and cloud-synced folders are not certified.
- Windows atomic rename/manifest durability follows Python/OS filesystem behavior; POSIX directory `fsync` is performed where available.
- Hibernator does not authenticate a human. A terminal digest prompt is a direct interaction step, not cryptographic identity. The Agent Skill instructs the model not to type it for the owner.
- Plan and manifest digests detect accidental change, not malicious edits by a local actor who can rewrite the file and digest.
- Installed dependency metadata cannot prove absence of local source patches. The CLI surfaces uncertainty and preserves unknown files.

Any observed path substitution, outside-root move, overwrite, or unexplained integrity change blocks use of that platform until investigated. Relevant test skips remain unverified. No production workflow can permanently delete data.
