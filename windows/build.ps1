param([string]$Python = "python")
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    New-Item -ItemType Directory -Force build/native | Out-Null
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    & $compiler /nologo /out:build\native\WindowsIdentity.exe native\WindowsIdentity.cs
    if ($LASTEXITCODE) { throw "No se pudo compilar el acceso al almacén de Windows." }
    & $Python -m PyInstaller --noconfirm --onefile --windowed --name Firmador-de-PDF-0.1.1-Windows --add-binary "build/native/WindowsIdentity.exe;." app.py
    if ($LASTEXITCODE) { throw "No se pudo empaquetar el firmador." }
} finally {
    Pop-Location
}
