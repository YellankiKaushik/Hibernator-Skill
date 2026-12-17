# Repository instructions

- The current product workflow is `discover → classify → plan → approve → stage → review → manual delete or undo → recovery guidance`.
- Unknown, tracked, locally changed, secret, database, upload, user-generated, linked, hard-linked, nested-Git, cross-filesystem, and otherwise uncertain content stays protected or blocked.
- Staging is permitted only for exact `REGENERABLE` candidates in a current saved plan after direct owner approval of the displayed project root, paths, and digest. Use same-volume no-overwrite moves. Never copy-and-delete as a fallback.
- Hibernator must never permanently delete or empty staged content. Keep `apply` as a refusal. The owner alone performs final deletion outside Hibernator.
- Treat every repository target as read-only until the owner approves an exact staging plan. Do not run development cleanup against this Hibernator repository itself.
- All move and undo tests use generated Git fixtures under test-owned temporary directories. Never stage or move files from personal projects during development.
- Preserve existing working-tree changes and user-owned files. Do not reset, clean, overwrite, or discard unrelated work.
- Run `python -m unittest discover -v` for the standard-library suite when Python 3.10+ and Git are available. Record skips as unverified platform behavior.
- Keep `LICENSE`, `pyproject.toml`, and license documentation consistent with the owner's selected MIT License.
- Do not push to GitHub, publish a package, create a release, or tag a commit without separate owner approval.
