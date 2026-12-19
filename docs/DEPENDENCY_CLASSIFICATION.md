# Dependency classification

Hibernator keeps four outcomes:

| Outcome | Meaning |
|---|---|
| `KEEP` | Content is recognized as important or is inside the reserved review folder. It is not a staging candidate. |
| `REGENERABLE` | A narrow rule found recovery evidence and no detected blocker. The exact path may be proposed for owner-approved staging. |
| `REVIEW` | Evidence is incomplete or unknown content needs a human decision. It is never staged. |
| `BLOCKED` | A safety condition failed, such as tracked content, links, hard links, nested Git, a filesystem crossing, or protected data within a candidate. |

Unknown data stays protected. Git ignore status, a directory name, package name, or AI reasoning alone never grants eligibility.

## Technology support matrix

| Ecosystem / artifact | Support | Evidence and limits |
|---|---|---|
| npm `node_modules` | **Partial; strongest on npm v2/v3** | Requires a project manifest and an npm lockfile. `npm-shrinkwrap.json` takes precedence over `package-lock.json`. Installed package name/version are compared with lock entries; if npm's hidden `.package-lock.json` exists, its name/version/resolved/integrity fields are cross-checked too. Mismatches, missing entries, unsafe children, links, hard links, local data and nested Git boundaries block. Lock and hidden-lock metadata do not authenticate package file contents against a registry archive; locally patched package files remain a review risk. npm v1 lockfiles do not have path-indexed package evidence and are only partial. |
| pnpm `node_modules` | **Partial; often blocked** | Requires `package.json` and `pnpm-lock.yaml`. pnpm's store links and hard links are conservatively blocked by the link/hard-link rules; no pnpm installed-file metadata comparison is implemented. Ordinary layouts with such entries remain `BLOCKED`. |
| Yarn `node_modules` | **Partial; often blocked** | Requires `package.json` and a recognized Yarn lockfile. Installed files are not compared with Yarn lock entries, and workspace links are blocked. Plug'n'Play layouts without `node_modules` are unsupported. |
| Python `.venv` / `venv` | **Partial; verified copied-interpreter layout** | Requires a regular `pyvenv.cfg` with an original `home`, a regular platform interpreter, and `site-packages`. Installed `.dist-info/RECORD` entries are checked for file existence, size, and supported SHA-256/384/512 hashes; unrecorded package files, missing RECORD, modified files, editable installs, external local dependencies, unsafe `.pth` path additions, links, hard links and local data block. Python's default Unix symlinked interpreter layout is blocked. RECORD is local metadata, not an independent signed provenance source; requirements/lockfiles and toolchain compatibility still need owner review. |
| Python `__pycache__` | **Supported file-level rule for `scan`/`plan`** | Only regular, single-link `.pyc` files directly under a real `__pycache__`, with a recognized PEP 3147/488 cache name and exact adjacent `.py` source evidence, may be staged individually. Tracked files, malformed names, missing/linked source, and hard links are blocked. Text such as `requirements.txt`, unknown entries, and the parent directory stay out of the plan. The separate read-only `retire` report is not a staging plan and may conservatively report a whole homogeneous cache directory; it must not be used to bypass the file-level plan workflow. |
| `.pytest_cache` | **Supported narrow rule** | Requires pytest/project metadata and a recognized cache layout. Unknown cache entries block. |
| Next.js `.next/cache` | **Supported narrow rule** | Requires Next.js configuration or package dependency evidence. Other `.next` output is not selected. |
| Vite `node_modules/.vite` | **Supported narrow rule** | Requires Vite configuration or package dependency evidence. It is usually covered by the enclosing `node_modules` candidate to avoid overlap. |
| Java / Maven / Gradle | **Unsupported** | `target`, `.gradle`, and `build` are not generic staging rules. They remain unknown or review content. |
| Rust / Cargo | **Unsupported** | `target` is not selected by folder name. |
| Flutter / Dart | **Unsupported** | `.dart_tool`, `build`, and package caches are not selected. |
| .NET | **Unsupported** | `bin`, `obj`, and NuGet caches are not selected. |
| Go | **Unsupported** | Module/build caches and binary outputs are not selected. |
| Other ecosystems | **Unsupported unless explicitly listed above** | Unknown content remains protected or for review. |

“Supported narrow rule” means path and evidence checks are implemented; it does not mean every platform layout is verified or that content cannot be locally modified. Use `hibernator rules list` to inspect the active versioned rules.

## Candidate containment checks

Before a directory can be reported as `REGENERABLE`, Hibernator checks tracked-file prefixes, nested `.git`, link and reparse entries, hard links, device boundaries, special files, secret-like names, data suffixes, user-data directories, cache layouts and scan errors. One blocked descendant blocks the whole directory candidate. Individual bytecode file candidates have their own type, link-count, source, identity and content checks; they cannot overlap a directory candidate. Parent candidates suppress overlapping children.

Node package lock entries provide recovery evidence, not cryptographic proof of installed file contents. Hibernator compares npm v2/v3 installed package names and versions and cross-checks npm's hidden installed lock when available; it does not download archives, run package scripts, or reconstruct package tarballs. The plan and staging journal include a human-review warning. Do not stage a dependency tree known to contain local patches or unique files; remove it from the plan with `--exclude` or wait for a more conservative classification.

Python RECORD hashes detect many local modifications when the installed metadata has not also been altered. Editable installs are blocked even when their source is inside the project because reconstruction provenance is not assured. Wheel RECORD hashes are not signed attestations. POSIX virtual environments that use symlinks for their interpreter are blocked by the global no-link policy; copied-interpreter environments may be eligible after all checks pass. Python environments containing user data or database-like files remain blocked regardless of RECORD metadata.

## Recovery

`restore --dry-run` reads preserved manifests and lockfiles and prints possible dependency commands. It never runs an installer or accesses the network. Review private registry access, toolchain versions, lifecycle scripts, and working directories yourself. Dependency reinstall cannot restore unique local data, secrets, databases, uploads, or unrecorded edits.
