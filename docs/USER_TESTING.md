# Synthetic demonstration and owner acceptance

Automated move/undo tests use disposable synthetic Git projects. The owner has reported completing direct PowerShell approval, stage, verification, undo, and post-undo verification on a disposable synthetic project: one 261-byte `.pyc` was staged and restored; its final identity and fingerprint matched; a 44-byte `requirements.txt` stayed present; orphan bytecode remained blocked; and no files were permanently deleted. This follow-up did not touch that fixture. The reported run does not verify fresh Codex Desktop Skill discovery or personal-project behavior. Keep any further acceptance on a new disposable fixture; never point a test at this Hibernator development repository or a personal project.

## 1. Install in a unique isolated environment (Windows PowerShell)

From the Hibernator checkout:

```powershell
py -3 --version
git --version
$hibernatorEnv = Join-Path $env:LOCALAPPDATA ("Programs\Hibernator\acceptance-" + [guid]::NewGuid().ToString('N'))
py -3 -m venv $hibernatorEnv
$py = Join-Path $hibernatorEnv 'Scripts\python.exe'
$cli = Join-Path $hibernatorEnv 'Scripts\hibernator.exe'
& $py -m pip install .
& $cli doctor --format json
& $cli --version
```

Use the same Python interpreter for commands below, or activate the environment. The package installation may require access to the build dependency index; scanning, planning, staging and recovery work locally.

## 2. Create a disposable synthetic Git project

```powershell
$case = Join-Path $env:TEMP ('hibernator-demo-' + [guid]::NewGuid().ToString('N'))
$project = Join-Path $case 'project'
$evidence = Join-Path $case 'evidence'
$plan = Join-Path $evidence 'plan.json'
New-Item -ItemType Directory -Path $project, $evidence, "$project\src", "$project\node_modules\pkg", "$project\.next\cache" | Out-Null
[IO.File]::WriteAllText("$project\package.json", '{"name":"hibernator-demo","dependencies":{"pkg":"1.0.0","next":"14.0.0"}}')
[IO.File]::WriteAllText("$project\package-lock.json", '{"name":"hibernator-demo","lockfileVersion":3,"packages":{"":{"name":"hibernator-demo","dependencies":{"pkg":"1.0.0","next":"14.0.0"}},"node_modules/pkg":{"version":"1.0.0"},"node_modules/next":{"version":"14.0.0"}}}')
[IO.File]::WriteAllText("$project\next.config.js", 'module.exports = {};')
[IO.File]::WriteAllText("$project\src\app.js", 'console.log("synthetic source");')
[IO.File]::WriteAllText("$project\node_modules\pkg\package.json", '{"name":"pkg","version":"1.0.0"}')
[IO.File]::WriteAllText("$project\node_modules\pkg\index.js", '// synthetic dependency')
[IO.File]::WriteAllText("$project\.next\cache\build.bin", 'synthetic cache bytes')
[IO.File]::WriteAllText("$project\.env.local", 'LOCAL_SETTING=demo')
[IO.File]::WriteAllText("$project\local-notes.txt", 'synthetic local note')
[IO.File]::WriteAllText((Join-Path $case 'outside-sentinel.txt'), 'outside sentinel')
git -C $project init -q
git -C $project config user.name 'Hibernator Demo'
git -C $project config user.email 'hibernator-demo@example.invalid'
git -C $project config maintenance.auto false
git -C $project add package.json package-lock.json next.config.js src/app.js
git -C $project commit -qm 'Synthetic Hibernator demo'
```

The committed source/manifests are protected. `.env.local` is secret-like and protected. `local-notes.txt` is unknown and for review. The dependency and framework cache directories are synthetic test data.

## 3. Create and review the plan

```powershell
& $cli scan --project $project --format json
& $cli plan --project $project --output $plan --format json
Get-Content $plan
```

Confirm the exact project root, full digest, candidate paths, sizes, warnings, and recovery hints. Expected synthetic candidates include `node_modules` and `.next/cache`; the npm version metadata must match. The CLI should warn that matching lockfile versions do not prove package files were never locally edited. `.env.local` must be `KEEP`, and `local-notes.txt` must not be staged.

## 4. Approve and stage the synthetic candidates

Run in an interactive PowerShell terminal:

```powershell
& $cli stage --plan $plan
```

