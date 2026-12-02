param([switch]$Audit)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $ragArgs = @()
    if ($Audit) { $ragArgs += '--audit' }
    & '.\.venv\Scripts\python.exe' -m cybertabletop.rag @ragArgs
    if ($LASTEXITCODE -ne 0) { throw 'Initialisation du RAG échouée.' }
} finally { Pop-Location }
