; Inno Setup script for SpeedTrackerSetup.exe (US07).
;
; Build with scripts\build_installer.bat (it runs PyInstaller first and passes the
; version), or: ISCC.exe /DAppVersion=1.0.0 packaging\installer.iss
;
; - Installs per user (no administrator rights) into %LOCALAPPDATA%\Programs\Speed Tracker.
; - User data lives in %LOCALAPPDATA%\SpeedTracker and is NOT removed on uninstall,
;   so the measurement history survives uninstalling and reinstalling.
; - Silent install for scripts/tests:
;     SpeedTrackerSetup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART [/DIR="..."] [/NOICONS]

#define AppName "Speed Tracker"
#define AppExeName "SpeedTracker.exe"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; The AppId identifies the application for upgrades and uninstall. Never change it.
AppId={{3121DD23-2E82-4B8E-9457-1CA968885CFF}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Speed Tracker project team
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\installer
OutputBaseFilename=SpeedTrackerSetup
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "bulgarian"; MessagesFile: "compiler:Languages\Bulgarian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\SpeedTracker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; There is deliberately no [UninstallDelete] section: only the program files in
; {app} are removed, never the user's database or logs in %LOCALAPPDATA%\SpeedTracker.
