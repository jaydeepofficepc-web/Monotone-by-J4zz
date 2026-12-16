; Inno Setup script for Monotone (Windows). Built by windows\build_windows.ps1.
; Paths are relative to this folder (windows\).
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{D44B137A-FAED-43C4-9832-25E8B77D9288}
AppName=Monotone
AppVersion={#AppVersion}
AppVerName=Monotone {#AppVersion}
AppPublisher=J4zz
AppCopyright=Developed by J4zz
AppComments=Black & white YouTube player and downloader. Developed by J4zz.
DefaultDirName={localappdata}\Programs\Monotone
DefaultGroupName=Monotone
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Monotone-Setup-{#AppVersion}
SetupIconFile=..\build\Monotone.ico
UninstallDisplayIcon={app}\Monotone.exe
UninstallDisplayName=Monotone
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "dist\Monotone\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; drop files left by an older version so stale libraries are never loaded
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Monotone"; Filename: "{app}\Monotone.exe"; AppUserModelID: "J4zz.Monotone"
Name: "{autodesktop}\Monotone"; Filename: "{app}\Monotone.exe"; AppUserModelID: "J4zz.Monotone"; Tasks: desktopicon

[Run]
Filename: "{app}\Monotone.exe"; Description: "Open Monotone"; Flags: nowait postinstall skipifsilent
