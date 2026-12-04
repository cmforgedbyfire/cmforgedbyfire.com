$ErrorActionPreference = 'Stop'
$taskName = 'Scotts Trading Post eBay Sync'
$scriptPath = Join-Path $PSScriptRoot 'ebay_service.py'
$pythonPath = (& python -c 'import sys; print(sys.executable)').Trim()
$pythonWindowless = Join-Path (Split-Path $pythonPath) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonWindowless)) { throw 'The windowless Python runtime was not found.' }
$owner = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $pythonWindowless -Argument ('"' + $scriptPath + '" --run') -WorkingDirectory $PSScriptRoot
$timer = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$logon = New-ScheduledTaskTrigger -AtLogOn -User $owner
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 4) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId $owner -LogonType Interactive -RunLevel Limited
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing -and ($existing.Actions.Arguments -notlike '*ebay_service.py*')) { throw 'A different task already uses this name.' }
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($timer, $logon) -Settings $settings -Principal $principal -Description 'Verify eBay deletion notices every 5 minutes and refresh the public inventory about every 15 minutes. Credentials stay in private user storage.' -Force | Out-Null
Start-ScheduledTask -TaskName $taskName
Write-Output 'Trading Post task installed. Inventory requests wait for seller authorization.'
