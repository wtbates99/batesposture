; Inno Setup recipe: iscc /DVersion=1.2.0 packaging\windows.iss
[Setup]
AppId={{6B0E3C1B-0B5C-4E0B-9C57-2F0E8E1D7A42}
AppName=BatesPosture
AppVersion={#Version}
AppPublisher=William Bates
AppPublisherURL=https://github.com/wtbates99/batesposture
; Installs for the current user, so it never asks for an administrator.
PrivilegesRequired=lowest
DefaultDirName={autopf}\BatesPosture
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=batesposture\static\icon.ico
UninstallDisplayIcon={app}\BatesPosture.exe
WizardStyle=modern
CloseApplications=yes
SourceDir=..
OutputDir=dist
OutputBaseFilename=BatesPosture-windows-setup

[Tasks]
Name: startup; Description: "Start BatesPosture when I sign in"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\BatesPosture\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\BatesPosture"; Filename: "{app}\BatesPosture.exe"
Name: "{userstartup}\BatesPosture"; Filename: "{app}\BatesPosture.exe"; Tasks: startup

[Run]
Filename: "{app}\BatesPosture.exe"; Description: "Open BatesPosture"; Flags: nowait postinstall skipifsilent
