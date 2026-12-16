#ifndef MyAppVersion
  #define MyAppVersion "0.2.2"
#endif
#ifndef MyAppArchitectures
  #define MyAppArchitectures "x64compatible"
#endif
#define MyAppName "BookBeacon"
#define MyAppPublisher "BookBeacon Contributors"
#define MyAppExeName "BookBeacon.exe"

[Setup]
AppId={{B6E92C47-4D81-4FA3-9C52-7E3B18D064AF}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
PrivilegesRequired=lowest
ArchitecturesAllowed={#MyAppArchitectures}
ArchitecturesInstallIn64BitMode={#MyAppArchitectures}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=dist\installer
OutputBaseFilename="BookBeacon v{#MyAppVersion} Setup"
SetupIconFile=images\icons\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\BookOrbit RPC.exe"

[Files]
Source: "dist\BookBeacon\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
