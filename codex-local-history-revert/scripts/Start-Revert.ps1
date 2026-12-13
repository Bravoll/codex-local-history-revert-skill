param(
 [Parameter(Mandatory=$true)][string]$CaseDir,
 [string]$Python='python',
 [switch]$Status
)
$ErrorActionPreference='Stop'
$zh=(Get-UICulture).TwoLetterISOLanguageName -eq 'zh'
function L([string]$Chinese,[string]$English) { if($zh){$Chinese}else{$English} }
$P=(Get-Item -LiteralPath $CaseDir).FullName
$G=Join-Path $PSScriptRoot 'revert_guard.py'
$A=Join-Path $P 'audit.jsonl'
$W=Join-Path $P 'wizard.lock'
$C=Join-Path $P 'closeout.lock'
function State {
 $lines=& $Python -I -B -X utf8 $G status --work $P
 if($LASTEXITCODE -ne 0){throw (L '无法读取断点。' 'Cannot read the checkpoint.')}
 ($lines -join [Environment]::NewLine) | ConvertFrom-Json
}
function Record([string]$Event) {
 $record=[ordered]@{utc=[DateTimeOffset]::UtcNow.ToString('o');event=$Event;pid=$PID}|ConvertTo-Json -Compress
 $enc=[Text.UTF8Encoding]::new($false)
 $fs=[IO.File]::Open($A,[IO.FileMode]::Append,[IO.FileAccess]::Write,[IO.FileShare]::Read)
 try{$b=$enc.GetBytes($record+[Environment]::NewLine);$fs.Write($b,0,$b.Length);$fs.Flush($true)}finally{$fs.Dispose()}
}
function Worker([string[]]$Parts){
 & $Python -I -B -X utf8 $G @Parts --work $P
 if($LASTEXITCODE -ne 0){Write-Host (L '操作已停止；先读原因，不要强制重试。' 'Stopped. Read the reason; do not force a retry.') -ForegroundColor Yellow}
}
if($Status){State | ConvertTo-Json -Depth 5; return}
$Plan=Get-Content -LiteralPath (Join-Path $P 'plan.json') -Raw -Encoding UTF8|ConvertFrom-Json
$T=[Guid]::Parse($Plan.turn).ToString()
if(Test-Path -LiteralPath $C){throw (L '第二阶段正在运行。' 'Phase two is active.')}
$lease=[IO.File]::Open($W,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
try {
 if(Test-Path -LiteralPath $C){throw (L '第二阶段正在运行。' 'Phase two is active.')}
 $bs=[Text.Encoding]::ASCII.GetBytes([string]$PID);$lease.Write($bs,0,$bs.Length);$lease.Flush($true)
 try{$Host.UI.RawUI.WindowTitle=(L 'Codex 本地回退 · 第一阶段' 'Codex Local Revert - Phase One')}catch{}
 Record 'wizard_open'
 while($true){
  $s=State
  Write-Host '=================================================' -ForegroundColor Cyan
  Write-Host ((L '会话：' 'Thread: ')+$Plan.thread+'  '+(L '目标：' 'Target: ')+$T+'  '+$s.phase)
  switch($s.phase){
   'ready' {
    Write-Host (L '【1：等待写入；原库未变更】' '[1: Awaiting apply; live store unchanged]') -ForegroundColor Cyan
    Write-Host (L '保存工作，正常退出 Codex / ChatGPT，再按 A。不要关闭本窗口。' 'Save work, close Codex / ChatGPT normally, then press A. Keep this window open.')
    Write-Host (L '不要发消息、强杀进程或手改日志。' 'Do not send a message, kill processes, or edit logs.') -ForegroundColor Yellow
   }
   'awaiting_visual_check' {
    Write-Host (L '【2：等待你在客户端核对】' '[2: Awaiting client verification]') -ForegroundColor Cyan
    Write-Host (L '重启 Codex，只查看同一会话。正确则按 S；不正确先再次退出 Codex，再按 F。' 'Restart Codex and inspect the same thread without sending a message. Press S if correct. If not, close Codex again and press F.')
   }
   {$_ -in @('apply_pending','rollback_pending')} {
    Write-Host (L '【断点：不要继续写入】按 R 只读辨别结果。' '[Interrupted: do not write] Press R to check what committed.') -ForegroundColor Yellow
   }
   {$_ -in @('completed','rolled_back','not_applied')} {
    Write-Host (L '【3：第一阶段结束】按 Q 退出，再确认 Codex 已重启；由 Agent 另开第二阶段。' '[3: Phase one is finished] Press Q. Confirm Codex has been restarted; the Agent launches phase two separately.') -ForegroundColor Green
    Write-Host (L '不要手动清理检查点或日志。若执行了撤销，先重开客户端目视核对恢复结果。' 'Do not manually remove checkpoints or logs. If rolled back, reopen the client and verify restoration.')
   }
   default {Write-Host (L '【未知状态】停止。' '[Unknown phase] Stop.') -ForegroundColor Red}
  }
  Write-Host (L 'A 应用 | S 通过 | F 撤销 | R 核对断点 | L 日志 | Q 退出' 'A Apply | S Pass | F Roll back | R Reconcile | L Log | Q Quit')
  $pick=(Read-Host (L '请选择' 'Choice')).Trim().ToUpperInvariant()
  switch($pick){
   'A' {if($s.phase -eq 'ready'){ $k=Read-Host ((L '获授权且已退出客户端才输入 ' 'If authorized and the client is closed, type ' )+"APPLY $T"); if($k -ceq "APPLY $T"){Worker @('apply','--confirm',$k)} }}
   'S' {if($s.phase -eq 'awaiting_visual_check'){ $k=Read-Host ((L '目视核对成功才输入 ' 'If visually verified, type ')+"PASS $T"); if($k -ceq "PASS $T"){Worker @('finish','--confirm',$k)} }}
   'F' {if($s.phase -eq 'awaiting_visual_check'){ $k=Read-Host ((L '获授权且再次退出客户端才输入 ' 'If authorized and the client is closed again, type ')+"ROLLBACK $T"); if($k -ceq "ROLLBACK $T"){Worker @('rollback','--confirm',$k)} }}
   'R' {if($s.phase -in @('apply_pending','rollback_pending')){Worker @('reconcile')}}
   'L' {if(Test-Path -LiteralPath $A){Get-Content -LiteralPath $A -Encoding UTF8 -Tail 12}}
   'Q' {return}
  }
 }
} finally {
 try {if(-not(Test-Path -LiteralPath $C)){Record 'wizard_closed'}} finally {$lease.Dispose(); Remove-Item -LiteralPath $W -ErrorAction Stop}
}
