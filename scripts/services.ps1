param([switch]$Stop)
$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$root=(Get-Location).Path
$env:PYTHONUTF8='1'
$env:PYTHONPATH=$root
$env:Path="D:\ymy\Code\nvm\v22.14.0;$env:Path"
$python=Join-Path $root '.venv\Scripts\python.exe'
function Invoke-EtlService([string]$Name,[string[]]$Arguments,[string]$Executable=$python) {
    $file="storage/$Name.pid"
    if(Test-Path $file){
        $proc=Get-CimInstance Win32_Process -Filter "ProcessId=$(Get-Content $file)"
        if ($proc -and ($proc.CommandLine -like "*$root*" -or $proc.ExecutablePath -like "$root*")){
            if(-not $Stop){return}
            # 仅处理本项目记录的 Python 启动器及其直接子进程。
            Get-CimInstance Win32_Process -Filter "ParentProcessId=$($proc.ProcessId)" | Where-Object { $_.Name -in @('python.exe','node.exe','esbuild.exe') } | ForEach-Object {Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue}
            Stop-Process -Id $proc.ProcessId -ErrorAction SilentlyContinue
        }
    }
    if($Stop){return}
    $process=Start-Process -FilePath $Executable -ArgumentList $Arguments -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput "$root\logs\$Name.stdout.log" -RedirectStandardError "$root\logs\$Name.stderr.log"
    $process.Id | Set-Content $file
    Write-Host "$Name PID $($process.Id)"
}
Invoke-EtlService 'api' @('main.py')
Invoke-EtlService 'worker' @('-m','celery','-A','workers.tasks:app','worker','--pool=solo','--concurrency=1','--loglevel=WARNING','--without-gossip','--without-mingle')
Invoke-EtlService 'beat' @('-m','celery','-A','workers.tasks:app','beat','--loglevel=WARNING','--schedule=storage/beat.db')
