$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
& .\scripts\services.ps1 -Stop
docker compose -f compose.yaml -f compose.local.yaml -f compose.sample.yaml stop
