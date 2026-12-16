; Inno Setup script for Monotone (Windows). Built by windows\build_windows.ps1.
; Paths are relative to this folder (windows\).
;
; What it does:
;  - asks for administrator rights and installs for everyone in Program Files
;  - adds the install folder to the system PATH (so "Monotone" works in a terminal)
;  - Start menu shortcut, optional desktop shortcut, entry in Settings -> Apps
;  - removes the per-user copy that Monotone 1.2.0 installed, if there is one
;  - closes a running Monotone first and opens the new one after an update
;  - uninstalling removes the app, its shortcuts and its PATH entry
;    (your Library and settings in %APPDATA%\Monotone are kept)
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
AppPublisherURL=https://github.com/jaydeepofficepc-web/Monotone-by-J4zz
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Monotone installer
DefaultDirName={autopf}\Monotone
DefaultGroupName=Monotone
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ChangesEnvironment=yes
OutputDir=dist
OutputBaseFilename=Monotone-Setup-Windows
SetupIconFile=..\build\Monotone.ico
UninstallDisplayIcon={app}\Monotone.exe
UninstallDisplayName=Monotone
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "addtopath"; Description: "Add Monotone to the system &PATH (lets you start it by typing ""Monotone"" in a terminal)"; GroupDescription: "System:"

[Files]
Source: "dist\Monotone\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; drop files left by an older version so stale libraries are never loaded
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Monotone"; Filename: "{app}\Monotone.exe"; AppUserModelID: "J4zz.Monotone"; Comment: "Developed by J4zz"
Name: "{autodesktop}\Monotone"; Filename: "{app}\Monotone.exe"; AppUserModelID: "J4zz.Monotone"; Tasks: desktopicon

[Run]
; normal install: offer to open it at the end
Filename: "{app}\Monotone.exe"; Description: "Open Monotone"; Flags: nowait postinstall skipifsilent runasoriginaluser
; in-app update (passes /RELAUNCH=1): reopen the new version automatically
Filename: "{app}\Monotone.exe"; Flags: nowait runasoriginaluser; Check: Relaunch

[Code]
const
  EnvKey = 'SYSTEM\CurrentControlSet\Control\Session Manager\Environment';

function PathHas(Paths, Dir: string): Boolean;
begin
  Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Paths) + ';') > 0;
end;

procedure AddToPath(Dir: string);
var
  Paths: string;
begin
  if not RegQueryStringValue(HKLM, EnvKey, 'Path', Paths) then
    Paths := '';
  if PathHas(Paths, Dir) then
    exit;
  if (Paths <> '') and (Copy(Paths, Length(Paths), 1) <> ';') then
    Paths := Paths + ';';
  RegWriteExpandStringValue(HKLM, EnvKey, 'Path', Paths + Dir);
end;

procedure RemoveFromPath(Dir: string);
var
  Paths: string;
  P: Integer;
begin
  if not RegQueryStringValue(HKLM, EnvKey, 'Path', Paths) then
    exit;
  Paths := ';' + Paths + ';';
  P := Pos(';' + Uppercase(Dir) + ';', Uppercase(Paths));
  if P = 0 then
    exit;
  Delete(Paths, P, Length(Dir) + 1);
  Paths := Copy(Paths, 2, Length(Paths) - 2);
  RegWriteExpandStringValue(HKLM, EnvKey, 'Path', Paths);
end;

{ Monotone 1.2.0 installed per user into %LOCALAPPDATA%\Programs\Monotone.
  Remove it quietly so there is only one Monotone. }
procedure RemoveOldPerUserInstall;
var
  Uninst: string;
  Code: Integer;
begin
  if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{D44B137A-FAED-43C4-9832-25E8B77D9288}_is1',
                         'UninstallString', Uninst) then
  begin
    Uninst := RemoveQuotes(Uninst);
    if FileExists(Uninst) then
      Exec(Uninst, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;

function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    RemoveOldPerUserInstall;
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('addtopath') then
      AddToPath(ExpandConstant('{app}'))
    else
      RemoveFromPath(ExpandConstant('{app}'));
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
