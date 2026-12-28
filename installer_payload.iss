; Inno Setup 7 Silent Payload Script for Hybrid PySide6 Custom Installer
; Compiles the --onedir PyInstaller app into an atomic Windows installation
; engine driven silently by installer_gui/installer_app.py.

#define MyAppName "AlphaNumeric Pattern Series Generator"
#define MyAppVersion "6.0.1"
#define MyAppPublisher "Chotu TPP"
#define MyAppExeName "AlphaNumericPatternSeries.exe"
#define MyAppUserModelID "ChotuTPP.AlphaNumericPatternSeries.App"
#define MyAppId "{{D377A37-9421-4DB3-A500-481E8CA10B1A}"

#ifndef TargetArch
  #define TargetArch "x64"
#endif
#if TargetArch == "arm64"
  #define ArchAllowed "arm64"
  #define ArchMode "arm64"
#else
  #define ArchAllowed "x64compatible"
  #define ArchMode "x64compatible"
#endif

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com/tom123451989/AlphaNumericPatternSeries
AppSupportURL=https://github.com/tom123451989/AlphaNumericPatternSeries/releases
DefaultDirName={localappdata}\Programs\AlphaNumericPatternSeries
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed={#ArchAllowed}
ArchitecturesInstallIn64BitMode={#ArchMode}
OutputDir=build_release
OutputBaseFilename=payload_setup
SetupIconFile=assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName},0
UninstallDisplayName={#MyAppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
CloseApplications=yes
CloseApplicationsFilter={#MyAppExeName}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoDescription={#MyAppName} Installer Payload
VersionInfoCompany={#MyAppPublisher}
VersionInfoCopyright=Copyright (C) 2026 {#MyAppPublisher}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "startmenuicon"; Description: "Create Start Menu shortcut"
Name: "desktopicon"; Description: "Create Desktop shortcut"

[Files]
; Standalone --onedir PyInstaller bundle for rapid startup and reliable taskbar pinning
Source: "dist_onedir\AlphaNumericPatternSeries\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "assets\app_icon.ico"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "assets\app_icon.png"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "assets\documentation.html"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "assets\save_complete.wav"; DestDir: "{app}\assets"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; AppUserModelID: "{#MyAppUserModelID}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; AppUserModelID: "{#MyAppUserModelID}"; Tasks: desktopicon

[Code]
procedure TryUninstallScope(RootKey: Integer; const RegKey: string);
var
  Val: string;
  ResultCode: Integer;
begin
  if RegQueryStringValue(RootKey, RegKey, 'UninstallString', Val) then
  begin
    Val := RemoveQuotes(Val);
    if FileExists(Val) then
      Exec(Val, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
  if RegKeyExists(RootKey, RegKey) then
    RegDeleteKeyIncludingSubkeys(RootKey, RegKey);
end;

procedure CleanupPriorInstallations;
var
  RegKey: string;
begin
  RegKey := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\' + ExpandConstant('{#MyAppId}') + '_is1';
  TryUninstallScope(HKCU64, RegKey);
  TryUninstallScope(HKCU32, RegKey);
  TryUninstallScope(HKLM64, RegKey);
  TryUninstallScope(HKLM32, RegKey);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  DbFile, WalFile, ShmFile: string;
  RetainParam: string;
  ResultCode: Integer;
begin
  if CurStep = ssInstall then
  begin
    // Stop any running app process cleanly before replacing files
    Exec('taskkill.exe', '/f /im {#MyAppExeName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);

    // Upgrade cleanup: remove all prior HKCU/HKLM 64-bit and 32-bit WOW6432Node installs
    CleanupPriorInstallations;

    // Optional clean-slate database wipe only when explicitly requested via /RETAINDB=0
    RetainParam := ExpandConstant('{param:RETAINDB|1}');
    if RetainParam = '0' then
    begin
      DbFile := ExpandConstant('{localappdata}\AlphaNumericPatternSeries\series_database.sqlite3');
      WalFile := DbFile + '-wal';
      ShmFile := DbFile + '-shm';
      if FileExists(DbFile) then DeleteFile(DbFile);
      if FileExists(WalFile) then DeleteFile(WalFile);
      if FileExists(ShmFile) then DeleteFile(ShmFile);
      DelTree(ExpandConstant('{localappdata}\AlphaNumericPatternSeries\chunks'), True, True, True);
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DbFile: string;
  UserChoice: Integer;
begin
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    DbFile := ExpandConstant('{localappdata}\AlphaNumericPatternSeries\series_database.sqlite3');
    if FileExists(DbFile) then
    begin
      UserChoice := SuppressibleMsgBox(
        'Do you want to keep your saved series database and notes?' + #13#10 + #13#10 +
        'Yes = Retain saved database (Recommended)' + #13#10 +
        'No  = Permanently delete local database',
        mbConfirmation, MB_YESNO, IDYES
      );
      if UserChoice = IDNO then
      begin
        DelTree(ExpandConstant('{localappdata}\AlphaNumericPatternSeries'), True, True, True);
      end;
    end;
  end;
end;
