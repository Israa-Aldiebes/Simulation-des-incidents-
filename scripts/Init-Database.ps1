$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    & '.\.venv\Scripts\python.exe' -m cybertabletop.init_db
    if ($LASTEXITCODE -ne 0) { throw 'Initialisation de la base échouée.' }
} finally { Pop-Location }
