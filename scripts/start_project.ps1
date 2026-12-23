param([string]$BPort)
$ErrorActionPreference='Stop'
$repoRoot=Split-Path -Parent $PSScriptRoot
$python=Join-Path $repoRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Create .venv and install requirements.txt first.' }
Set-Location -LiteralPath $repoRoot
Write-Host 'Connect both PCs to the phone hotspot or router. Connect B by USB for setup.'
Write-Host 'Stop any active batch before changing networks.'
$setupArgs=@((Join-Path $PSScriptRoot 'wifi_setup.py'))
if ($BPort) { $setupArgs+=@('--port',$BPort) }
& $python @setupArgs
if ($LASTEXITCODE -ne 0) { Write-Host 'Wi-Fi setup was not completed. Startup cancelled.';return }
$network=Get-Content -LiteralPath (Join-Path $repoRoot '.tools/inspection-network.json') -Raw | ConvertFrom-Json
Write-Host "Inspection B address: $($network.host):$($network.port)"
$listener=Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    try { $null=Invoke-RestMethod 'http://127.0.0.1:8000/api/status' -TimeoutSec 3 }
    catch { throw 'Port 8000 is occupied by another application. Close it before starting.' }
    Write-Host 'Using the gateway already running on port 8000.'
} else {
    $server=Join-Path $repoRoot 'Gateway/server.py'
    $null=New-Item -ItemType Directory -Force -Path (Join-Path $repoRoot '.tools')
    Start-Process -FilePath $python -ArgumentList @(('"'+$server+'"'),'--bind','0.0.0.0','--port','8000') -WorkingDirectory $repoRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $repoRoot '.tools/gateway-startup.stdout.log') -RedirectStandardError (Join-Path $repoRoot '.tools/gateway-startup.stderr.log')
    $ready=$false
    for ($attempt=0;$attempt -lt 20;$attempt++) {
        try { $null=Invoke-RestMethod 'http://127.0.0.1:8000/api/status' -TimeoutSec 1;$ready=$true;break }
        catch { Start-Sleep -Milliseconds 250 }
    }
    if (-not $ready) { throw 'Gateway did not start. Check .tools/gateway-startup.stderr.log.' }
}
$monitor=Join-Path $PSScriptRoot 'gateway_monitor.py'
$command='$Host.UI.RawUI.WindowTitle = ''MCT431 Gateway Results''; & '''+$python.Replace("'","''")+''' '''+$monitor.Replace("'","''")+''''
Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoLogo','-NoProfile','-NoExit','-Command',$command) -WorkingDirectory $repoRoot -WindowStyle Normal
Start-Process 'http://127.0.0.1:8000'
Write-Host 'Operator PC: open http://GATEWAY_IP:8000 using this PC hotspot IPv4 address.'
Write-Host 'In the panel enter A USB port and the B address above, then Connect stations.'
Write-Host 'Apply settings, then Start. Do not launch a second gateway server.'
