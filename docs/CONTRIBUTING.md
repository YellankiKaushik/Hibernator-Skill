# Contributing

Hibernator supports exact-plan reversible staging and undo. Permanent deletion remains forbidden in production. Keep unknown content protected and do not add generic name-based candidates or approval bypasses.

## Development

- Python 3.10+ and Git are required. Runtime code uses the Python standard library; package build uses the declared setuptools backend.
- Run `python -m unittest discover -v` and the package smoke checks in `docs/TESTING.md`.
- Move/undo tests must use generated Git projects under test-owned temporary directories. Never target a developer's real project.
- Add before/after checks for source, Git metadata, secrets, unknown content, and outside sentinels when relevant.
- Preserve uncommitted work and do not reset, clean, or overwrite user-owned files.
- Keep reports private, minimize absolute-path exposure, and do not read or emit secret values.
- Do not add telemetry, network calls, package-manager execution, or model-dependent filesystem safety decisions.
- Document platform-specific limitations; a skipped adversarial case is unverified.

## Review and release

Filesystem staging changes need a threat model, adversarial fixtures, stale-plan checks, durable transaction tests, and independent platform review before broad claims. Keep `apply` as a permanent-deletion refusal. Never add automatic final deletion.

No push, release, tag, or package publication is authorized by local code changes. Obtain separate owner approval before publishing.

## License

Hibernator is licensed under the MIT License in the root [`LICENSE`](../LICENSE). Contributions must be submitted by people with the right to contribute them. Do not add third-party code or assets unless their license permits inclusion and required attribution is retained.
