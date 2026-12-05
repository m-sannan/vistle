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
AppVerName=Vistle {#AppVersion}
AppPublisher=Mohammed Sannan
AppPublisherURL=https://github.com/m-sannan/vistle
AppSupportURL=https://github.com/m-sannan/vistle/issues
DefaultDirName={localappdata}\Programs\Vistle
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist\installer
OutputBaseFilename=VistleSetup-{#AppVersion}
SetupIconFile=..\icons\vistle.ico
UninstallDisplayIcon={app}\Vistle.exe
UninstallDisplayName=Vistle
LicenseFile=..\..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "startup"; Description: "Start Vistle when I sign in to Windows"; GroupDescription: "Options:"; Flags: unchecked
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Options:"; Flags: unchecked

[Files]
Source: "..\..\dist\Vistle\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Vistle"; Filename: "{app}\Vistle.exe"
Name: "{autodesktop}\Vistle"; Filename: "{app}\Vistle.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Vistle"; ValueData: """{app}\Vistle.exe"""; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\Vistle.exe"; Description: "Open Vistle now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Vistle.exe"; Flags: runhidden; RunOnceId: "StopVistle"
; Your triggers in %LOCALAPPDATA%\Vistle are kept, so a reinstall picks them up.
