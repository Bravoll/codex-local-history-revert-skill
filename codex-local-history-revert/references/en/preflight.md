# From the user's message selection to a reviewed recovery plan

## 1. Read-only identification

1. Reopen the named conversation read-only. Resolve duplicate titles by stable thread ID, workspace and time. Match the user's requested messages by role, content anchor, timestamp and identifiers. Inspect only the target and its adjacent context. Identify the last message and turn to retain. Never send test messages or use a new turn to verify recovery.
2. Verify the machine, installed client/CLI, actual Codex Home, and active and archived session roots. Resolve the rollout via supported local metadata and the exact thread ID. Check its first `session_meta.payload.id` and active-client mapping. A title, filename, search hit or mtime alone is not proof; stop if ambiguous. Determine the actual SQLite path, projection and WAL separately. Do not read credentials or broadly scan unrelated history.
3. Inspect the mapped file: correlate duplicate message representations (such as `event_msg.user_message` and `response_item.message`), turn markers, prepended context, output, errors, accounting and terminal records. Prove the retained predecessor and check for later useful work. SQLite offsets alone do not establish the file boundary. `rollout_tail.py inspect` reports a narrow single-turn candidate without message text; it does not match the user's messages or certify every format.
4. Only revert a proven suffix of whole turns. If the selected messages do not authorize the whole turn, or later valid work would be lost, stop; do not delete a middle turn. Multiple turns require an explicitly authorized contiguous suffix and a verified native operation. Stop on ambiguity, unknown formats, or changed history.

**Illustration, not a default:** Records 5986–5987 are accounting and the end event; removing just those leaves the test text. After correlating the records, retain lines 1–5978 and remove 5979–5987 (nine records). Record the retained byte offset and the full and prefix SHA-256 hashes.

## 2. Show a case-specific checklist and get one scoped decision

Before changing live data, show the user observed results, not a copy of this guide. List each step's operator, exact command or UI action, expected evidence and stop condition:

- **Case:** stable thread ID, redacted message anchors, target and retained turn IDs, current activity, and a case identifier.
- **Files and cut:** verified paths, size/line counts, retained offset, source/prefix SHA-256, and removed event families. Distinguish JSONL, SQLite and cache changes. Mark unknowns instead of guessing.
- **Route and safeguards:** native revert, offline source repair, or already-truncated source with stale SQLite. Specify separate backup and rehearsal paths, space and privacy impact, and exact rollback for each changed layer. Never overwrite a shared SQLite database to undo one thread.
- **Sequence:** who closes and reopens Codex, writer/exclusive-access and fingerprint rechecks, rehearsal acceptance, exact application, and read-only verification. Proceed to projection repair only if it is in the approved plan and independently satisfies adapter checks. No proven rollback means no live write.
- **Closeout:** how rollback is verified, where evidence goes, what will be retained, and exact conditions for cleanup. If both layers were touched, present one combined manifest and archive only redacted context in the Agent’s private work record. Retain the last restore point by default. Deleting it needs explicit authorization based on the exact manifest and valid archive, not just approval to repair.

Ask once for a scoped decision, for example: “Approve case R-… including the listed conditional rollback, retaining the last restore point.” If an exact manifest has already been shown and its conditional deletion explicitly authorized, do not ask again for unchanged scope; otherwise keep it unless specifically approved later. Wizard tokens, required host permission prompts and visual verification still apply; these are execution checkpoints, not repeated approval for the plan.

## 3. Execute to closure or a named stop

Prefer verified native revert. Offline source repair is only for a proven boundary with unavailable native support and an expressly approved live-file route. Rehearse using the isolated full backup and byte-exact prefix. The staging helper never writes to the source. The operator specified in the plan stops all writers and runs [`rollout_live.py`](live-source.md), which rechecks fingerprints, replaces the mapped file, retains the previous file and verifies the result. Do not rewrite with a text editor, remove the original first, or move cross-volume. Explain how to recover each checkpoint; do not restore an older file over new valid work.

Only enter [SQLite recovery](tools.md) if the clean source fingerprint matches and stale projection is proven. Stop rather than improvising unsupported writes. Keep progress, evidence, approved scope and resume checks in the separate operations record; never post to the repaired thread. A change in source, route, path, boundary, version or cleanup scope requires an updated plan. Continue the approved steps without repeated questions until full closure or an explicit hold, then report in the current operations chat. See [closeout](closeout.md).
