; Inno Setup script for Vistle. CI calls:
;   ISCC.exe /DAppVersion=0.2.0 packaging\windows\vistle.iss
; Expects the PyInstaller onedir build in dist\Vistle\.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{A42D4366-8535-4A92-B184-425D9CA51947}
AppName=Vistle
AppVersion={#AppVersion}
AppVerName=Vistle Beta {#AppVersion}
AppPublisher=Mohammed Sannan
AppPublisherURL=https://github.com/m-sannan/vistle
AppSupportURL=https://github.com/m-sannan/vistle/issues
DefaultDirName={localappdata}\Programs\Vistle
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist\installer
OutputBaseFilename=Vistle-Setup-{#AppVersion}
VersionInfoVersion={#AppVersion}.0
VersionInfoDescription=Vistle Beta Setup
SetupIconFile=..\icons\vistle.ico
UninstallDisplayIcon={app}\Vistle.exe
UninstallDisplayName=Vistle
LicenseFile=..\..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Do not reuse the task choices from a previous install: a box left unticked once
; would stay unticked for every later install.
UsePreviousTasks=no
CloseApplications=yes
RestartApplications=no
; Code signing, only when CI passes /DSignInstaller=1 and a /Svistlesign=... command
; (see packaging/SIGNING.md). Local and unsigned builds skip this.
#ifdef SignInstaller
SignTool=vistlesign
SignedUninstaller=yes
#endif

[Tasks]
Name: "startup"; Description: "Start Vistle when I sign in to Windows"; GroupDescription: "Options:"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Options:"; Flags: unchecked

[Files]
Source: "..\..\dist\Vistle\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Vistle"; Filename: "{app}\Vistle.exe"
Name: "{autodesktop}\Vistle"; Filename: "{app}\Vistle.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Vistle"; ValueData: """{app}\Vistle.exe"" --background"; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\Vistle.exe"; Description: "Open Vistle now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Vistle.exe"; Flags: runhidden; RunOnceId: "StopVistle"
; Your triggers in %LOCALAPPDATA%\Vistle are kept, so a reinstall picks them up.

[Code]
// A running Vistle holds the single-instance mutex and the microphone. Close it
// before files are replaced, then check that nothing else (for example a copy
// started from Python with run.bat) still holds the mutex.
function VistleMutexHeld(): Boolean;
var
  rc: Integer;
begin
  Result := False;
  if Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -Command "$m=$null; if ([System.Threading.Mutex]::TryOpenExisting(''Local\Vistle_SingleInstance_Mutex_98234'', [ref]$m)) { $m.Dispose(); exit 1 } else { exit 0 }"',
    '', SW_HIDE, ewWaitUntilTerminated, rc) then
    Result := (rc = 1);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  rc: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Vistle.exe', '', SW_HIDE, ewWaitUntilTerminated, rc);
  Sleep(1000);
  if VistleMutexHeld() then
    SuppressibleMsgBox(
      'Another copy of Vistle is still running, probably one started from Python (run.bat).' + #13#10 + #13#10 +
      'Close that window (or press Ctrl+C in it) and then click OK, otherwise the new Vistle will not be able to start.',
      mbInformation, MB_OK, IDOK);
  Result := '';
end;

// UsePreviousTasks=no leaves the sign-in box free to be unticked on a reinstall,
// but the [Registry] entry is only ever written, never removed. When the box is
// unticked, delete the Run value an earlier install wrote (same key and name).
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not WizardIsTaskSelected('startup') then
      RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Vistle');
  end;
end;
