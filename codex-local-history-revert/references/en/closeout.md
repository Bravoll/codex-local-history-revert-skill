# Phase two: archive and then close the recovery case

Technical success is not operational closure. After the operator restarts Codex, visually verifies the chosen outcome, and exits the first wizard, if used, with `Q`, the responsible agent launches the second script from the **separate operational chat**. No action is taken if the operator chose to retain material, verification is pending, the wizard is still running, or the case lacks this version's ownership marker.

## Select the cleanup scope

- SQLite only: pass `--work $CASE` and close the wizard normally. JSONL only: pass `--source-work $OUT`; do not invent wizard output. If both tools ran, pass **both** for one audit and one confirmed manifest.
- Combined cleanup cross-checks the same thread, original paths, target and retained turns, and prefix fingerprint. The inventory can include the original JSONL backup, rehearsal prefix, ownership receipt, plan/state, and proven `.previous` or reconciled `.staged` sidecars. It excludes the active rollout, live SQLite/WAL and state index. Stop on missing ownership, incomplete disposition, drift or a live write handle.
- Retain only redacted process context in the responsible Agent's **private operations record**. JSONL and combined purges require a verified `ops-thread:<thread>/<record>` locator. Read back the recorded boundaries, checksums, disposition and inventory; never archive the original conversation or recoverable copies to that record. Use terminal output, not a second local audit file. Retain recovery material unless the exact deletion, including the last local restore point, is approved. Cleanup covers only case-managed artifacts, not physical erasure or independent backups.

```powershell
$parts = @('--source-work', $OUT)
# For a combined case, add: $parts += @('--work', $CASE)
python -I -B $L readback @parts --observation $OBSERVATION
python -I -B $L preview @parts --observation $OBSERVATION
# Run only against the authorized manifest, after reading back the private Agent record:
python -I -B $L purge @parts --observation $OBSERVATION --archive-ref $OPS_REF --archive-digest $ARCHIVE_DIGEST --confirm $PREVIEW_TOKEN --remove-last-restore-point
```

1. **Pick the disposition.** Use `client-and-db-confirmed` for applied and checked results, `operator-verified-rollback` after a visually checked rollback, or `not-applied` for a reconciled operation known not to have committed. Never send a message to the repaired thread to test it.
2. **Read back and archive.** `lifecycle.py readback` prints the applicable redacted source and/or SQLite timeline and recovery fingerprints and `archive_digest`. The agent saves that evidence in a durable incident or agent work record and reads the record back. Keep a verified `ops-thread:<thread>/<record>` locator (the legacy SQLite-only route also accepts `incident-record:<id>`). The script checks the locator shape and digest, not whether the platform actually saved the record; the agent must check this independently. Do not write phase-two output to another dedicated local log.
3. **Preview and obtain approval.** `preview` lists the exact managed directory, relative files, sizes, hashes and confirmation token without deleting anything. Disclose that the manifest includes the **last local restore point**. Approval to revert is not approval to delete restore points or phase-one logs. If the displayed exact manifest was explicitly approved in the plan and remains unchanged, do not ask again. Respect a later hold.
4. **Execute and observe exit.** Launch `purge` from outside the case directory. It regenerates the manifest, verifies the archived digest and removes only listed managed case data: snapshots, rehearsals, restore points, phase-one audit, state, plan and known sidecars. It emits events and exit status to the agent terminal; no second log file. The original store, source log, repository, installed skill and separately saved archive are excluded. This is direct deletion, not Recycle Bin; do not use it when the operator only authorizes recoverable removal. Do not retry a partial or uncertain deletion.
5. **Close inline.** In the current assistant reply, report the time sequence, cause, exact repair, UI/DB validation, archive locator, actual deleted count and bytes, restore capability lost or retained, and any failures. Say “operationally closed” only after confirmed cleanup. Do not add a record to the target development chat.

## Inline Markdown template

```markdown
## Incident closure: <thread>
- Technical result: <removed and retained turns>; UI / SQLite evidence: <result>.
- Recovery: <diagnosis → rehearsal → apply or rollback → reopen and verify>.
- Agent record: <durable locator>; evidence digest: <archive_digest>.
- Closeout: <N files removed / deferred / partial>; <last checkpoint removed with approval / retained>.
- Boundaries: no new messages in the repaired thread, no project edits, no physical-erasure claim.
```
