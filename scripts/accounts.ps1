# Local initial account lookup. Never include the output in screenshots or submissions.
Set-Location (Split-Path -Parent $PSScriptRoot)
Get-Content -LiteralPath .env | Where-Object { $_ -match '^INIT_(MAKER|CHECKER|SECURITY|OPERATOR|AUDITOR)=' } | ForEach-Object {
    $pair=$_.Split('=',2)
    [PSCustomObject]@{Account=$pair[0].Substring(5).ToLower();Password=$pair[1]}
} | Format-Table -AutoSize
