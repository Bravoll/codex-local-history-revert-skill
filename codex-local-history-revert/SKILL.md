---
name: codex-local-history-revert
description: Diagnose and recover an explicitly identified local Codex conversation tail, then archive evidence and close out approved Windows recovery files. Not for Git, project files, account memory, or cloud history.
---

# Codex 本地会话 Revert / Codex Local History Revert

## 中文

先区分界面显示、后续会话上下文、项目文件和物理擦除。本 Skill 只处理本地会话历史；连接、读取或发现 Skill，不授权发送消息、修改历史或清理文件。

1. **核对边界。** 确认实际主机、Codex home、日志与 SQLite 的映射、目标轮和紧邻保留轮、是否还有更新的有效工作。优先经受支持的原生回退；预演路径若越出隔离，立即停止。见 [判断方法](references/methodology.md)。
2. **第一脚本：技术恢复。** 仅在已验证 JSONL 已截短而最后一轮的 SQLite 投影滞后时，使用窄范围适配器。先备份、副本演练、确认准确目标；用户关闭客户端后手动批准应用，重开后目视核对。失败时再关闭客户端并确认撤销。见 [工具手册](references/tools.md)。
3. **第二脚本：重连后的运维收尾。** 确认用户已重启客户端、第一向导已正常退出。Agent 从**独立运维对话**拉起 `lifecycle.py`：读回第一阶段日志 → 保存并回读 Agent 记录 → 预览精确清单 → 取得含最后还原点的清理授权 → 清理 → 读取终端退出结果。不另写第二阶段日志。成功或受阻后，在**当前助手回复**直接用 Markdown 写事件/解决过程和结论；不向原开发会话补发。见 [后勤规范](references/closeout.md)。

## English

Separate visible history, downstream context, workspace changes, and physical erasure. This skill changes only local conversation history. Connection, reads, and discovery do not authorize messages, repair, or deletion.

1. **Establish boundaries.** Verify host, Codex home, active log mapping, the exact turn to remove and previous turn to retain. Prefer a supported native revert. Stop if a rehearsal escapes isolation. See the [decision guide](references/en/methodology.md).
2. **Phase one: technical recovery.** The narrow adapter applies only to a verified clean JSONL prefix with a stale latest SQLite turn. Snapshot, rehearse, and get approval before the operator closes the client and applies; then reopen and verify. If needed, close again and explicitly roll back. See the [tool guide](references/en/tools.md).
3. **Phase two: operational closeout after reconnect.** Verify the client is restarted and the first wizard exited. The agent launches `lifecycle.py` from a separate operational conversation, reads phase-one audit, persists and reads back the evidence, previews an exact manifest, gets approval covering the last restore point, and purges only the approved managed case. Read terminal output and exit status; no second log file. Finish with a Markdown incident report **inline in the assistant reply**, not in the development chat. See [closeout](references/en/closeout.md).

Scripts select human prompt language from the system UI language. Machine-readable fields and confirmation tokens are stable across locales.
