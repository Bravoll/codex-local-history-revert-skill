# 正式应用与撤销 JSONL 回退（Windows NTFS）

原生回退优先，只在确认不可用、边界清楚且用户已批准本案离线路径时用此工具。JSONL 与 SQLite **不是一个事务**。`rollout_live.py` 不写 SQLite；自动化的是已授权后的文件替换，不是自动审批、强关客户端、重启或删除还原点。

1. 用 [JSONL 预演命令](tools.md) 生成本案 `$OUT`：独立目录，已有 `boundary.json`、完整 `original.jsonl` 和精确前缀。把原件、预演目录、目标日志同目录下将生成的短名 `.codex-revert-*.staged / .previous`、SQLite 状态和撤销顺序列进本案清单。预留前缀临时文件及恢复所需空间；[后勤脚本](closeout.md)只有显式提供 `--source-work $OUT` 才会将已识别的旁路文件列入清理。
2. 让用户正常退出 Codex、ChatGPT 以及可能读写该历史的客户端/后台进程。避免其他操作者重开。由有本机权限并在客户端退出后仍能运行的独立 PowerShell/Agent 执行；若正在用 Codex 会导致工具连接断开，提供已填好的命令让用户在独立终端运行，**不要让用户手改 JSONL**。不强关、不提权绕过。要求同一台主机、本地 NTFS、已验证的 `state_5.sqlite` 分页映射及仍保有目标尾轮的历史库。其他格式停止。
3. 按需要选择命令，不把整段当批处理一次粘贴。先 `prepare` 与 `status`，绑定主机、路径、轮次和文件指纹；`--confirm` 带上完整字符串，不是新的用户授权。应用后先确认 `applied` 和 `live=prefix`，再按批准的计划核对/处理 SQLite 和重启验收。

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

工具会在排除其他写入者并核对原文件哈希后，写同目录临时文件、刷新文件内容，再用 [Windows ReplaceFileW](https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-replacefilew) 替换目标并生成同卷旧版备份；不忽略 ACL 错误，不先删原件。提交后再次验证原路径和旧版副本的字节数、行数、SHA-256。出现错误时不保证完全未写，先读 `status`；若有 pending，按实际指纹 `reconcile`，它只记录结果，不重做替换。遇到 missing、changed、旁路文件不完整或新会话内容，保持客户端关闭，保留证据，不盲目重试。

**撤销次序：** 如果尚未改 SQLite 且源仍是本案的精确前缀，可执行本工具撤销。如果已改 SQLite，且仍在第一向导的可撤销阶段，先按其已授权分支撤销投影（保持前缀），通过检查后再恢复 JSONL。若 SQLite 已最终确认、无法逆转或出现后续写入，不宣称可以一键恢复；停下，保留检查点并重新制定计划。最后用两个存储层和重开后的只读界面共同验收，不发测试消息。
