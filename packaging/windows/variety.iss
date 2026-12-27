; Variety for Windows: per-user installer (TP-9.2 ISS-01; D9-4; U9-8).
; Compiled by packaging\windows\build.py stage 2:
;   ISCC.exe /DAppVersion=<varietyconfig __version__> /O<clone>\dist\installer variety.iss
; Relative paths resolve from this folder. The AppId GUID is written here only; build.APP_ID
; reads it from this file (S8, W2-SE1 F-5).

#ifndef AppVersion
  #error AppVersion is not defined: compile with /DAppVersion=<version> (build.py stage 2)
#endif

[Setup]
AppId={{1051E055-8B9C-44FC-B492-69168F5B8D90}
AppName=Variety
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Variety
DefaultGroupName=Variety
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=VarietySetup-{#AppVersion}
LicenseFile=..\..\dist\Variety\THIRD_PARTY_NOTICES.txt
UninstallDisplayIcon={app}\Variety.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "..\..\dist\Variety\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Variety\Variety"; Filename: "{app}\Variety.exe"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Names: TArrayOfString;
  I: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    if RegGetValueNames(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', Names) then
      for I := 0 to GetArrayLength(Names) - 1 do
        if Pos('Variety', Names[I]) = 1 then
          RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', Names[I]);
  end;
end;
