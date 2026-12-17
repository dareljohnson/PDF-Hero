; PDFHero - Inno Setup 6 installer script
; Compile with:  ISCC.exe /DMyAppVersion=1.0.0 packaging\windows\installer.iss
; or run packaging\windows\build_windows.ps1, which passes the version and
; builds dist\PDFHero first.

#define MyAppName "PDFHero"
#define MyAppPublisher "PDFHero"
#define MyAppExeName "PDFHero.exe"
#define MyAppURL "https://github.com/dareljohnson/PDF-Hero"
#define MyAppId "{{7E1B8C2A-5F0D-4C3E-9A41-2D6F8B1C4E57}"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppVersion}
VersionInfoDescription=PDFHero Setup
VersionInfoProductName=PDFHero
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist\installer
OutputBaseFilename=PDFHero-{#MyAppVersion}-windows-x64-setup
SetupIconFile=..\..\pdfhero\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
LicenseFile=..\..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
MinVersion=10.0
ChangesAssociations=yes
CloseApplications=yes
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "defaultviewer"; Description: "Use PDFHero for PDF files (recommended)"; GroupDescription: "File associations:"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\PDFHero\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

; ---------------------------------------------------------------------------
; PDF file association registration
; HKA resolves to HKCU for per-user installs (the default) and HKLM when an
; administrator chooses an all-users install.  PDFHero registers a ProgID
; ("PDFHero.pdf"), an "Open with" entry, and its Capabilities so it shows up
; in Windows Settings > Apps > Default apps.
; ---------------------------------------------------------------------------
[Registry]
; Parent keys are listed before their children: Inno processes uninstall
; entries in reverse order, so children are removed before their parents.
Root: HKA; Subkey: "Software\PDFHero"; ValueType: none; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\PDFHero\Capabilities"; ValueType: none; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\PDFHero.exe"; ValueType: none; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\PDFHero.exe\shell"; ValueType: none; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PDFHero.pdf"; ValueType: string; ValueName: ""; ValueData: "PDF Document"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PDFHero.pdf"; ValueType: string; ValueName: "Content Type"; ValueData: "application/pdf"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PDFHero.pdf"; ValueType: string; ValueName: "PerceivedType"; ValueData: "document"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PDFHero.pdf"; ValueType: string; ValueName: "FriendlyTypeName"; ValueData: "PDF Document"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PDFHero.pdf\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PDFHero.pdf\shell"; ValueType: string; ValueName: ""; ValueData: "open"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\PDFHero.pdf\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\{#MyAppExeName}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "PDFHero.pdf"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\PDFHero\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "PDFHero"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\PDFHero\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Fast, private PDF viewer"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\PDFHero\Capabilities"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\{#MyAppExeName},0"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\PDFHero\Capabilities\FileAssociations"; ValueType: string; ValueName: ".pdf"; ValueData: "PDFHero.pdf"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "PDFHero"; ValueData: "Software\PDFHero\Capabilities"; Flags: uninsdeletevalue

[Code]
{ Make PDFHero the .pdf default when the user asked for it and Windows has not
  recorded a protected per-user choice yet.  If a UserChoice exists, Windows
  requires the user to confirm in Settings; the app offers a shortcut for that. }
procedure ApplyDefaultViewer();
begin
  if not WizardIsTaskSelected('defaultviewer') then
    exit;
  if RegKeyExists(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\UserChoice') then
    exit;
  RegWriteStringValue(HKCU, 'Software\Classes\.pdf', '', 'PDFHero.pdf');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    ApplyDefaultViewer();
end;
