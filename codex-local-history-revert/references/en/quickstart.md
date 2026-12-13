# For agents starting with the GitHub link

## Pick the actual execution host

Only install with authorization. Reading GitHub does not authorize real history access, repair, or messaging. Verify that the terminal and files belong to the Windows machine holding the session. Check destination paths, links, space and permissions. Without access to that machine, stop at instructions; do not upload live logs.

Select a reviewed full commit SHA from GitHub history and inspect the owner, instructions and scripts. Do not run directly from a floating `main`. When the release publishes an independent SHA-256, compare against it. A locally computed hash alone is a receipt, not publisher verification. Use a new staging directory.

## Windows PowerShell: download, extract and install

Check the [current Codex documentation](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) and installed host. Use `$HOME\.agents\skills` for user scope or `.agents\skills` in the operations repository for repo scope. Use `$CODEX_HOME\skills` only if the actual legacy/custom installation discovers it. Do not install duplicate copies of the same name. Set `$stage` to a verified empty maintenance directory first.

```powershell
$repo = 'https://github.com/Bravoll/codex-local-history-revert-skill'
$rev = '<reviewed 40-character commit SHA>'
# $stage: a verified empty maintenance directory outside the target session store
$zip = Join-Path $stage 'source.zip'
$unpacked = Join-Path $stage 'unpacked'
Invoke-WebRequest -Uri "$repo/archive/$rev.zip" -OutFile $zip
Get-FileHash -LiteralPath $zip -Algorithm SHA256
Expand-Archive -LiteralPath $zip -DestinationPath $unpacked
$src = Join-Path (Join-Path $unpacked "codex-local-history-revert-skill-$rev") 'codex-local-history-revert'

# Alternative to downloading the ZIP:
# git clone -- $repo (Join-Path $stage 'checkout')
# git -C (Join-Path $stage 'checkout') checkout --detach $rev
# $src = Join-Path (Join-Path $stage 'checkout') 'codex-local-history-revert'

# Choose exactly one root after checking the installed host's discovery rules:
$skillRoot = Join-Path $HOME '.agents\skills'
# For this repository only: $skillRoot = Join-Path $verifiedOperationsRepo '.agents\skills'
$dest = Join-Path $skillRoot 'codex-local-history-revert'
if (-not (Test-Path -LiteralPath (Join-Path $src 'SKILL.md') -PathType Leaf)) { throw 'Wrong archive layout' }
if (Test-Path -LiteralPath $dest) { throw 'Skill already exists; inspect before replacing' }
New-Item -ItemType Directory -Force -Path $skillRoot | Out-Null
Copy-Item -LiteralPath $src -Destination $dest -Recurse -ErrorAction Stop
if (-not (Test-Path -LiteralPath (Join-Path $dest 'SKILL.md') -PathType Leaf)) { throw 'Installed folder is nested incorrectly' }
```

On the same host and in the chosen scope, find the skill in the Codex selector (or `/skills` in CLI) and confirm its path. If absent, verify nesting, working directory, disabled settings and duplicate names; reload or restart and retry. A local agent without automatic skill discovery can explicitly read the inner `SKILL.md` and follow its local references; that is not a verified selector installation.

```powershell
python -I -B (Join-Path $dest 'scripts\selftest_rollout_tail.py')
python -I -B (Join-Path $dest 'scripts\selftest.py')
python -I -B (Join-Path $dest 'scripts\selftest_lifecycle.py')
```

If a published revision lacks the first script, it predates source-tail support. Passing synthetic tests does not prove compatibility with a live store.

## First use, restart and handoff

> Use $codex-local-history-revert to locate the messages I specify. First show a case-specific read-only plan. Do not edit the originals or send test messages before my approval.

Follow [case planning](preflight.md) and [commands](tools.md). The rehearsal helper writes copies only; after approval and client shutdown, the [live rollout tool](live-source.md) performs the replacement. Both stages retain their safety checkpoints. Before exiting Codex, save the case ID, already approved scope, next checkpoint, recovery materials and fingerprints in the authorized operations record. After reconnect, read back state and resume only uncompleted actions. Never replay a mutation blindly or open/post to another chat without permission.

Report the result inline in the original request conversation per [closeout](closeout.md). If the user wants to continue elsewhere, include a redacted handoff that they can copy; do not forward automatically:

```text
Case: … | Skill revision: … | State: verified / rolled back / not applied / awaiting check
Approved scope and observed result: … | Evidence locator and digest: …
Restore points: retained / cleaned under exact approval | Next safe action or stop reason: …
```
