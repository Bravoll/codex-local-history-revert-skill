# Tools and Windows quick start

Follow the [installation quick start](quickstart.md), verify discovery, then invoke `$codex-local-history-revert`. Use Windows, Python 3.11+ and PowerShell 5.1+ or 7. The scripts need no admin, pip, or network; normal execution policy applies.

## Preflight: locate and rehearse the rollout

Follow [identification and checklist](preflight.md) to establish the three IDs and one mapped file. `inspect` is read-only; `stage` writes isolated rehearsal copies only. Set `$OUT` to a new directory under a verified maintenance parent, outside Codex roots, the project, the repository and the SQLite case. Verify writable space for both full and prefix copies.

```powershell
$R = '.\scripts\rollout_tail.py'
python -I -B $R inspect --jsonl $JSONL --thread $THREAD --turn $TURN --keep $KEEP
# Set SOURCE_SHA / BYTES / PREFIX_SHA from the reviewed result; OUT must not exist.
python -I -B $R stage --jsonl $JSONL --thread $THREAD --turn $TURN --keep $KEEP --out $OUT --source-sha256 $SOURCE_SHA --keep-bytes $BYTES --prefix-sha256 $PREFIX_SHA
```

Outputs: `original.jsonl`, `rehearsal-prefix.jsonl` and `boundary.json`. Only verified copies get the final boundary record; stop on partial output and protect the copies. The helper only handles a recognized, terminal single-turn suffix with an explicit retained predecessor and target markers. Never loosen classification to force an unknown rollout through. Use a `codex-revert-…` name for `$OUT`. A successful stage writes the `source-stage.json` ownership receipt. Pass `--source-work $OUT` explicitly during phase two to include source recovery artifacts.

After staging, use [live rollout application and undo](live-source.md) for the approved source replacement. The following commands are only for a verified stale SQLite projection.

## Phase one: initialize and repair

Run from the installed skill folder. Use a **new** incident folder under an existing maintenance parent on the non-system disk. Substitute real verified paths, IDs and retained prefix values before running:

```powershell
$G = '.\scripts\revert_guard.py'
$L = '.\scripts\lifecycle.py'
$CASE = 'G:\Codex-revert-cases\codex-revert-example'
python -I -B .\scripts\selftest.py
python -I -B .\scripts\selftest_lifecycle.py
python -I -B .\scripts\selftest_rollout_tail.py
python -I -B $L init-case --work $CASE
python -I -B $G inspect --db $HISTORY --jsonl $JSONL --thread $THREAD --work $CASE
python -I -B $G snapshot --db $HISTORY --jsonl $JSONL --thread $THREAD --work $CASE
python -I -B $G plan --db $HISTORY --jsonl $JSONL --thread $THREAD --work $CASE --turn $TURN --keep $KEEP --prefix-bytes $BYTES --prefix-lines $LINES
& .\scripts\Start-Revert.ps1 -CaseDir $CASE
```

`$HISTORY` points to the verified live `thread_history_1.sqlite`, `$JSONL` to its mapped rollout, `$THREAD / $TURN / $KEEP` are thread, removed turn and retained predecessor UUIDs. `$BYTES / $LINES` are the independently verified already-truncated prefix. `inspect` works from a temporary stable snapshot; `snapshot` consolidates committed WAL into a copy; `plan` rehearses off the live files. Never trim the source merely to satisfy preflight.

The wizard selects Chinese or English from the system UI language. With the client closed, use `A` + `APPLY <turn UUID>`. Reopen the client without sending a message; after visual confirmation press `S` + `PASS <turn UUID>`. If repair failed, close again and use `F` + `ROLLBACK <turn UUID>`. `R` reconciles a pending checkpoint; `Q` closes the first wizard and flushes its last audit event. Do not override a stale writer lock without checking the process.

## Phase two: start after the operator restarts and verifies Codex

Run in the responsible agent's terminal, outside the case directory. Choose the correct observation: `client-and-db-confirmed`, `operator-verified-rollback` or `not-applied`.

```powershell
python -I -B $L readback --work $CASE --observation $OBSERVATION
python -I -B $L preview --work $CASE --observation $OBSERVATION
# Execute only after durable archive readback and explicit approval of this exact deletion manifest.
python -I -B $L purge --work $CASE --observation $OBSERVATION --archive-ref $ARCHIVE_REF --archive-digest $ARCHIVE_DIGEST --confirm $PREVIEW_TOKEN --remove-last-restore-point
```

The terminal acts as the phase-two audit stream. It creates no standalone log; the transient operator lock is not a log. Capture the terminal output and exit status in the current agent history. `purge` deletes the complete allowlisted managed case, phase-one logs and last local restore point included. It does not delete anything if archive evidence or preview changes. For pre-v1.1 cases, no automatic adoption or purge; continue with a reviewed manual inventory and current authorization. See [closeout.md](closeout.md) for inline incident-report closure.
