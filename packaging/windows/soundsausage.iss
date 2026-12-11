; Inno Setup script for the Windows installer. Built by tools/build_windows.ps1:
;   iscc /DAppVersion=<version> /DAppFiles=<dist\SoundSausage> /DOutputDir=<dist> packaging\windows\soundsausage.iss
; Installs per user by default (no administrator rights needed); the first page offers "for all users" as well.
#ifndef AppVersion
  #error AppVersion is required
#endif
#ifndef AppFiles
  #define AppFiles "..\..\dist\SoundSausage"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

[Setup]
AppId={{F6A1A7ED-763D-4A48-A238-01618FEEDED8}
AppName=SoundSausage
AppVersion={#AppVersion}
AppVerName=SoundSausage {#AppVersion}
AppPublisher=SoundSausage
AppPublisherURL=https://github.com/rene-timmermans/SoundSausage
AppSupportURL=https://github.com/rene-timmermans/SoundSausage/issues
AppUpdatesURL=https://github.com/rene-timmermans/SoundSausage/releases/latest
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\SoundSausage
DefaultGroupName=SoundSausage
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\..\LICENSE
SetupIconFile=..\..\build\soundsausage.ico
UninstallDisplayIcon={app}\SoundSausage.exe
UninstallDisplayName=SoundSausage
OutputDir={#OutputDir}
OutputBaseFilename=soundsausage-{#AppVersion}-windows-x64-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes
CloseApplications=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; an update replaces the program folder completely, so no stale files of an older version stay behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#AppFiles}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\SoundSausage"; Filename: "{app}\SoundSausage.exe"; AppUserModelID: "SoundSausage.SoundSausage"
Name: "{autodesktop}\SoundSausage"; Filename: "{app}\SoundSausage.exe"; AppUserModelID: "SoundSausage.SoundSausage"; Tasks: desktopicon

[Registry]
; "Open with" in Explorer for WAV, MP3 and SoundSausage projects; the user's default program is left alone.
Root: HKA; Subkey: "Software\Classes\Applications\SoundSausage.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "SoundSausage"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\SoundSausage.exe\DefaultIcon"; ValueType: string; ValueData: """{app}\SoundSausage.exe"",0"
Root: HKA; Subkey: "Software\Classes\Applications\SoundSausage.exe\shell\open\command"; ValueType: string; ValueData: """{app}\SoundSausage.exe"" ""%1"""
Root: HKA; Subkey: "Software\Classes\Applications\SoundSausage.exe\SupportedTypes"; ValueType: string; ValueName: ".wav"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\SoundSausage.exe\SupportedTypes"; ValueType: string; ValueName: ".mp3"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\SoundSausage.exe\SupportedTypes"; ValueType: string; ValueName: ".celp"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\.wav\OpenWithList\SoundSausage.exe"; ValueType: none; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\.mp3\OpenWithList\SoundSausage.exe"; ValueType: none; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\.celp\OpenWithList\SoundSausage.exe"; ValueType: none; Flags: uninsdeletekey

[Run]
Filename: "{app}\SoundSausage.exe"; Description: "{cm:LaunchProgram,SoundSausage}"; Flags: nowait postinstall skipifsilent
