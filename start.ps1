param([switch]$WithMySQL)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
$env:Path="D:\ymy\Code\nvm\v22.14.0;$env:Path"
function Confirm-EtlExit { if ($LASTEXITCODE -ne 0) {throw "ETL start failed, exit code $LASTEXITCODE"} }
docker info --format '{{.ServerVersion}}' 2>$null
if ($LASTEXITCODE -ne 0) {docker desktop start; Confirm-EtlExit}
python scripts/setup.py
Confirm-EtlExit
uv sync --frozen --python 3.13
Confirm-EtlExit
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -m scripts.images
Confirm-EtlExit
$dc = @('compose','-f','compose.yaml','-f','compose.local.yaml')
if ($WithMySQL) {
    & $python -m scripts.sample
    Confirm-EtlExit
    $dc+=@('-f','compose.sample.yaml')
}
docker @dc up -d --pull never --wait --wait-timeout 90
Confirm-EtlExit
for($i=0;$i -lt 30;$i++){
    try{Invoke-RestMethod http://127.0.0.1:18200/v1/sys/health -TimeoutSec 2 | Out-Null;break}catch{Start-Sleep -Seconds 1}
}
& $python -m scripts.vault
Confirm-EtlExit
& $python -m scripts.bootstrap
Confirm-EtlExit
if (!(Test-Path 'frontend/node_modules/vite/bin/vite.js')){
    Push-Location frontend
    try {npm.cmd ci --no-audit --no-fund; Confirm-EtlExit}finally{Pop-Location}
}
Push-Location frontend
try {npm.cmd run build; Confirm-EtlExit}finally{Pop-Location}
& .\scripts\services.ps1
for($i=0;$i -lt 40;$i++){
    try {
        $state=Invoke-RestMethod http://127.0.0.1:8028/api/health/ready -TimeoutSec 5
        if($state.PostgreSQL -and $state.Redis -and $state.Zeta -and $state.Vault -and $state.Worker -and $state.Beat){
            Invoke-WebRequest http://127.0.0.1:8028/ -UseBasicParsing -TimeoutSec 4 | Out-Null
            Write-Host 'Ready: http://127.0.0.1:8028/   Local accounts: .env (INIT_*)'
            return
        }
    } catch {}
    Start-Sleep -Seconds 2
}
throw 'Readiness failed. Check logs/ and docker compose ps.'
