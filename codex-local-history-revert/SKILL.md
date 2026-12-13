---
name: codex-local-history-revert
description: Identify user-selected messages in a Windows local Codex thread, plan verified JSONL tail and SQLite projection recovery, and close out approved case files. Not for Git, workspace files, account memory, cloud history, or physical erasure.
---

# Codex 本地会话回滚 / Codex Local History Revert

## 中文

1. **只读定位。** 重读用户指定的会话和消息，核实 thread ID 与源 JSONL。按事件证明完整尾部轮次与上一轮边界，不按气泡数、最后几行或 SQLite 偏移猜。见 [定位与整案清单](references/preflight.md)。
2. **先让用户看本案清单。** 展示实际路径、轮次、行号和保留字节/哈希，以及备份、演练、应用、失败撤销、重启验收和收尾的具体操作、责任人和停止条件。一次获整案明确授权；未经授权不改原件。范围变化或新有效消息则停；环境权限与向导安全确认仍须遵守。
3. **照计划连续执行。** 优先经验证的原生回退。必要时先预演，再通过[正式应用工具](references/live-source.md)在本机停写后替换或撤销已批准的 JSONL 尾部。只有已验证前缀且 SQLite 投影滞后时才用窄范围适配器。见 [判断方法](references/methodology.md)与[工具手册](references/tools.md)。
4. **重连后收尾。** 独立运维上下文读取审计、归档并读回；按获准清单清理，默认保留最后还原点。直接在当前回复写 Markdown 报告，不向目标开发会话发消息。见 [后勤规范](references/closeout.md)。

## English

1. **Identify read-only.** Reopen the named thread without sending a message, match the selected messages and verify the thread ID and rollout. Prove the whole-tail and retained predecessor from events, not bubble counts, tail length or SQLite offsets. See [identification and checklist](references/en/preflight.md).
2. **Show the actual case and get one scoped approval.** Include concrete paths, turns, line/byte boundary and hashes; assign backup, rehearsal, application, rollback, restart, verification and closeout steps with stop conditions. Do not change live data before approval. Stop on drift or later valid work; host permission checks and wizard gates still apply.
3. **Continue through the approved plan.** Prefer verified native revert. If necessary, rehearse the offline source cut, then use the [live rollout tool](references/en/live-source.md) to apply or undo the approved replacement after all writers exit. Use the narrow SQLite adapter only after proving a clean prefix and stale projection. See [routing](references/en/methodology.md) and [tools](references/en/tools.md).
4. **Close out after reconnect.** Read, archive and read back audit in the separate operations context. Clean up only the approved manifest; retain the last restore point by default. Summarize in inline Markdown, never in the repaired chat. See [closeout](references/en/closeout.md).

The interactive wizard selects Chinese or English from system UI language; machine fields and confirmation tokens remain stable.
