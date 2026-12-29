; Inno Setup 6 installer script for Blood-Fabushi (Windows x86_64)
#ifndef AppVersion
  #define AppVersion "4.0.0-beta.2"
#endif
#ifndef AppName
  #define AppName "Fabushi Beta"
#endif
#ifndef InstallDirName
  #define InstallDirName "Fabushi Beta"
#endif
#ifndef AppId
  #define AppId "{{E7B41E5A-9C30-4E7A-9B61-5D12C4F88B01}"
#endif
#ifndef StageDir
  #define StageDir "stage"
#endif
#ifndef OutDir
  #define OutDir "out"
#endif
#ifndef OutBaseFilename
  #define OutBaseFilename "Fabushi-4.0.0-beta.2-windows-x86_64-setup"
#endif
#ifndef IconPath
  #define IconPath "..\..\assets\icons\AppIcon-Beta.ico"
#endif

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Fabushi
AppPublisherURL=https://github.com/bhrumom/blood-fabushi
AppSupportURL=https://github.com/bhrumom/blood-fabushi/issues
DefaultDirName={autopf}\{#InstallDirName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutDir}
OutputBaseFilename={#OutBaseFilename}
SetupIconFile={#IconPath}
UninstallDisplayIcon={app}\Fabushi.exe
UninstallDisplayName={#AppName}
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ChangesEnvironment=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "addtopath"; Description: "Add Fabushi CLI & Services (fabushi, fabushi-server, fabushi-tui) to PATH"; GroupDescription: "CLI & Background Services:"

[Files]
Source: "{#StageDir}\Fabushi.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\bin\*"; DestDir: "{app}\bin"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "{#StageDir}\assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "{#StageDir}\deploy\*"; DestDir: "{app}\deploy"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "{#StageDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#StageDir}\AGENTS.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#StageDir}\docker-compose.yml"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Registry]
Root: HKCU; Subkey: "Software\Classes\fabushi"; ValueType: string; ValueName: ""; ValueData: "URL:Fabushi Protocol"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\fabushi"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\fabushi\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Fabushi.exe"" ""%1"""

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Fabushi.exe"
Name: "{group}\Fabushi Terminal UI"; Filename: "{app}\bin\fabushi-tui.exe"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Fabushi.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Fabushi.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure GetEnvRegLocation(var RootKey: Integer; var SubKey: String);
begin
  if IsAdminInstallMode then
  begin
    RootKey := HKEY_LOCAL_MACHINE;
    SubKey := 'SYSTEM\CurrentControlSet\Control\Session Manager\Environment';
  end
  else
  begin
    RootKey := HKEY_CURRENT_USER;
    SubKey := 'Environment';
  end;
end;

procedure EnvAddPath(PathToAdd: String);
var
  RootKey: Integer;
  SubKey: String;
  Paths: String;
  P: Integer;
  Entry: String;
  Remaining: String;
begin
  GetEnvRegLocation(RootKey, SubKey);
  if not RegQueryStringValue(RootKey, SubKey, 'Path', Paths) then
    Paths := '';

  Remaining := Paths;
  while Remaining <> '' do
  begin
    P := Pos(';', Remaining);
    if P > 0 then
    begin
      Entry := Trim(Copy(Remaining, 1, P - 1));
      Remaining := Copy(Remaining, P + 1, Length(Remaining) - P);
    end
    else
    begin
      Entry := Trim(Remaining);
      Remaining := '';
    end;
    if (Entry <> '') and (CompareText(Entry, PathToAdd) = 0) then
      exit;
  end;

  if (Paths <> '') and (Paths[Length(Paths)] <> ';') then
    Paths := Paths + ';';
  Paths := Paths + PathToAdd;
  RegWriteExpandStringValue(RootKey, SubKey, 'Path', Paths);
end;

procedure EnvRemovePath(PathToRemove: String);
var
  RootKey: Integer;
  SubKey: String;
  Paths: String;
  NewPaths: String;
  P: Integer;
  Entry: String;
  Remaining: String;
  Changed: Boolean;
begin
  GetEnvRegLocation(RootKey, SubKey);
  if not RegQueryStringValue(RootKey, SubKey, 'Path', Paths) then
    exit;

  NewPaths := '';
  Remaining := Paths;
  Changed := False;
  while Remaining <> '' do
  begin
    P := Pos(';', Remaining);
    if P > 0 then
    begin
      Entry := Trim(Copy(Remaining, 1, P - 1));
      Remaining := Copy(Remaining, P + 1, Length(Remaining) - P);
    end
    else
    begin
      Entry := Trim(Remaining);
      Remaining := '';
    end;
    if Entry = '' then
      continue;
    if CompareText(Entry, PathToRemove) = 0 then
    begin
      Changed := True;
      continue;
    end;
    if NewPaths <> '' then
      NewPaths := NewPaths + ';';
    NewPaths := NewPaths + Entry;
  end;

  if Changed then
    RegWriteExpandStringValue(RootKey, SubKey, 'Path', NewPaths);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('addtopath') then
      EnvAddPath(ExpandConstant('{app}\bin'));
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    EnvRemovePath(ExpandConstant('{app}\bin'));
end;
