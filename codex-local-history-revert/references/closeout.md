# 后勤阶段：先归档 Agent 历史，再清理

**技术恢复 ≠ 运维结案。** 第二阶段由使用这套 Skill 的 Agent 在用户重启 Codex、确认恢复结果，且使用过的第一向导按 `Q` 正常退出后，从本次运维对话拉起。用户暂时保留、客户端尚未验证、第一脚本仍在运行、原始目录没有本版本的所有权标记时，不能自动清理。不要把总结写进被修复的开发会话。

## 选择本案清理范围

- SQLite-only：继续传 `--work $CASE`；有 SQLite 向导就先正常退出。JSONL-only：仅传 `--source-work $OUT`，不要虚构向导记录。实际用了两套工具就**同时传两者**，一次归档、预览和清理。
- 联合清理交叉核对同一日志路径、会话 ID、回退/保留轮和前缀指纹；本案 JSONL 检查点、预演副本、计划/状态和归属收据，以及日志旁可证明归属的 `.previous` 或已核对失败状态的 `.staged` 均可列入。当前生效 JSONL、真实 SQLite/WAL 和状态索引不在清单里。旧案例没有归属收据、未核对、失败未定、文件有漂移或还有打开的写句柄，都停下并保留。
- **只在负责 Agent 的私有运维记录留必要上下文。** 联合/JSONL 入口的 `$OPS_REF` 必须是其可读的 `ops-thread:<thread>/<record>`；保存并读回去敏事件边界、结论、哈希与实际清单，不归档原聊天正文或可恢复的原日志、SQLite 副本。不要输出第二份本机审计日志。用户不授权删最后还原点就保留。清理的是本案已知产物，不承诺物理擦除或移除其他独立备份。

```powershell
$parts = @('--source-work', $OUT)
# For a combined case, add: $parts += @('--work', $CASE)
python -I -B $L readback @parts --observation $OBSERVATION
python -I -B $L preview @parts --observation $OBSERVATION
# Run only against the authorized manifest, after reading back the private Agent record:
python -I -B $L purge @parts --observation $OBSERVATION --archive-ref $OPS_REF --archive-digest $ARCHIVE_DIGEST --confirm $PREVIEW_TOKEN --remove-last-restore-point
```

## 执行顺序

1. **确认分支。** 应用成功且客户端与 DB 核对：`client-and-db-confirmed`；撤销后用户重开客户端核对恢复：`operator-verified-rollback`；已证明确未应用：`not-applied`。核对原会话 ID、边界和其他历史，不能用新发消息来测。
2. **启动第二脚本读回。** `lifecycle.py readback` 按实际路线读取 JSONL 操作状态与检查点；若跑过 SQLite 向导，也读取它的正式审计，向终端输出去正文的审计摘要和 `archive_digest`。不得把第二脚本的 stdout 重定向成另一个要清理的日志。Agent 保存这份摘要到可重新访问的本次运维历史或事件记录；再次读取，核对摘要和 digest，再取 `ops-thread:<thread>/<record>` （仅旧 SQLite-only 入口可用 `incident-record:<id>`）。工具只校验引用和 digest，不能代替 Agent 验证远端归档真的可读。
3. **预览。** `preview` 打印绝对事故目录、每个相对条目/大小/哈希、总量和一次性授权码。预览不删除。把范围和是否包含**本案最后还原点**说清楚。不能用“同意回退”代替“同意删除检查点与原始日志”；最新口令“暂时保留”优先。
4. **执行。** 精确清单已获得明确授权且仍有效时（可来自已展示清单的整案授权），从目录之外在 agent terminal 启动 `purge`。它重新计算清单与归档 digest，精确逐项删除标记目录内的快照、预演库、检查点、第一脚本的 `audit.jsonl`、断点、计划和已知辅助文件。没有单独的第二阶段日志；按终端事件和退出码核实退出。仅限本案，技能脚本安装目录、原库、源 JSONL、项目与归档记录不在清理范围。`purge` 是直接删除，不放回收站；如果用户只授权回收站或想延长还原窗口，不调用 `purge`。
5. **最后回复。** 引用终端结果，在当前 assistant message 直接用 Markdown 写报告：时间线、直接原因、改动边界、数据库/客户端验证、归档引用、实际清理的文件数与大小、还原能力变化、未做或受阻事项。成功时才标“运维已结案”。若出现 `partial_stop`、锁或数据变化，保留终端结果与剩余文件，不重复提交，写明尚未清完。

## 内联结案模板

```markdown
## 事件结案：<会话简称>
- 技术结果：<目标轮、保留轮>；客户端 / 数据库核对：<证据>。
- 过程：<定位 → 副本预演 → 应用或撤销 → 重开验收>。
- 运维归档：<独立运维历史记录引用>；证据摘要：<archive_digest>。
- 后勤：<已清理 N 个文件 / 待清理 / 部分清理>；<最后还原点已按授权删除 / 仍保留>。
- 边界：原开发会话未新增消息；未修改项目文件；不承诺物理擦除。
```
