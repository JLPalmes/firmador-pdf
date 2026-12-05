param([string]$Python = "python")
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $version = '1.0.1'
    $iscc = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'
    if (!(Test-Path -LiteralPath $iscc)) { throw "No se encontró Inno Setup 6." }
    New-Item -ItemType Directory -Force build/native | Out-Null
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    & $compiler /nologo /out:build\native\WindowsIdentity.exe native\WindowsIdentity.cs
    if ($LASTEXITCODE) { throw "No se pudo compilar el acceso al almacén de Windows." }
    & $Python collect_notices.py build/third-party-notices
    if ($LASTEXITCODE) { throw 'No se pudieron recopilar las licencias.' }
    & $Python -m PyInstaller --noconfirm --onedir --windowed --collect-data tkinterdnd2 --collect-data pypdfium2 --collect-all pypdfium2_raw --name "Firmador de PDF" --icon icon.png --add-data "icon.png;." --add-data "LICENSE;." --add-data "build/third-party-notices;third-party-notices" --add-binary "build/native/WindowsIdentity.exe;." app.py
    if ($LASTEXITCODE) { throw "No se pudo empaquetar el firmador." }
    & $Python -c "from PIL import Image; Image.open('icon.png').save('build/installer.ico')"
    if ($LASTEXITCODE) { throw "No se pudo preparar el icono del instalador." }
    & $iscc "/DAppVersion=$version" windows/installer.iss
    if ($LASTEXITCODE) { throw "No se pudo generar el instalador." }
} finally {
    Pop-Location
}
