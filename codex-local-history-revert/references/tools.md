# 工具手册（Windows 配置）

## 安装与预检

按[首次安装指南](quickstart.md)安装并核实 Skill 可被发现，再调用 `$codex-local-history-revert`。需要 Windows、Python 3.11+ 和 PowerShell 5.1+ 或 7；脚本不需要管理员权限、pip 或网络。正常执行策略仍适用。

在已解压技能目录运行（下文均从技能目录起步；在 G: 等已核实的非系统盘建立每事件工作目录；不要把快照放在 Codex home 中）：

```powershell
python -I -B .\scripts\selftest.py
python -I -B .\scripts\selftest_lifecycle.py
python -I -B .\scripts\selftest_rollout_tail.py
python -I -B .\scripts\revert_guard.py --help
```

## 前置：定位并预演源日志

先读 [定位与整案清单](preflight.md)，得到经核验的三个 ID 和一个 JSONL 路径。以下 `inspect` 只读；`stage` 只创建备份和前缀副本，不写原始 JSONL。将 `$OUT` 设为受控运维父目录下的全新子目录，位于 Codex 数据根、项目、仓库和下述 SQLite 案例目录之外。运行前核对权限和至少完整副本加前缀所需空间。

```powershell
$R = '.\scripts\rollout_tail.py'
python -I -B $R inspect --jsonl $JSONL --thread $THREAD --turn $TURN --keep $KEEP
# Set SOURCE_SHA / BYTES / PREFIX_SHA from the reviewed result; OUT must not exist.
python -I -B $R stage --jsonl $JSONL --thread $THREAD --turn $TURN --keep $KEEP --out $OUT --source-sha256 $SOURCE_SHA --keep-bytes $BYTES --prefix-sha256 $PREFIX_SHA
```

输出 `original.jsonl`、`rehearsal-prefix.jsonl` 和 `boundary.json`。只有指纹一致才生成完工记录；异常时把残留副本标为未验证，不应用、不自动清理。此工具只接受带明确开始、结束与上一轮标记的一类终止尾轮；遇到无法分类的前导、其他轮或未知记录时拒绝，不放宽匹配来强行通过。将 `$OUT` 命名为 `codex-revert-…`；成功写盘后生成 `source-stage.json` 归属收据。第二阶段显式传 `--source-work $OUT` 才会处理源备份、预演和旁路文件。

预演完成、用户授权且客户端退出后，执行 [JSONL 正式应用与撤销](live-source.md)，不要手工编辑文件。以下 SQLite 流程只处理已核验的旧投影。

## 读、备份与计划

三种路径必须来自本次机器：历史 DB、会话 JSONL、事故工作目录。`inspect` 读取的 SQLite 是已稳定复制的 DB + WAL 临时快照，不直接从可能有 WAL 的原主文件下结论。工具不回显正文。`--turn` 目标 UUID、`--keep` 紧邻前一轮 UUID；从客户端或已确认的本机元数据获得，不能随手填。

```powershell
$HISTORY = '<核实的绝对路径>\thread_history_1.sqlite'
$JSONL = '<核实的绝对路径>\rollout-....jsonl'
$CASE = 'G:\Codex-revert-cases\codex-revert-<独立编号>'
$THREAD = '<thread UUID>'
$TURN = '<remove UUID>'
$KEEP = '<retain UUID>'
$GUARD = '.\scripts\revert_guard.py'
$LIFE = '.\scripts\lifecycle.py'
python -I -B $LIFE init-case --work $CASE
python -I -B $GUARD inspect --db $HISTORY --jsonl $JSONL --thread $THREAD --work $CASE
python -I -B $GUARD snapshot --db $HISTORY --jsonl $JSONL --thread $THREAD --work $CASE
python -I -B $GUARD plan --db $HISTORY --jsonl $JSONL --thread $THREAD --work $CASE --turn $TURN --keep $KEEP --prefix-bytes <已验证的保留字节数> --prefix-lines <已验证的保留行数>
```

