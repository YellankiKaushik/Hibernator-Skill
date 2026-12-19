# Architecture

Hibernator separates project reasoning from filesystem authority. The AI Skill explains the CLI's evidence and asks the owner to approve the exact saved plan. Deterministic Python code validates all paths and plan state; model judgment cannot override those checks.

```mermaid
flowchart LR
    A[scan / retire] --> B[Git-aware discovery]
    B --> C[KEEP / REGENERABLE / REVIEW / BLOCKED]
    C --> D[Fingerprint-bound plan]
    D --> E{Owner confirms exact digest}
    E -->|declines or stale| F[No move]
    E -->|approved| G[Revalidate plan and candidates]
    G --> H[No-overwrite same-volume rename]
    H --> I[HIBERNATOR_REVIEW / run-id]
    H --> J[Private recovery journal]
    J --> K[status / verify / undo]
    I --> L[Owner manually deletes or asks for undo]
```

## Components

- `git_state` reads the selected Git root, tracked index, HEAD, and worktree status. `HIBERNATOR_REVIEW` is excluded from later inventory/status traversal; tracked Git index and diff observations remain checked.
- `discovery` validates the project root, inventories candidate directories, individual `.pyc` files, and technology markers, and excludes review folders and nested Git boundaries. File-level bytecode candidates require a recognized cache name, an exact regular adjacent source file, single-link bytecode, and captured file/source/parent evidence. Mixed `__pycache__` folders are never selected as a whole.
- `rules` contains positive-evidence rules for Node dependencies, Python environments, bytecode and pytest caches, Next.js cache, and Vite cache.
- `plans` binds a saved exact candidate set to root identity, Git observations, rule version, classifications, typed candidates, identities, and fingerprints. Relevant changes make a plan stale; file plans also bind source evidence and parent identities.
- `approval` prints the exact project, candidates, warnings and fingerprint, and requires direct terminal input.
- `staging` validates again after approval, creates a unique review run, journals every move outside the project, uses no-overwrite same-volume renames, and records rollback outcomes.
- `status` summarizes durable transactions without hashing large payloads. `verify` checks staged identity and content fingerprints. `undo` restores without overwriting and leaves a journal for interrupted or partial recovery.
- `restore` reads preserved manifests/lockfiles and prints suggestions only. It never installs dependencies.
- `cleaner.apply_production` is a compatibility refusal. Permanent-deletion regression helpers exist only under `tests/`, are excluded from the wheel, and operate on registered synthetic fixtures. The installed production package has no deletion backend.
- Long filesystem operations emit periodic progress to stderr; structured JSON remains on stdout.

## Transaction model

The run folder and recovery record have independent lifetimes. Staged content is under `PROJECT_ROOT/HIBERNATOR_REVIEW/<run-id>/...`; the private transaction JSON is stored outside both the project and that folder. The journal is flushed before and after each candidate move and records original/staged relative paths, identities, fingerprints, classifications, reasons, sizes, state, and recovery directions.

Each selected directory or file rename is atomic on supported same-volume filesystems; the sequence across multiple candidates is not an atomic transaction. A crash between the move and its final journal update leaves a `MOVING` entry that `status`, `verify`, or `undo` can inspect. Undo refuses destination collisions and will not overwrite any existing path.

## Boundaries and limitations

The engine does not read complete project source into an AI model, execute manifests, run installers, access a network, or edit `.gitignore`. Candidate tree fingerprints stream regular files in bounded chunks. Strong validation can still take time for very large dependency trees. The current scanner still performs a project size walk and a separate deeper candidate safety/fingerprint walk; candidate byte counting now shares the fingerprint traversal and technology detection shares candidate discovery. Benchmarks remain synthetic and must not be interpreted as measurements of a personal project.

Filesystem calls can race with other processes. Atomic no-overwrite rename is implemented for Windows and supported Linux/macOS runtimes; unsupported POSIX runtimes refuse staging. This is not an independent security certification for every filesystem, network mount, antivirus, Windows reparse behavior, locked-file sharing mode, ACL, or concurrent hostile writer. Immediate path revalidation narrows but cannot eliminate a same-user path substitution race on path-based APIs. The final deletion remains outside the application.
