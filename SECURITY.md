# Security policy

Hibernator reads local project metadata, creates review plans, and performs explicitly approved reversible moves into `HIBERNATOR_REVIEW`. The owner alone performs final deletion. No production command permanently deletes or empties staged files. See [the current safety model](docs/SAFETY.md) for filesystem scope, approval, transaction and platform limits.

Do not use test-only APIs on real projects. All staging and undo development tests must use generated Git fixtures under temporary directories. The transaction manifest is stored outside the project and should be treated as private local metadata.

## Reporting a vulnerability

Please do not include secrets, private project contents, or full local paths in a public issue. Contact the repository owner privately through an available GitHub security advisory/contact channel and include the affected version, operating system/filesystem, a minimal synthetic reproduction, and test evidence. If private reporting is unavailable, open a minimal public issue without sensitive details and request a private channel.

## Response

No response-time guarantee is currently offered. A verified preservation failure, overwrite, boundary escape, or unjournaled move should block use of the affected workflow until a regression test and fix are reviewed.