参数中尖括号内容需要替换，不是可直接运行的命令。`snapshot` 保存历史库（含纳入 SQLite 一致性快照的 WAL 变更）和单一目标日志，不复制凭据或其他日志。`plan` 只在快照的副本中事务演练并给出 `plan.json`（包含数据摘要、范围、预演结果、判定状态）；原文件始终不修改。`inspect` 的临时 SQLite 也放在同盘工作目录，只在本次调用期间保留。

本工具**不负责截短完整 JSONL**。若 JSONL 仍有该轮、读取边界尚未验证或目标之后有别的轮，不要为了让脚本通过而改原件，回到原生流程或停止升级风险。

## 运行、断点、撤销

先复查已获整案授权的原库、具体轮次和指纹。若范围未变，不重复征求同一授权；以下向导确认仍保留。用户本人在普通 PowerShell 执行：

```powershell
& .\scripts\Start-Revert.ps1 -CaseDir $CASE
```

窗口按钮：`A` + `APPLY <目标轮次 UUID>` 应用；成功后手动重开客户端只看历史，`S` + `PASS <目标轮次 UUID>` 确认；失败则退出 Codex，再用 `F` + `ROLLBACK <目标轮次 UUID>`；断点未决用 `R`；`L` 查看日志；`Q` 暂停退出，再开向导可续接。不要绕开向导直接运行变更子命令。向导及后勤工具根据系统 UI 语言选择中文或英文提示。旧案例没有 init-case 的所有权标记，第二脚本不会自动接管。工具还会在写入前独立检查 Windows 进程与文件占用；只要它发现客户端或相关助手仍在运行，就停止，不强杀、不释放别人的锁。

`state.json` 保存状态，`audit.jsonl` 保存时间和动作；`checkpoint-before-apply.sqlite` 是已再次核对的应用前恢复点。CLI `status --work $CASE` 读取断点；不连接对话、不启动客户端。执行成功后无需让工具重新打开开发会话；用户目视验收，Dot 可应请求用只读接口复核。客户端已经开始新工作或哈希不匹配时，撤销会停止，请专业人员单独审查，不要手工复制旧库覆盖掉新历史。

## 第二阶段：用户重启并验收后，由 Agent 拉起

打开独立运维对话，在事故目录**之外**运行。确认第一向导已按 Q 退出，使用与实际结果对应的 `$OBSERVATION`：应用且双重验收成功为 `client-and-db-confirmed`；撤销且重开后目视确认恢复为 `operator-verified-rollback`；明确没有提交为 `not-applied`。

```powershell
python -I -B $LIFE readback --work $CASE --observation $OBSERVATION
python -I -B $LIFE preview --work $CASE --observation $OBSERVATION
# 归档回读、核对清单、获得明确的不可恢复删除授权之后，才执行下一条：
python -I -B $LIFE purge --work $CASE --observation $OBSERVATION --archive-ref $ARCHIVE_REF --archive-digest $ARCHIVE_DIGEST --confirm $PREVIEW_TOKEN --remove-last-restore-point
```

`readback` 读取第一阶段审计并打印摘要；Agent 要将摘要写入可取回的独立运维记录并读回。`$ARCHIVE_REF` 是该已验证记录的引用（`ops-thread:<thread>/<record>` 或 `incident-record:<id>`）。`$ARCHIVE_DIGEST` 是读回阶段摘要的哈希，`$PREVIEW_TOKEN` 是本次预览提供的精确清单确认码。记录或清单变化时，工具停止。

`purge` 直接删除受管理案例中的第一脚本审计、过程缓存和检查点等，不会另存第二脚本日志；完整结果和退出状态由 Agent 从终端读取。它删除最后一个本案还原点，不进入回收站，所以必须获得对该精确清单（包括最后还原点）的明确不可恢复删除授权。旧版案例不能用这个脚本直接清理。详细要求和最终聊天报告模板见 [后勤规范](closeout.md)。
