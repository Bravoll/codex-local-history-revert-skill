# Tools and Windows quick start

Install the single skill folder in the verified `$CODEX_HOME\skills` (or `$HOME\.codex\skills` when unset), reopen Codex and invoke `$codex-local-history-revert`. Use Python 3.11+ standard library and Windows PowerShell 5.1+ or PowerShell 7. Prefer the verified non-system volume. No pip, admin, model invocation or network connection is required by the scripts. Normal Windows execution policy still applies.

## Phase one: initialize and repair

Run from the installed skill folder. Use a **new** incident folder under an existing maintenance parent on the non-system disk. Substitute real verified paths, IDs and retained prefix values before running:

```powershell
$G = '.\scripts\revert_guard.py'
$L = '.\scripts\lifecycle.py'
$CASE = 'G:\Codex-revert-cases\codex-revert-example'
python -I -B .\scripts\selftest.py
python -I -B .\scripts\selftest_lifecycle.py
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
# Execute the next command only after durable archive readback and separate irreversible approval.
python -I -B $L purge --work $CASE --observation $OBSERVATION --archive-ref $ARCHIVE_REF --archive-digest $ARCHIVE_DIGEST --confirm $PREVIEW_TOKEN --remove-last-restore-point
```

The terminal acts as the phase-two audit stream. It creates no standalone log; the transient operator lock is not a log. Capture the terminal output and exit status in the current agent history. `purge` deletes the complete allowlisted managed case, phase-one logs and last local restore point included. It does not delete anything if archive evidence or preview changes. For pre-v1.1 cases, no automatic adoption or purge; continue with a reviewed manual inventory and current authorization. See [closeout.md](closeout.md) for inline incident-report closure.
