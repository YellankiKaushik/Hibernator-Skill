# Synthetic end-to-end demonstration

This report summarizes a disposable Windows Git fixture, not a personal project. Private JSON and baseline evidence is kept outside the public repository.

- Project stack: Next.js/Node.js plus Python; actual copied-interpreter `.venv`; root and nested npm layouts. This full-stack trace used the source CLI; the installed wheel was separately exercised on the external fixture recorded in the final validation.
- Plan: six disjoint candidates, 23,437,466 logical bytes, digest-bound exact approval.
- First transaction: `STAGED` → verified → `UNDONE` → verified `UNDONE`.
- Protected fixture hashes unchanged; Git status returned to its pre-stage baseline.
- Second transaction: test-only owner-deletion simulation; private journal survived and `verify` reported `NEEDS_REVIEW`. No production deletion command was used.
- Staging and undo reclaimed zero bytes; no installer or project code ran.

## Before staging

```text
project/
├── .git/                               [Git metadata: preserved]
├── package.json                        [tracked manifest: KEEP]
├── package-lock.json                   [tracked lockfile: KEEP]
├── next.config.js                      [tracked configuration: KEEP]
├── pyproject.toml                       [tracked manifest: KEEP]
├── requirements.txt                    [tracked manifest: KEEP]
├── src/
│   ├── main.py                         [tracked source: KEEP]
│   └── __pycache__/main.cpython-311.pyc [candidate]
├── node_modules/                       [candidate]
├── packages/
│   └── api/
│       ├── package.json                [tracked manifest: KEEP]
│       ├── package-lock.json            [tracked lockfile: KEEP]
│       ├── src/handler.py              [tracked source: KEEP]
│       └── node_modules/               [candidate]
├── .venv/                              [candidate; RECORD-checked]
├── .next/cache/                        [candidate]
├── .pytest_cache/                      [candidate]
├── .env.local                          [synthetic secret: preserved]
├── local-notes.txt                     [local data: preserved]
├── local.sqlite3                       [database: preserved]
├── uploads/demo-upload.bin              [user data: preserved]
└── vendor/nested-repository/.git/       [Git boundary: preserved]
```

## After staging (first transaction)

```text
project/
├── .git/
├── package.json
├── package-lock.json
├── next.config.js
├── pyproject.toml
├── requirements.txt
├── src/main.py
├── packages/api/package.json
├── packages/api/package-lock.json
├── packages/api/src/handler.py
├── .env.local
├── local-notes.txt
├── local.sqlite3
├── uploads/demo-upload.bin
├── vendor/nested-repository/.git/
└── HIBERNATOR_REVIEW/<run-id>/
    ├── .next/cache/
    ├── .pytest_cache/
    ├── .venv/
    ├── node_modules/
    ├── packages/api/node_modules/
    └── src/__pycache__/
```

## After undo (first transaction)

```text
project/
├── .git/
├── package.json
├── package-lock.json
├── next.config.js
├── pyproject.toml
├── requirements.txt
├── src/main.py
├── src/__pycache__/main.cpython-311.pyc
├── node_modules/
├── packages/api/src/handler.py
├── packages/api/node_modules/
├── .venv/
├── .next/cache/
├── .pytest_cache/
├── .env.local
├── local-notes.txt
├── local.sqlite3
├── uploads/demo-upload.bin
├── vendor/nested-repository/.git/
└── HIBERNATOR_REVIEW/                  [empty; private journal is outside]
```

The first run's manifest remains outside the project under the isolated test state directory. The separate second-run simulation removed only the registered synthetic staged run through `tests.fixture_deletion`; it left the private recovery journal available and displayed dependency reconstruction suggestions from preserved project manifests. Those suggestions did not execute installers and cannot recover unique data.

The fixture's `.gitignore` already ignored `node_modules/`, which also hid staged descendants under the review path. Hibernator did not change Git configuration. The detailed JSON captures before/staged/undone existence for each protected and eligible path, hashes, statuses, candidate reasons, and the test-only deletion result.



\n