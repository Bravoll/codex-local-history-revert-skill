# Codex Local History Revert Skill

[简体中文](README.md)

**New here?** Start with [download, install, verify, and hand off](codex-local-history-revert/references/en/quickstart.md).

Recover **local Codex conversations on Windows** from a user-selected message range. Verify the JSONL boundary first, then diagnose SQLite projection only if the client still shows stale history.

## Why I built this: Dot unexpectedly took over and polluted my local session

After a Codex desktop update and restart, Dot reconnected. I did not expect it to pick up the old task, but it sent a connectivity test into the local development session I was using. That message was not part of the project or context I wanted the next model to see. The frustrating part: a usage limit stopped the model from even saying “received,” yet the test and failed turn were already in the conversation history. Trimming the JSONL tail did not remove the turn from the client, even after a restart, because SQLite still held the stale record. I wanted that turn gone without abandoning the session or losing earlier work.

This was one observed incident, not a claim that every update triggers it or that the update caused the takeover. The skill addresses recovery and verification, not blocking Dot. Prevention requires a clear rule: do not start or write to a development chat without current, explicit authorization for that chat.

## What problem does it solve?

A failed Codex turn can still be persisted. For paginated history, the JSONL rollout and the SQLite history projection are separate: removing a turn from the source log does not guarantee that the client has stopped displaying the stale SQLite entry. Deleting the last few lines, replacing the whole database, or discarding its WAL may destroy history you meant to keep.

The skill first checks whether a native revert is appropriate. It offers a narrow offline adapter **only when the clean JSONL prefix has been independently verified, the projection still points to an old end, and the exact stale turn is the latest one**. The adapter snapshots and rehearses on a copy before an operator confirms a targeted SQLite transaction. Client verification comes before optional audit archiving and cleanup.

| Evidence | Recommended route |
| --- | --- |
| The source log is intact and you want to revert from an exact turn | Prefer the locally supported native operation, such as [App Server Revert](https://learn.chatgpt.com/docs/app-server#revert-thread-history) for compatible paginated history. |
| A verified clean JSONL prefix conflicts with the stale last SQLite turn | Snapshot and rehearse; apply only if all safeguards pass. |
| Later valid work exists, the boundary or path is uncertain, or the client is still writing | Stop rather than guessing, deleting a middle turn, or overwriting the database. |

Currently this project targets Codex only. It is an independent tool, not an official Codex recovery utility or a general-purpose SQLite repair tool. **It does not handle project files, Git, cloud conversations, account memory, or physical erasure. It changes a live rollout only after scoped approval and offline validation; it does not send messages.**

## Install and run a smoke test

**Requirements:** Windows, Python 3.11+ (standard library only), and Windows PowerShell 5.1+ or PowerShell 7. No pip or administrator privileges are required. The write adapter targets an observed paginated-history layout and stops on unexpected schemas or files. Synthetic tests do not establish compatibility with every live installation.

1. Download or clone the repository. Locate the inner `codex-local-history-revert/` directory whose top level contains `SKILL.md`, `references/`, and `scripts/`.
2. Follow the quick start to verify the discovery path. Copy the whole inner folder to user-scoped `$HOME\.agents\skills` or the operations repository's `.agents\skills`. Do not overwrite an existing installation.
3. Reopen Codex and invoke `$codex-local-history-revert`. You can ask for diagnosis and a plan with no live edits first.
4. From the skill directory, run the synthetic checks without opening a real conversation:

```powershell
python -I -B .\scripts\selftest.py
python -I -B .\scripts\selftest_lifecycle.py
python -I -B .\scripts\selftest_rollout_tail.py
```

Chinese and English guides are supplied. The interactive wizard selects prompts from the system UI language; machine-readable fields and confirmation tokens stay the same.

## From identification to closeout

1. **Identify read-only.** Start with the user's selected messages, verify the thread and source rollout, and prove the whole-turn suffix. Removing just usage and end records can leave the test message intact.
2. **Show the case plan and request one scoped approval.** Specify actual lines and byte/hash boundary, backups, rehearsal, apply/rollback, verification and closeout. Run the approved plan through completion; stop on scope drift. See [identification and authorization](codex-local-history-revert/references/en/preflight.md).
3. **Source first, projection second.** Prefer native revert. Use `rollout_tail.py` to inspect and stage exact copies, then [`rollout_live.py`](codex-local-history-revert/references/en/live-source.md) to apply or undo the approved rollout cut after writers exit. Invoke the narrow SQLite repair only after proving a stale projection.
4. **Verify and close out.** [Phase two](codex-local-history-revert/references/en/closeout.md) can cover both JSONL and SQLite artifacts. Keep only redacted evidence in the responsible Agent’s private operations record; retain recovery points unless their removal is explicitly approved.

## Privacy and boundaries

Snapshots and first-stage logs may contain private development history. Do not commit them or paste them into public issues. Report bugs with synthetic reproductions or redacted evidence. Removing a maintenance directory does not prove that the underlying data was physically erased or removed from backups or online services.

## License

MIT. See [LICENSE](LICENSE).
