[Setup]
AppId={{61DAFE02-3B65-4195-930F-AAF9A019BC59}
AppName=Firmador de PDF
AppPublisher=Juan Luis Palmés Martín
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Firmador de PDF
DisableProgramGroupPage=yes
UsePreviousTasks=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
UninstallDisplayIcon={app}\Firmador de PDF.exe
OutputDir=..\dist
OutputBaseFilename=Firmador-de-PDF-{#AppVersion}-Instalador-Windows
SetupIconFile=..\build\installer.ico
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "..\dist\Firmador de PDF\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Firmador de PDF"; Filename: "{app}\Firmador de PDF.exe"
Name: "{userdesktop}\Firmador de PDF"; Filename: "{app}\Firmador de PDF.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el Escritorio"

[Run]
Filename: "{app}\Firmador de PDF.exe"; Description: "Abrir Firmador de PDF"; Flags: nowait postinstall skipifsilent
