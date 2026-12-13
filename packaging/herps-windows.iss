; Compile through herps-launcher.yml with payload-derived UTF-16 path budgets.
#ifndef Payload
  #error Payload must name a verified package folder
#endif
#ifndef Output
  #error Output must name the installer output folder
#endif
#ifndef MaxPayloadFileChars
  #error MaxPayloadFileChars must come from tools/windows_installer.py
#endif
#ifndef MaxPayloadDirChars
  #error MaxPayloadDirChars must come from tools/windows_installer.py
#endif
[Setup]
SetupIconFile=icons\herps.ico
AppId=io.herspers.herps-launcher-v3
AppName=Herps Launcher
AppVersion=3.0.0
DefaultDirName={localappdata}\Programs\Herps V3
DefaultGroupName=Herps Launcher 3
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Output}
OutputBaseFilename=Herps-Launcher-3.0.0-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\Herps Launcher\Herps Launcher.exe
[Tasks]
Name: desktopicon; Description: Create a desktop shortcut; Flags: unchecked
[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Herps Launcher 3"; Filename: "{app}\Herps Launcher\Herps Launcher.exe"
Name: "{autodesktop}\Herps Launcher 3"; Filename: "{app}\Herps Launcher\Herps Launcher.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\Herps Launcher\Herps Launcher.exe"; Description: Open Herps Launcher; Flags: nowait postinstall skipifsilent
[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if (Length(ExpandConstant('{app}')) + 1 + {#MaxPayloadFileChars} > 259) or
     (Length(ExpandConstant('{app}')) + 1 + {#MaxPayloadDirChars} > 247) then
  begin
    Result := 'This installation folder is too long for the bundled files. Choose a shorter folder. Existing game data has not been changed.';
    Exit;
  end;
  if not FileExists(ExpandConstant('{sys}\vcruntime140_1.dll')) then
    Result := 'Install the Microsoft Visual C++ x64 runtime from https://aka.ms/vc14/vc_redist.x64.exe, then run this installer again.';
end;
