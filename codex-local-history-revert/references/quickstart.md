# 给首次拿到 GitHub 链接的 Agent

## 先判断在什么环境做

- 只有用户同意安装，才复制 Skill。读取 GitHub 和跑静态检查不等于获准安装、读取会话正文、修复或发消息。确认终端实际运行在持有会话文件的 Windows 上，核实路径、链接、空间和写入权限。远端 Agent 若没有这台主机的文件与终端访问权，停在安装/方案指导，不上传真实日志。
- 从仓库的 **Commits** 找到经审核版本的完整 SHA，核对仓库所有者、`SKILL.md` 与脚本；不要从浮动 `main` 直接执行。若发布提供独立 SHA-256，下载后比对；仅算本地哈希是留下审计指纹，不等同于验证发布者。ZIP 解到全新运维暂存目录，不覆盖旧安装。

## PowerShell：固定版本下载、解压与安装

安装规则以[当前官方文档](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)和实际客户端为准。一般用用户级 `$HOME\.agents\skills`，或独立运维项目下的 `.agents\skills`。某些旧版本或自定义环境可能识别 `$CODEX_HOME\skills`，只有在该客户端实际验证后才使用，不同时装多个同名副本。先按本机权限开好暂存位置，再运行：

```powershell
$repo = 'https://github.com/Bravoll/codex-local-history-revert-skill'
$rev = '<reviewed 40-character commit SHA>'
# $stage: a verified empty maintenance directory outside the target session store
$zip = Join-Path $stage 'source.zip'
$unpacked = Join-Path $stage 'unpacked'
Invoke-WebRequest -Uri "$repo/archive/$rev.zip" -OutFile $zip
Get-FileHash -LiteralPath $zip -Algorithm SHA256
Expand-Archive -LiteralPath $zip -DestinationPath $unpacked
$src = Join-Path (Join-Path $unpacked "codex-local-history-revert-skill-$rev") 'codex-local-history-revert'

# Alternative to downloading the ZIP:
# git clone -- $repo (Join-Path $stage 'checkout')
# git -C (Join-Path $stage 'checkout') checkout --detach $rev
# $src = Join-Path (Join-Path $stage 'checkout') 'codex-local-history-revert'

# Choose exactly one root after checking the installed host's discovery rules:
$skillRoot = Join-Path $HOME '.agents\skills'
# For this repository only: $skillRoot = Join-Path $verifiedOperationsRepo '.agents\skills'
$dest = Join-Path $skillRoot 'codex-local-history-revert'
if (-not (Test-Path -LiteralPath (Join-Path $src 'SKILL.md') -PathType Leaf)) { throw 'Wrong archive layout' }
if (Test-Path -LiteralPath $dest) { throw 'Skill already exists; inspect before replacing' }
New-Item -ItemType Directory -Force -Path $skillRoot | Out-Null
Copy-Item -LiteralPath $src -Destination $dest -Recurse -ErrorAction Stop
if (-not (Test-Path -LiteralPath (Join-Path $dest 'SKILL.md') -PathType Leaf)) { throw 'Installed folder is nested incorrectly' }
```

在**同一台机器、同一作用域**的 Codex 中查看 Skills 选择器（CLI 可用 `/skills`）并确认名字和路径都对。未识别时检查是否解成了两层、项目工作目录是否正确、是否被禁用或被同名副本混淆；刷新或重启后再查。不支持自动发现但有本机文件/Shell 权限的 Agent，可直接读取内层 `SKILL.md` 并按相对路径打开引用，不宣称已装进选择器。

```powershell
python -I -B (Join-Path $dest 'scripts\selftest_rollout_tail.py')
python -I -B (Join-Path $dest 'scripts\selftest.py')
python -I -B (Join-Path $dest 'scripts\selftest_lifecycle.py')
```

已发布旧版若没有第一条脚本，说明拿到的是未覆盖 JSONL 的旧版本；不要把它当成新版验收通过。自测只读写合成资料，不代表真实生产布局兼容。

## 首次调用与重启交接

> 使用 $codex-local-history-revert。先只读定位我指定的会话和消息，给我本案的实际操作清单；在我批准之前不改原件、不发测试消息。

读 [整案清单](preflight.md) 和 [工具手册](tools.md)。JSONL 定位与预演不改原件；明确获批并退出客户端后，[正式应用工具](live-source.md)按计划替换原件，不需要手改文件。SQLite 向导仍有安全确认。退出客户端之前，在当前获授权的独立运维记录留下案号、已批准范围、下一道检查点、恢复材料和校验方式。恢复后读回状态，只续做未完成步骤；不重复发送应用命令。不要主动创建或向其他聊天发消息。

完成后按[后勤规范](closeout.md)在原请求对话内给出 Markdown 结果。若用户要去另一对话继续，额外附一段可复制的去敏摘要，不自动转发：

```text
案号：… | Skill 修订：… | 阶段：已验证 / 已撤销 / 未应用 / 待确认
已授权范围与结果：… | 证据引用与摘要哈希：…
还原点：保留 / 已按精确清单授权清理 | 下一个安全动作／停止原因：…
```
