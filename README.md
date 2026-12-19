# Hibernator

> **LOCAL PREVIEW — 0.3.0a1 — PRODUCTION DELETION DISABLED**
>
> This preview scans, classifies, plans, reports, stages only exact owner-approved candidates reversibly, and previews restoration. Hibernator cannot permanently clean or delete files from a project. The preview implementation passed 18/18 jobs in [GitHub Actions run #45](https://github.com/YellankiKaushik/Hibernator-Skill/actions/runs/50519496551) on commit `e532166`.

Hibernator helps you inspect inactive software projects, identify narrowly verified regenerable artifacts, and move only owner-approved candidates into a review folder. You inspect and decide what to delete yourself. **Hibernator never permanently deletes files.**

## Lifecycle

`discover → understand → classify → plan → approve → stage → review → owner manual delete or undo → recovery guidance`

Scanning and planning are read-only with respect to the project. After you approve an exact saved plan, staging moves candidates to `PROJECT_ROOT/HIBERNATOR_REVIEW/<run-id>` and preserves their original relative paths. The private transaction manifest lives outside the project and review folder. You can restore with `undo` before manual deletion. Moving files on the same volume reclaims **zero** bytes.

## Decisions

| Result | Meaning |
|---|---|
| `KEEP` | Protected content, such as tracked source, configuration, secrets, local data, or the reserved review folder. |
| `REGENERABLE` | Narrow project evidence supports proposing this exact path for owner-approved staging. Review warnings for local changes. |
| `REVIEW` | Evidence is incomplete or content is unknown. It is not staged. |
| `BLOCKED` | A safety check failed, such as tracked content, links, hard links, nested Git, local data, or a filesystem boundary. |

Git ignore status and familiar names never prove that a directory is disposable. See the [safety model](docs/SAFETY.md) and [technology support matrix](docs/DEPENDENCY_CLASSIFICATION.md).

Python bytecode is handled file by file. Hibernator considers a `.pyc` only when it is directly inside a real `__pycache__` directory, its name parses as a standard Python cache filename, and the exact adjacent `.py` source is a regular file. Git-tracked or staged bytecode, hard links, links, missing or changed source evidence, malformed names, and unknown files remain protected. A mixed `__pycache__` directory is never selected as a whole: eligible `.pyc` files can be staged individually while `requirements.txt`, other text, and unknown entries stay in place.

## Requirements and installation

Python 3.10+ and Git are required. The CLI uses only the Python standard library at runtime. Build/install uses `setuptools>=77`.

### Windows PowerShell

```powershell
git clone https://github.com/YellankiKaushik/Hibernator-Skill.git
Set-Location Hibernator-Skill
py -3 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -e .
& .\.venv\Scripts\python.exe -m hibernator doctor
```

For a persistent per-user Windows installation that works from arbitrary project directories without changing system settings, use a dedicated venv under your local programs folder. First confirm the target folder does not already exist; choose a new folder if it does:

```powershell
$installRoot = Join-Path $env:LOCALAPPDATA 'Programs\Hibernator'
if (Test-Path -LiteralPath $installRoot) { throw 'Choose a new install folder; existing files were left untouched.' }
py -3 -m venv $installRoot
& (Join-Path $installRoot 'Scripts\python.exe') -m pip install .
& (Join-Path $installRoot 'Scripts\hibernator.exe') --version
& (Join-Path $installRoot 'Scripts\hibernator.exe') doctor
```

Use that full `hibernator.exe` path from any directory, or add its `Scripts` folder to your **user** PATH yourself. Hibernator does not modify PATH. See the [installation guide](docs/INSTALLATION.md) for Codex Skill setup, safe updates, and other host status. On Linux/macOS, use the same pattern with a venv under `~/.local/opt/hibernator` and invoke `bin/hibernator` by its full path.

### Linux and macOS

```sh
git clone https://github.com/YellankiKaushik/Hibernator-Skill.git
cd Hibernator-Skill
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m hibernator doctor
```

Keep the Hibernator CLI available in the terminal used by your coding agent. The Agent Skill provides instructions only; it does not install or invoke the Python package by itself.

## Quick start

Choose the exact Git repository root. Save the plan outside the project, inspect the complete paths and warnings, and approve only if each candidate is intended for staging.

```text
hibernator doctor
hibernator scan --project PATH --format json
hibernator plan --project PATH --output PLAN.json --format json
hibernator stage --plan PLAN.json
hibernator status --project PATH
hibernator verify --report TRANSACTION.json
hibernator undo --report TRANSACTION.json
hibernator restore --project PATH --dry-run
```

`stage` requires an interactive terminal and the exact phrase `STAGE <full-plan-digest>`. It revalidates the root, Git state, classifications, candidate identities and fingerprints after approval. Stale plans are refused.

The run is visible at `PROJECT_ROOT/HIBERNATOR_REVIEW/<run-id>`. Existing unowned `HIBERNATOR_REVIEW` folders are left unchanged and block staging. Git may show the review folder as untracked, or may hide its contents when existing ignore patterns such as `node_modules/` match paths under the run. Use `git check-ignore -v <review-path>` to inspect this; Hibernator never changes the target's `.gitignore` or configuration.

## CLI reference

| Command | Behavior |
|---|---|
| `doctor` | Show local Python, Git, platform, version, and state-directory information. |
| `scan --project PATH` | Read-only classifications and logical sizes. |
| `retire --project PATH [--output DIRECTORY]` | Read-only retirement inventory saved as a private report pair. |
| `plan --project PATH [--output PLAN]` | Create the exact staging plan; supports repeatable `--exclude RELATIVE_PATH`. |
| `stage --plan PLAN` | Owner-approved, validated, reversible same-volume moves. `--report` is an accepted alias for older scripts. |
| `status --project PATH` | List transaction states without hashing large candidate contents. |
| `verify --report MANIFEST` | Verify staged identities and content fingerprints. |
| `undo --report MANIFEST` | Restore staged entries without overwriting existing paths. |
| `restore --project PATH --dry-run` | Print dependency reconstruction guidance; never runs installers. |
| `apply --plan PLAN` | Compatibility refusal; permanent deletion is unavailable. |

All commands support `--format text` or `--format json`. See the full [CLI reference](docs/CLI.md).
Long-running filesystem checks report progress on stderr, leaving JSON output on stdout parseable.

## Recovery records and byte accounting

Private transaction records are stored outside the project at `%LOCALAPPDATA%\hibernator\transactions` on Windows, or `$XDG_STATE_HOME/hibernator/transactions` (falling back to `~/.local/state/hibernator/transactions`) on Linux and macOS. If a configured location resolves inside the project, Hibernator uses a sibling state directory or refuses if it cannot find a safe location.

- **Observed logical bytes** are file lengths in the project, excluding `HIBERNATOR_REVIEW`.
- **Eligible bytes** are logical file lengths in the exact plan.
- **Staged bytes** are logical file lengths moved to the review folder.
- **Reclaimed bytes** from stage and undo are always zero.

If you manually delete a staged run, the private recovery record remains. In Windows File Explorer, deletion may send the staged folder to the Recycle Bin; disk space may not be reclaimed until you permanently remove it yourself. Hibernator never empties the Recycle Bin. `verify` reports missing entries, while `restore --dry-run` uses preserved manifests and lockfiles to suggest dependency reconstruction. Reinstalling dependencies cannot recover unique local edits, secrets, databases, uploads, private downloads, or other data without a preserved source.

## Supported technologies

Current narrow rules cover npm `node_modules`, copied-interpreter Python environments with verified `pyvenv.cfg` and wheel RECORD entries, individually verified Python bytecode files, pytest caches, Next.js `.next/cache`, and Vite cache paths. npm shrinkwrap takes precedence; package metadata and npm's hidden install lock are cross-checked where available, but installed files are not authenticated against the registry archive. Python editable installs, external local dependencies, changed RECORD files and unrecorded package files are blocked. Unix venv layouts using symlinked interpreters are blocked by the no-link rule. Yarn and pnpm are partial and common link-based layouts are blocked. Java/Maven/Gradle, Rust/Cargo, Flutter/Dart, .NET, Go, and other layouts are unsupported and remain protected or for review.

Plans created before the Python bytecode rule update use an older rule-pack version and are refused as stale. Create a fresh scan and plan; older plans are not silently reinterpreted.

## Use with coding agents

The canonical instruction file is `.agents/skills/hibernator/SKILL.md`. Copy that directory to a user skill location to use it across projects; do not clone Hibernator into each target project.

| Host | Documented setup | Hibernator host testing |
|---|---|---|
| OpenAI Codex | `.agents/skills/` for project skills and `~/.agents/skills/` for user skills. [Codex Skills](https://developers.openai.com/codex/skills/) | User-skill installation and separate-session runtime on a disposable synthetic project are verified, including stage, verify, and undo. Real-project acceptance is pending. |
| Claude Code | `.claude/skills/` and `~/.claude/skills/`. [Claude Code Skills](https://code.claude.com/docs/en/skills) | Host documentation verified; Hibernator runtime/install not tested in Claude Code. |
| Gemini CLI | Shared Agent Skills paths and Gemini-specific workspace/global paths; `gemini skills` manages local skills. [Gemini CLI Skills](https://geminicli.com/docs/cli/skills/) | Host documentation verified; Hibernator runtime/install not tested in Gemini CLI. |
| Google Antigravity | Workspace `.agents/skills/`; App/CLI global shared path `~/.gemini/config/skills/` and `~/.agents/skills/`. [Antigravity Skills](https://antigravity.google/docs/skills/) | Host documentation verified; Hibernator runtime/install not tested in Antigravity. |
| Cursor | Official release notes confirm Agent Skills support. Current Cursor documentation redirects to a different product site, so the current Cursor discovery path and Hibernator invocation are unverified. [Cursor 2.4 release notes](https://cursor.com/changelog/2-4) | Not tested in Cursor. |
| Other terminal-enabled agents | Use the manual command prompt below only if the host provides local terminal access and supports the needed interactive owner confirmation. | Not claimed or tested. |

### Codex Desktop invocation

Install the skill into the user skills directory once. If a skill already exists, preserve it before updating. From your Hibernator checkout in PowerShell:

```powershell
$target = Join-Path $HOME '.agents\skills\hibernator'
$source = (Resolve-Path '.agents\skills\hibernator\SKILL.md').Path
New-Item -ItemType Directory -Force -Path $target | Out-Null
$live = Join-Path $target 'SKILL.md'
if (Test-Path -LiteralPath $live) {
  $backup = Join-Path $target ('SKILL.md.backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.bak')
  Copy-Item -LiteralPath $live -Destination $backup
  Get-FileHash -Algorithm SHA256 -LiteralPath $backup
}
Copy-Item -LiteralPath $source -Destination $live -Force
Get-FileHash -Algorithm SHA256 -LiteralPath $live
```

Open Codex Desktop and select or mention **hibernator** from Skills; you can also ask: ���Use Hibernator on this project.��� If the skill was installed after Codex started, reload or restart the session. In Codex CLI or the IDE extension, use `$hibernator` when explicitly selecting a skill. Install the Python CLI separately as described above.

For Claude Code, Gemini CLI and Antigravity, install the canonical skill under their documented user path or use the shared `~/.agents/skills/` location where supported. Copy only the skill folder, not the Hibernator source repository.

### Start from a GitHub link

Open the target project locally in your agent and supply the [canonical Skill URL](https://raw.githubusercontent.com/YellankiKaushik/Hibernator-Skill/main/.agents/skills/hibernator/SKILL.md) or this repository URL. The agent can read the instructions directly. Install the CLI separately and make its executable available in the local terminal. If the host only sees a cloud workspace or a synced mirror, run the CLI in your own terminal against the exact local Git root. When the host cannot present the interactive staging prompt, run the exact stage command yourself.

### Manual prompt for terminal-capable agents

```text
Use the installed Hibernator CLI on this exact project root: <absolute path>.
Create a read-only plan, explain every candidate and warning, and show the full
plan digest. Ask me to approve the exact list before staging. Never type the
terminal approval phrase on my behalf. Stage only after I approve, then show
the HIBERNATOR_REVIEW run folder and private manifest. Explain undo and verify.
Stop and leave all final deletion to me. Never run an installer.
```

See the [Agent Skill installation guide](docs/AGENTS.md) for host-specific details and verification status.

## Testing and performance

Automated move/undo tests use disposable synthetic Git projects; they do not stage personal projects. On Windows/Python 3.13.14, the current local preview passed **160 unittest cases (147 passed, 13 skipped, 0 failed)** and **149 pytest cases (13 skipped, 45 subtests passed)**. The updated saved-plan through post-undo CLI regression also passed on Python 3.11.9 and 3.14.10. Compilation, a fresh isolated `0.3.0a1` wheel install, installed CLI/Skill smoke checks, module hash comparison, and Markdown links passed. Thirteen local platform-specific skips remain unverified. GitHub Actions run #45 passed all 18 jobs for the preview implementation commit; its platform-specific skips and exact counts are in [testing](docs/TESTING.md). See also the documented limits for the fresh Codex Desktop invocation and independent filesystem review.

On the earlier 0.2.0 baseline, a separate Codex Skill session staged and restored six candidates in a disposable project; that historical run does not verify this preview's host invocation. The owner has reported successful direct PowerShell approval, stage, verify, undo, and post-undo verification on a disposable synthetic project; that fixture was not touched during this follow-up. A fresh Codex CLI acceptance attempt for the current Skill could not start its Windows command runner. The installed user-level Skill matches the repository copy, but the default per-user CLI is still 0.2.0 and no `hibernator` command resolves on PATH. For preview testing, use the new isolated 0.3.0a1 executable explicitly; current Codex Desktop invocation remains unverified. The [prior CI run](https://github.com/YellankiKaushik/Hibernator-Skill/actions/runs/50134508218) passed all 18 jobs for its recorded commit; it does not validate this local preview branch. Apple silicon was not validated in that run; see [testing](docs/TESTING.md). Other agent hosts remain unverified. 1K, 10K, 50K and 100K scan measurements and limitations are recorded in [benchmarks/RESULTS.md](benchmarks/RESULTS.md). Run:

```text
python -m unittest discover -v
python -m compileall -q src tests
python -m hibernator --help
python -m hibernator doctor
python -m pip wheel --no-deps --wheel-dir dist .
```

Windows junction and symlink behavior depends on privileges and filesystem; skipped tests are unverified. Staging and undo are not independently certified against every Windows filesystem or concurrent hostile writer. See [testing](docs/TESTING.md), [safety](docs/SAFETY.md), and [troubleshooting](docs/FAQ.md).

## Development policy

Never use a personal project as a cleanup fixture. The owner alone performs final deletion. Publishing, tagging, and package releases require explicit owner authorization. Hibernator uses the standard MIT License.
