param([switch]$DemoData, [switch]$OpenCode, [string]$Blocklist = '', [int]$Port = 8765)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$serverArgs = @('-m', 'backend.server', '--port', "$Port")
if ($DemoData) { $serverArgs += '--demo-data' }
if ($OpenCode) { $serverArgs += '--opencode' }
if ($Blocklist) { $serverArgs += @('--blocklist', $Blocklist) }
if (Get-Command py -ErrorAction SilentlyContinue) {
  & py -3 @serverArgs
} else { & python @serverArgs }
