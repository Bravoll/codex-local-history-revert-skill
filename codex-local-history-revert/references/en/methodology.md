# Decide which repair applies

Ask what the operator wants: a clean client display, later model context without a turn, a workspace rollback, or data erasure. They are distinct. This skill addresses local durable conversation history and its projection. Verify the real host, Codex home, active database and rollout mapping, exact target and retained predecessor, active work, and later valid turns.

| Evidence | Route |
| --- | --- |
| Connectivity or display only | Use read-only checks. Do not write test messages. |
| Complete source log; truncate from an explicitly identified turn | Prefer the supported local UI or [App Server thread/revert](https://learn.chatgpt.com/docs/app-server#revert-thread-history). `beforeTurnId` is the first removed turn, including all successors; it does not undo workspace edits. Verify installed support and scope. |
| Verified clean JSONL prefix but stale SQLite tail projection | Use the narrow offline adapter, snapshot and rehearse, then apply only under the approved case plan. |
| Later valid work, old/unknown schema, unexpected path, cloud chat, locked file, ambiguous boundaries | Stop. Do not adapt destructive commands by guesswork. |
| Project history, account memory, physical deletion | Use the appropriate separate workflow. |

A failed turn can contain persisted output. Count complete turns/events, not bubbles or the last two lines. Database turn start/end offsets may omit setup events before the turn or later records to preserve; do not infer a truncation boundary from them alone. Start with the [identification and case checklist](preflight.md). The inspection tool can stage a byte-exact prefix. Only the [live rollout tool](live-source.md) can apply it, and only in an authorized offline case.

For native rehearsal, confirm app-server paths both before and after resume. Separate Codex home, SQLite home and workspace; sandbox enforcement must prohibit writes to original paths. Merely setting environment variables is not isolation. No credentials or outbound messages are needed. Stop before a mutation if any original path reappears.

The adapter corresponds to the observed Windows paginated `thread_history_1.sqlite` layout (reference validation used Codex CLI 0.177.3 and Python 3.14). This is narrowly version-sensitive, not a promise of support for all Codex versions. It verifies the approved prefix and identifiers, one stale last turn and one tool-output item, cursor, schema, stable backup and unchanged unrelated rows. It changes only those two rows and the per-thread cursor in one transaction. A new message, unexpected trigger or changed log makes it stop. No new history/context message, no whole-database overwrite, no force-close.
