; Inno Setup script for Smart Titan Controls.
;
;   iscc packaging\installer.iss
;
; Build the application first (packaging\build.ps1); this script packages what
; PyInstaller produced.
;
; Two deliberate choices:
;
; * **Per-user install, no administrator.** STC touches nothing outside the
;   user's own profile, so demanding elevation would be asking for a privilege
;   it does not use. It also means the installer runs on a locked-down machine.
;
; * **The uninstaller leaves your data alone by default.** The database, logs
;   and backups live in %LOCALAPPDATA%, and uninstalling an application is not
;   consent to delete the work done with it. The final page offers the deletion
;   explicitly, unticked.

#define AppName        "Smart Titan Controls"
#define AppShortName   "SmartTitanControls"
#define AppVersion     "0.1.0"
#define AppPublisher   "Smart Titan Controls"
#define AppExeName     "SmartTitanControls.exe"
#define SourceDir      "..\dist\Smart Titan Controls"

[Setup]
AppId={{8F3C1A62-5D74-4E2B-9C48-1B7A0E9D33F1}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=no
OutputDir=..\dist\installer
OutputBaseFilename={#AppShortName}-{#AppVersion}-setup
SetupIconFile=..\assets\icons\stc.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
MinVersion=10.0
; Per-user by default: no UAC prompt, and nothing written outside the profile.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "startupicon"; Description: "Start {#AppName} when I sign in"; \
    GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: startupicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Start {#AppName}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; PyInstaller's bundle writes nothing back into {app}, but a stale __pycache__
; from a sideloaded plugin would otherwise leave the directory behind.
Type: filesandordirs; Name: "{app}\_internal\__pycache__"

[Code]
var
  DataPage: TInputOptionWizardPage;

procedure InitializeWizard;
begin
  DataPage := CreateInputOptionPage(
    wpSelectTasks,
    'Your data',
    'Where Smart Titan Controls keeps your information',
    'Projects, tasks, notes and settings are stored in your user profile' + #13#10 +
    '(%LOCALAPPDATA%\SmartTitanControls). Nothing is sent anywhere, and no' + #13#10 +
    'account is required.' + #13#10 + #13#10 +
    'Uninstalling leaves that folder in place unless you ask otherwise.',
    False, False);
end;

function ShouldRemoveData(): Boolean;
var
  Response: Integer;
begin
  Response := MsgBox(
    'Also delete your Smart Titan Controls data?' + #13#10 + #13#10 +
    'This removes the database, backups and logs in your user profile.' + #13#10 +
    'Choose No to keep them — a future install will pick them back up.',
    mbConfirmation, MB_YESNO or MB_DEFBUTTON2);
  Result := Response = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\SmartTitanControls');
    if DirExists(DataDir) and ShouldRemoveData() then
      DelTree(DataDir, True, True, True);
  end;
end;
