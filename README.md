# Codex 本地会话回滚 Skill

[English](README.en.md)

**首次使用？** 从 [GitHub 下载、解压、安装、调用与交接](codex-local-history-revert/references/quickstart.md) 开始。

面向 **Windows 本地 Codex 会话**。从用户指定要撤回的消息出发，核实 JSONL 回退边界；若客户端仍显示旧内容，再判断是否需要修复 SQLite 投影。

## 为什么做这个：Dot 意外接手，污染了我的本地开发会话

一次 Codex 桌面客户端更新并重启后，Dot 恢复了连接。在我没有预期它继续接手时，它向正在使用的本地开发会话发了一条连通测试。那不是项目的一部分，也不是我想让下一个模型看到的上下文。更气人的是：额度上限让模型连「收到」都没回，但测试内容和失败轮已经写进了会话历史。删掉 JSONL 尾部后，客户端重启照样显示，因为 SQLite 还保留着旧记录。我想去掉这一轮，不是另开一个对话，也不是牺牲前面已经做完的工作。

这是一次真实观察到的行为，不代表每次更新都会触发，也没有证据证明更新本身造成了自动接手。这个 Skill 解决的是事后恢复和验收。它不会拦截 Dot；防止再发生，仍要规定：没有当前、明确、针对该会话的授权，就不要开会话或往里面发消息。

## 它解决什么问题？

Codex 的一轮操作即使失败，也可能已进入会话历史。对于分页历史，JSONL 记录与 SQLite 历史投影是两个层面：源日志中找不到某轮，不代表客户端的索引已经把它移除。直接删除最后两行、覆盖整库或清理 WAL 可能破坏需要保留的历史。

本 Skill 先判断是否应走原生回退。只有在**源 JSONL 前缀已独立核验完整、SQLite 仍指向旧末尾、需移除的轮次确实是最后一轮且符合适配条件**时，才提供离线适配器。它先检查并在副本上演练，再由操作者确认后使用 SQLite 事务精确移除该轮的历史投影；客户端重开验收后，才进入可选的审计归档和清理。

| 情况 | 建议 |
| --- | --- |
| 源日志完整，需要从明确的一轮开始回退 | 优先使用本机支持的原生操作，例如分页历史的 [App Server Revert](https://learn.chatgpt.com/docs/app-server#revert-thread-history)。 |
| 已核验的 JSONL 前缀与 SQLite 的最后一轮投影不一致 | 按手册做快照和演练；通过所有保护条件后才允许应用。 |
| 还有更新的有效轮次，轮次或日志路径不清楚，或者客户端仍在写 | 停止；不要猜测，也不要删除中间的一轮。 |

本项目目前只适配 Codex，不是 Codex 官方工具，也不是通用 SQLite 修复器。**不处理源代码、Git、云端会话、账户记忆或物理擦除；只在获批并通过离线校验时写入目标 JSONL，不会发送消息或回退项目文件。**

## 安装与最小自测

**依赖：** Windows、Python 3.11+（仅标准库），Windows PowerShell 5.1+ 或 PowerShell 7。无需 pip 或管理员权限。实际写入适配针对已观察到的 Windows 分页历史结构，未知版本或结构会停止；合成用例通过不代表任意真实会话都适用。

1. 下载或克隆仓库。找到内部的 `codex-local-history-revert/` 目录，该目录的第一层须包含 `SKILL.md`、`references/` 和 `scripts/`。
2. 按上方指南核验实际发现路径。通常把整个内层目录复制到用户级 `$HOME\.agents\skills` 或运维项目的 `.agents\skills`；不要覆盖已有同名安装。
3. 重开 Codex，输入 `$codex-local-history-revert`。可先要求它只诊断并准备计划，不授权写入。
4. 从技能目录运行合成自测，不读你的真实历史：

```powershell
python -I -B .\scripts\selftest.py
python -I -B .\scripts\selftest_lifecycle.py
python -I -B .\scripts\selftest_rollout_tail.py
```

中英文手册随包提供，交互向导按系统界面语言选择提示。机器可读字段和确认词不随语言变化。

## 从定位到结案

1. **只读定位。** 从用户点名的会话和消息出发，核实 thread ID、原始 JSONL 和完整尾轮；例如最后两行是用量与结束事件时，删两行并不能清除测试文字。
2. **出一份本案清单，一次授权。** 展示实际范围、行号、字节/哈希、备份与演练、应用和失败撤销、重启验收与收尾。获批后按清单完成；范围漂移即停止。详见[定位与授权规范](codex-local-history-revert/references/preflight.md)。
3. **先源文件，后投影。** 原生回退优先。离线路径先用 `rollout_tail.py` 定位和演练，再用 [`rollout_live.py`](codex-local-history-revert/references/live-source.md) 在用户授权、客户端退出后正式替换或撤销 JSONL。证实 SQLite 投影未跟进才进入窄范围恢复。
4. **验收再收尾。** [第二阶段](codex-local-history-revert/references/closeout.md)可联合清理 JSONL 和 SQLite 案例产物。Agent 私有运维记录只保留去敏证据；明确批准前保留检查点，不向目标会话发消息。

## 隐私与边界

快照和第一阶段日志可能含私人开发历史。不要提交到版本库或贴到公开 issue；报告问题时请使用合成复现和去敏摘要。清理运维案例目录不代表从文件系统、备份或线上服务中彻底擦除数据。

## 许可证

MIT. See [LICENSE](LICENSE).