The CLI revalidates and prints the exact candidate list and plan digest. Type `STAGE <full-digest>` yourself only for this disposable fixture. The output reports `HIBERNATOR_REVIEW/<run-id>`, a private transaction manifest outside the project, staged logical bytes, and zero reclaimed bytes.

Git may report `HIBERNATOR_REVIEW` as untracked. If the project's existing ignore rules match directories such as `node_modules/` inside the run, Git may hide those staged descendants and omit the review folder from status. Hibernator does not change `.gitignore` or Git excludes; use `git check-ignore -v <review-path>` to inspect the effective rule.

Inspect the moved paths:

```powershell
$run = Get-ChildItem "$project\HIBERNATOR_REVIEW" -Directory | Select-Object -First 1
Get-ChildItem $run.FullName -Recurse -File | Select-Object FullName,Length
Test-Path "$project\src\app.js"
Test-Path "$project\.env.local"
Test-Path "$project\local-notes.txt"
```

The relative folder structure under the run directory must match the plan. Source, secret placeholder, and local note remain at their original paths.

## 5. Verify and undo

Copy the exact private manifest path printed by `stage`:

```powershell
$manifest = '<private manifest path printed by stage>'
& $cli verify --report $manifest --format json
& $cli status --project $project
& $cli undo --report $manifest --format json
```

Verify should report each staged directory intact. Undo should report `UNDONE`, restore the original relative paths, and leave the review folder and audit record in place. Check that all original files are restored and `git -C $project status --short` lists only the original untracked synthetic files.

## 6. Recovery record after owner deletion (synthetic only)

For a separate disposable run, make a fresh plan and stage it again. Then, only in the synthetic fixture, use File Explorer to delete that run folder manually. Keep the external private manifest. Run:

```powershell
& $cli verify --report $manifest --format json
& $cli restore --project $project --dry-run --format json
```

`verify` should report missing staged entries while the private record remains. Restore output gives dependency suggestions only. It does not recover unique data or execute installers. Do not use a command-line deletion to simulate the owner's final action.

## 7. Optional later personal-project evaluation (not performed)

Perform this only after reviewing the synthetic results and deciding to accept the new staging behavior. Use a backed-up inactive project you own. Do not use an active project or this Hibernator repository. The procedure starts read-only and is designed to stage one small, understood candidate and immediately undo it.

1. Choose the exact Git root and create an evidence folder outside it. Confirm the evidence path is not under the project.
2. Record `git status --porcelain=v1 --untracked-files=all` and hashes of a few important tracked files, manifests, and secrets by path (hash values only; never print secret contents).
3. Run `doctor`, `scan --project ROOT --format json`, and `plan --project ROOT --output PLAN --format json`. Keep the plan outside the project. `retire` produces a separate read-only retirement report.
4. Read every classification and warning. Exclude any candidate containing local patches, irreplaceable files, data, or uncertainty. If none is clearly safe to stage, stop; do not broaden rules.
5. Review the complete candidate path list, exact root, logical byte estimate, lockfile recovery evidence, and digest. Do not stage a large multi-candidate plan for the first real acceptance.
6. If you choose to proceed, run `stage --plan PLAN` in your own interactive terminal and type the exact digest yourself. Stop if the CLI reports a stale plan, changed Git state, collision, link, reparse point, hard link, or boundary.
7. Open `HIBERNATOR_REVIEW/<run-id>` in File Explorer and inspect its contents. Confirm tracked source, secrets, local notes, lockfiles, Git metadata, and outside sentinels remain unchanged.
8. Run `verify --report MANIFEST`, then `undo --report MANIFEST` before any manual deletion. Confirm the original candidate path is restored and verify its integrity again.
9. Compare the recorded hashes and Git status with the pre-test values. Record OS, filesystem, Python/Git versions, command outputs, skips, and usability feedback without sharing private paths or secrets.
10. Keep final deletion out of the first acceptance run. After a successful undo, a later approved staging run can prepare files for your manual deletion. If you delete a review folder in Windows File Explorer, it may go to the Recycle Bin; disk space may not be reclaimed until you permanently remove those contents yourself. Hibernator never deletes staged files or empties the Recycle Bin.

## Expected limits

Moving files does not save disk space. Logical bytes are file-length totals rather than allocated disk blocks. Concurrent editors or build tools can invalidate a plan. Platform-specific junction, reparse-point, and permission tests may skip and remain unverified. Never read a passing test as proof for every filesystem or adversarial race.
