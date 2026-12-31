; Inno Setup recipe. For the current Windows user only, so it never asks for administrator rights.
; Run after PyInstaller: it packs dist\BudByte into dist\BudByte-Setup.exe.
#define Root "..\..\.."
#define Version "0.1.0"

[Setup]
; Never change AppId: an update finds the installed version by it.
AppId={{6B0B1C52-6B0E-4B53-9A0B-6D2F3C1C7A11}
AppName=BudByte
AppVersion={#Version}
AppPublisher=BudByte
AppPublisherURL=https://github.com/IBM07/bud_byte
DefaultDirName={localappdata}\Programs\BudByte
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#Root}\dist
OutputBaseFilename=BudByte-Setup
SetupIconFile={#Root}\build\pc\budbyte\budbyte.ico
UninstallDisplayIcon={app}\BudByte.exe
WizardStyle=modern
; PrepareToInstall below closes the running BudByte.
CloseApplications=no

[InstallDelete]
; Files of the old version that the new one no longer has.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Root}\dist\BudByte\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\BudByte"; Filename: "{app}\BudByte.exe"

[Registry]
; Only the first time: later the switch in BudByte's own window decides.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "BudByte"; ValueData: """{app}\BudByte.exe"" --quiet"; Check: FirstTime

[Run]
Filename: "{app}\BudByte.exe"; Description: "Start BudByte"; Flags: postinstall nowait skipifsilent

[UninstallRun]
; Closes BudByte, then removes the key, the settings and the start at sign-in.
Filename: "{app}\BudByte.exe"; Parameters: "--forget"; Flags: waituntilterminated; RunOnceId: "forget"

[Code]
var
  IsFirst: Boolean;

function FirstTime: Boolean;
begin
  Result := IsFirst;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  IsFirst := not FileExists(ExpandConstant('{app}\BudByte.exe'));
  if not IsFirst then
    if not Exec(ExpandConstant('{app}\BudByte.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then
      Result := 'BudByte is still running. Close it from its icon near the clock, then try again.';
end;
