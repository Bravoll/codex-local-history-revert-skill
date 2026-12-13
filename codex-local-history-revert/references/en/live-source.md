# Apply and undo the live rollout cut (Windows NTFS)

Prefer native revert. Use this only when native revert is unavailable and the user approved the verified offline case. JSONL and SQLite are **not one transaction**. The tool performs the authorized file replacement, not authorization, forced shutdown, restart or deletion of recovery points. It never writes SQLite.

1. Stage the case with the [rollout commands](tools.md). The distinct `$OUT` directory must contain `boundary.json`, `original.jsonl` and the exact rehearsal prefix. Include these paths, the live parent’s `.codex-revert-*.staged / .previous` files, the SQLite plan and the reverse ordering in the approval checklist. Allocate space for replacement and rollback. The [closeout script](closeout.md) includes owned sidecars only when `--source-work $OUT` is explicitly passed.
2. Ensure the operator exits Codex, ChatGPT and all history writers normally and no one restarts them. Run from an independent terminal or agent execution channel that survives the exit; if connectivity depends on Codex, give the operator the prepared command in that terminal, not instructions to edit JSONL. Never force-close or bypass permissions. The tool requires this host, local NTFS, a verified paginated `state_5.sqlite` mapping and the exact original history tail projection. Unsupported layouts stop.
3. Run only the command applicable to the current phase, not the entire block. `prepare` binds host, paths, turns and fingerprints; the exact confirmation strings bind actions to that plan. After application, check `applied` and `live=prefix` before continuing with the approved projection and restart verification.

```powershell
$LIVE = '.\scripts\rollout_live.py'
python -I -B $LIVE prepare --work $OUT --jsonl $JSONL --history-db $HISTORY
python -I -B $LIVE status --work $OUT
# $APPLY and $ROLLBACK are the complete strings printed by prepare.
python -I -B $LIVE apply --work $OUT --confirm $APPLY
python -I -B $LIVE status --work $OUT
# Invoke only when status reports a pending transition and every writer is closed again.
python -I -B $LIVE reconcile --work $OUT
# Invoke only if rollback is authorized and the original SQLite projection is intact/restored.
python -I -B $LIVE rollback --work $OUT --confirm $ROLLBACK
```

The tool excludes writer handles, rechecks the live fingerprint, flushes a sibling replacement, then calls [Windows ReplaceFileW](https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-replacefilew) with a same-volume previous-file backup and without ignoring ACL errors. It does not delete the original in advance. It checks byte count, lines and SHA-256 for the new live file and the previous copy. Errors may leave a pending or partial state, so run `status` first; from a quiet host, `reconcile` records the observed result without replaying the write. For missing, changed, partial or unknown files, keep writers closed, retain all copies and stop rather than retrying blindly.

**Undo in reverse order:** If SQLite was not changed and the live source still matches the approved prefix, this tool can undo the source cut. If the adapter changed SQLite and remains in its rollback phase, restore that projection first while the prefix still exists, then restore JSONL. If SQLite was finalized, an undo is unsupported, or new work appeared, preserve recovery points and re-plan rather than promising an automatic undo. Verify both layers and the reopened UI without sending a test message.
