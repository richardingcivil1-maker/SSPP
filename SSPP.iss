; Instalador de SSPP (Inno Setup 6). Se compila con crear_instalador.bat
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

[Setup]
AppId={{8C1F6E2A-5B3D-4E7A-9C11-2F4B6D8E0A13}
AppName=SSPP
AppVersion={#MyAppVersion}
AppVerName=SSPP {#MyAppVersion}
AppPublisher=Richard Aguilar Hinostroza
AppComments=Sistema de Presupuesto y Especificaciones Técnicas
DefaultDirName={autopf}\SSPP
DefaultGroupName=SSPP
DisableProgramGroupPage=yes
; Igual que SIGO: se instala para el usuario, sin pedir administrador
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=instalador
OutputBaseFilename=SSPP-Setup-{#MyAppVersion}
SetupIconFile=sspp\recursos\sspp.ico
UninstallDisplayIcon={app}\SSPP.exe
UninstallDisplayName=SSPP {#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\SSPP\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\SSPP"; Filename: "{app}\SSPP.exe"
Name: "{group}\Desinstalar SSPP"; Filename: "{uninstallexe}"
Name: "{autodesktop}\SSPP"; Filename: "{app}\SSPP.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SSPP.exe"; Description: "{cm:LaunchProgram,SSPP}"; Flags: nowait postinstall skipifsilent
