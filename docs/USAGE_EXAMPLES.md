# Usage examples

All examples use local paths you own. Start with a synthetic project and inspect the exact plan before staging anything.

## Read-only inventory

```text
hibernator doctor
hibernator scan --project ./sample-app --format json
hibernator plan --project ./sample-app --output ../sample-plan.json --format json
```

`scan`, `plan`, and `retire` do not move or delete target files. The staging plan lists exact candidates, protected items, warnings, logical bytes and a full digest. `retire` instead writes the private read-only retirement report pair.

## Stage after exact approval

```text
hibernator stage --plan ../sample-plan.json
```

The CLI revalidates and prints the root, all candidate paths, warnings and fingerprint. In its direct interactive terminal, the owner types `STAGE <full-plan-digest>`. The command moves only the listed candidates into `./sample-app/HIBERNATOR_REVIEW/<run-id>` using no-overwrite same-volume moves. A stale plan or occupied destination is refused.

## Verify or undo

```text
hibernator status --project ./sample-app
hibernator verify --report "<private-transaction-manifest>"
hibernator undo --report "<private-transaction-manifest>"
```

Undo restores staged files only to unoccupied original paths. If any path is occupied, resolve the collision manually and retry. The transaction manifest remains outside the project and review folder.

## Recovery guidance

```text
hibernator restore --project ./sample-app --dry-run
```

This prints dependency reconstruction suggestions and never runs installers. Reinstallation cannot restore unique local data.

## Structured agent output

```text
hibernator plan --project "C:\work\sample app" --output "$env:LOCALAPPDATA\hibernator-plan.json" --format json
```

Keep plan and transaction paths private. Ask the owner to approve the exact candidate list and digest; never type the approval phrase on their behalf. Hibernator staging reclaims zero bytes, and final deletion remains the owner's action in their file manager.
