# Install Hibernator

Hibernator has a Python CLI and one canonical Agent Skill at `.agents/skills/hibernator/SKILL.md`. Install the CLI once for your user and the Skill in the agent's user directory. You do not need to clone Hibernator into each target project.

## Windows user installation

Use Python 3.10+ and Git. Set `$repo` to the checkout. Choose a new install path; the commands stop if it already exists and do not change PATH.

```powershell
$repo = 'C:\path\to\Hibernator-Skill'
$installRoot = Join-Path $env:LOCALAPPDATA 'Programs\Hibernator'
if (Test-Path -LiteralPath $installRoot) { throw 'Choose another install folder; existing files were left untouched.' }
py -3 -m venv $installRoot
& (Join-Path $installRoot 'Scripts\python.exe') -m pip install $repo
$hibernator = Join-Path $installRoot 'Scripts\hibernator.exe'
& $hibernator --version
& $hibernator doctor --format json
& $hibernator --help
```

Call the executable by its full path from any project directory. To type `hibernator` without a full path, add `$installRoot\Scripts` to your **user** PATH yourself, then open a new terminal. Hibernator does not change PATH.

## Install the Codex Skill

Codex discovers user skills under `$HOME/.agents/skills`. Copy only the canonical Skill, not the Hibernator repository. Preserve any existing skill before updating it:

```powershell
$skillDir = Join-Path $HOME '.agents\skills\hibernator'
$source = Join-Path $repo '.agents\skills\hibernator\SKILL.md'
New-Item -ItemType Directory -Force -Path $skillDir | Out-Null
$live = Join-Path $skillDir 'SKILL.md'
if (Test-Path -LiteralPath $live) {
  $backup = Join-Path $skillDir ('SKILL.md.backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.bak')
  Copy-Item -LiteralPath $live -Destination $backup
  Get-FileHash -Algorithm SHA256 -LiteralPath $backup
}
Copy-Item -LiteralPath $source -Destination $live -Force
Get-FileHash -Algorithm SHA256 -LiteralPath $live
```

Start a new Codex session if the Skill does not appear. Invoke `$hibernator` or ask “Use Hibernator on this project.” The owner must type the plan digest in a direct interactive terminal; if the host cannot provide that prompt, the agent stops before staging.

## Other agent hosts

Host documentation and Hibernator runtime testing are separate. Codex is the only host with a completed Hibernator runtime test; the test used a disposable synthetic project. Real-project acceptance and other host runtimes remain unverified.

| Host | Documented discovery and invocation | Hibernator status |
|---|---|---|
| OpenAI Codex | `$HOME/.agents/skills/hibernator/SKILL.md`; select/mention `hibernator` or `$hibernator`. | User Skill installation and a prior separate-session synthetic runtime are verified. Owner-operated terminal stage/verify/undo is now reported complete on a disposable synthetic project. Fresh invocation of the current Skill from Codex Desktop and personal-project behavior remain unverified. |
| Google Antigravity | App/CLI: `~/.agents/skills/` or `~/.gemini/config/skills/`; `/hibernator`; CLI reload `/skills reload`. IDE global paths differ. | Docs verified; install/runtime unverified. |
| Gemini CLI | `~/.gemini/skills/` or `~/.agents/skills/`; check discovery with `/skills list`, then ask Gemini to use Hibernator on the exact local Git root. Gemini prompts for Skill activation; staging still requires the owner to enter the exact digest in the Hibernator terminal. Supports `gemini skills install`. | Docs verified; install/runtime unverified. |
| Claude Code | `~/.claude/skills/hibernator/SKILL.md`; `/hibernator`. | Docs verified; install/runtime unverified. |
| Cursor | Release note documents Agent Skills in Editor/CLI and slash-menu invocation; exact discovery path is not established there. | Docs partially verified; install/runtime unverified. |
| Other terminal agents | No common discovery path; use manual CLI instructions only with a direct owner prompt. | Unverified. |

Official references: [Codex](https://developers.openai.com/codex/skills/), [Antigravity](https://antigravity.google/docs/skills/), [Gemini CLI](https://geminicli.com/docs/cli/skills/), [Claude Code](https://code.claude.com/docs/en/skills), [Cursor release notes](https://cursor.com/changelog/2-4).

## Linux and macOS

GitHub Actions exercises installation and synthetic staging tests on Ubuntu and macOS 15 Intel. The live agent acceptance used Windows. See [testing](TESTING.md) for the validated matrix and remaining platform limits.

```sh
python3 -m venv ~/.local/opt/hibernator
~/.local/opt/hibernator/bin/python -m pip install /path/to/Hibernator-Skill
~/.local/opt/hibernator/bin/hibernator --version
~/.local/opt/hibernator/bin/hibernator doctor
```

## Troubleshooting

- **Command not found:** call the full executable path or add its Scripts folder to your user PATH and open a new terminal.
- **Skill missing in Codex:** check `$HOME/.agents/skills/hibernator/SKILL.md` and start a new session.
- **Wrong version:** use `doctor --format json` with the exact executable and inspect `python_executable`, `package_path`, and `console_script`.
- **No interactive terminal:** do not approve in chat. Run `stage --plan` locally and type the exact `STAGE <full-plan-digest>` phrase yourself.
- **Stale plan or refusal:** stop and create a fresh read-only plan after resolving the reported change or collision.
