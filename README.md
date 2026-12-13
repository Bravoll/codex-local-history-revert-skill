# Codex 本地会话回滚 Skill

[English](README.en.md)

一套面向 **Windows 本地 Codex 会话**的两阶段恢复与收尾工具。适用于你明确知道哪个会话、哪一轮要撤回，但界面显示与本地日志不一致的情况。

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

本项目目前只适配 Codex，不是 Codex 官方工具，也不是通用 SQLite 修复器。**不处理源代码、Git、云端会话、账户记忆或物理擦除；脚本不会截短源 JSONL、自动发送消息或回退项目文件。**

## 安装与最小自测

**依赖：** Windows、Python 3.11+（仅标准库），Windows PowerShell 5.1+ 或 PowerShell 7。无需 pip 或管理员权限。实际写入适配针对已观察到的 Windows 分页历史结构，未知版本或结构会停止；合成用例通过不代表任意真实会话都适用。

1. 下载或克隆仓库。找到内部的 `codex-local-history-revert/` 目录，该目录的第一层须包含 `SKILL.md`、`references/` 和 `scripts/`。
2. 把**这一整个目录**复制到实际 Codex Home 的 `skills` 中。先确认环境变量 `CODEX_HOME`；未设置时通常是 `$HOME\.codex`。最终应为 `<Codex Home>\skills\codex-local-history-revert\SKILL.md`。不要覆盖已有同名目录，除非你决定替换当前安装。
3. 重开 Codex，输入 `$codex-local-history-revert`。可先要求它只诊断并准备计划，不授权写入。
4. 从技能目录运行合成自测，不读你的真实历史：

```powershell
python -I -B .\scripts\selftest.py
python -I -B .\scripts\selftest_lifecycle.py
```

中英文手册随包提供，交互向导按系统界面语言选择提示。机器可读字段和确认词不随语言变化。

## 两阶段使用流程

1. **定位并演练。** 核实主机、会话 ID、目标轮与保留轮、历史数据库和对应 JSONL。在独立的运维目录初始化新案例，再用 `revert_guard.py inspect / snapshot / plan` 生成检查点与只在副本运行的演练。读取[判断方法](codex-local-history-revert/references/methodology.md)和[命令与参数手册](codex-local-history-revert/references/tools.md)。
2. **操作者确认技术恢复。** 关闭 Codex，运行 `Start-Revert.ps1`，在精确确认后应用；重开客户端只查看，不要向目标会话发新消息。核对目标消失、上一轮和更早内容保留。若需要撤销，先再次关闭客户端再确认。
3. **独立运维会话收尾。** 正常关闭第一向导。由负责运维的 Agent 运行 `lifecycle.py readback`，保存并重新读取审计摘要，然后 `preview`。明确授权时才执行 `purge`：它直接删除受管理案例内的过程文件，**包括第一向导日志及最后一份本案还原点**，不进入回收站。第二阶段只输出到终端，Agent 根据结果在当前运维会话内用 Markdown 写结案报告。不向已修复会话补发说明。详见[后勤规范](codex-local-history-revert/references/closeout.md)。

## 隐私与边界

快照和第一阶段日志可能含私人开发历史。不要提交到版本库或贴到公开 issue；报告问题时请使用合成复现和去敏摘要。清理运维案例目录不代表从文件系统、备份或线上服务中彻底擦除数据。

## 许可证

MIT. See [LICENSE](LICENSE).
