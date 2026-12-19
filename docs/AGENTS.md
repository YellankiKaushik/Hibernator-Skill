# Agent Skill setup and verification

Hibernator has one canonical Agent Skill at `.agents/skills/hibernator/SKILL.md`. The Python CLI is installed separately. An agent can invoke `hibernator` from `PATH`, or use the full executable path from the dedicated per-user installation. A virtual environment does not need to be activated when its `hibernator.exe` is called directly.

Do not copy the Hibernator repository into each target project. Install the single skill folder into a host's documented user-level skill directory, or manually ask the agent to invoke the installed CLI. A host that does not list Agent Skills support or local terminal access is not considered compatible.

Official host documentation and discovery behavior were checked on 2026-12-17. Hibernator workflow runtime testing is tracked separately from host-format documentation:

| Host | Documented Skill location and invocation | Hibernator status |
|---|---|---|
| OpenAI Codex | User: `~/.agents/skills/hibernator/SKILL.md`; Desktop Skills selector; CLI/IDE `/skills` or `$hibernator`. | Host documentation, user-skill installation, and separate-session staging/verify/undo runtime on a disposable synthetic project verified. Real-project acceptance is pending. |
| Google Antigravity | App/CLI shared user path: `~/.agents/skills/hibernator/` or `~/.gemini/config/skills/hibernator/`; CLI also has CLI-only paths. Invoke `/hibernator`; reload `/skills reload`. | Host docs verified; Hibernator runtime and installation unverified. |
| Gemini CLI | User: `~/.gemini/skills/` or `~/.agents/skills/`; workspace: `.gemini/skills/` or `.agents/skills/`. `gemini skills install`, `gemini skills list`, `/skills reload`. | Host docs verified; Hibernator runtime and installation unverified. |
| Claude Code | User: `~/.claude/skills/hibernator/SKILL.md`; invoke `/hibernator`. | Host docs verified; Hibernator runtime and installation unverified. |
| Cursor | Official release notes confirm Skills in Editor and CLI with slash-menu invocation; the current documentation URL redirects to another product's docs, so discovery paths are not asserted here. | Release-note support documented; Hibernator installation/runtime unverified. |
| Other terminal agents | No universal discovery path or invocation command. Use an explicit local CLI prompt only when a direct interactive terminal is available. | Unverified unless separately tested. |

## OpenAI Codex

Codex documents `.agents/skills/` for project skills and `~/.agents/skills/` for user-wide skills. Preserve an existing skill as a versioned backup before updating it (PowerShell):

```powershell
$target = Join-Path $HOME '.agents\skills\hibernator'
$source = 'C:\path\to\Hibernator-Skill\.agents\skills\hibernator\SKILL.md'
$live = Join-Path $target 'SKILL.md'
$backup = Join-Path $target 'SKILL.md.pre-hibernator-<version>-<date>.bak'
if (Test-Path -LiteralPath $live) { Copy-Item -LiteralPath $live -Destination $backup }
Copy-Item -LiteralPath $source -Destination $live -Force
```

Use the Skills selector in Codex Desktop and ask **“Use Hibernator on this project.”** In Codex CLI or the IDE extension, explicitly invoke `$hibernator`. Start a new or reloaded session after installing the skill. The Python CLI still has to be installed and available in the terminal.

Codex's official Skill guidance documents these locations and selectors: [Build skills](https://developers.openai.com/codex/skills/). On 2026-12-17, a separate live Codex session discovered and invoked the installed Skill on a disposable synthetic project. The owner later reported a direct PowerShell stage, verify, undo, and post-undo identity/fingerprint check on another disposable project; the protected requirements file remained, orphan bytecode stayed blocked, and no content was permanently deleted. Fresh invocation of the current Skill in Codex Desktop and personal-project behavior remain unverified. The exact-plan phrase must be typed by the owner in a direct terminal; a chat “yes” or a host permission prompt does not replace that terminal check. On Windows, manual deletion in File Explorer may move files to the Recycle Bin, so storage may not be reclaimed until the owner permanently removes them. Hibernator never empties it.

## Claude Code

Claude Code documents `.claude/skills/hibernator/SKILL.md` for a project and `~/.claude/skills/hibernator/SKILL.md` for a user-wide skill. Copy the canonical `SKILL.md` into the corresponding host folder. Reload or restart Claude Code, then ask “Use Hibernator on this project” or invoke `/hibernator`.

Official documentation: [Claude Code Skills](https://code.claude.com/docs/en/skills). Hibernator has not been runtime-tested in Claude Code.

## Gemini CLI

Gemini CLI documents `.agents/skills/` as a workspace and user-scope alias. Install from a local checkout or repository and list skills:

```text
gemini skills install https://github.com/YellankiKaushik/Hibernator-Skill --path .agents/skills/hibernator --scope user
gemini skills list
```

The CLI also supports local-source installation. Start a new session or use `/skills reload`, then request Hibernator. Official documentation: [Gemini CLI Agent Skills](https://geminicli.com/docs/cli/skills/). Hibernator has not been runtime-tested in Gemini CLI.

## Google Antigravity

Antigravity App, IDE and CLI document workspace skills under `.agents/skills/<name>/`. App and CLI global locations include `~/.agents/skills/` and `~/.gemini/config/skills/`; CLI also reads `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/`, which the App does not read. Copy the canonical folder into the desired user path, then invoke `/hibernator`; the CLI reload command is `/skills reload`. See [Antigravity Skills](https://antigravity.google/docs/skills/) for per-surface paths.

Official documentation: [Antigravity Skills](https://antigravity.google/docs/skills/). Hibernator has not been runtime-tested in Antigravity.

## Cursor

Cursor's official release notes document Agent Skills support. The Cursor skills documentation URL currently redirects to a different product's documentation, so Hibernator's current Cursor discovery path cannot be verified from an authoritative Cursor page. Cursor installation and invocation are therefore **unverified**. Try a single user-level skill copy only if your installed Cursor version lists Agent Skills; otherwise use the manual CLI invocation below. Do not infer host support from the filename `SKILL.md` alone.

Official evidence: [Cursor 2.4 release notes](https://cursor.com/changelog/2-4). No Hibernator Cursor test has been performed.

## Other terminal-enabled agents

For hosts without documented Agent Skill discovery, manually ask the agent to run the CLI only if its local terminal can reach the selected project and provide a direct interactive approval terminal. The agent may scan and present a plan, but must stop before `stage` if the CLI cannot present the prompt to the owner. If not, the owner can run `hibernator scan`, `hibernator plan`, and `hibernator stage` in a local terminal themselves. `retire` creates a read-only retirement report, not a staging plan.

```text
Use the installed Hibernator CLI on the exact project root <absolute path>.
Create a read-only plan and show all candidates, warnings, estimated logical
bytes, and the full digest. Ask me to approve the exact plan. Never type the
terminal approval phrase for me. If I approve, stage only through the CLI's
interactive prompt, then show the HIBERNATOR_REVIEW run path and private
manifest. Explain verify and undo. Never delete staged content or run installers.
```

Hibernator has not been runtime-tested with other hosts. A manual prompt is a user instruction, not proof that a host enforces filesystem scope or human presence.

## Verify and package the skill

```text
hibernator doctor
hibernator --help
```

The wheel includes the canonical `.agents/skills/hibernator/SKILL.md`. Review the packaged file and confirm the installed host lists it before relying on implicit invocation. Never let an AI agent type the `STAGE <digest>` terminal approval on the owner's behalf.
