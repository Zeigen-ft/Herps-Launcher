[Setup]
AppId=HerpsLauncherFour
AppName=Herps Launcher 4
AppVersion=4.0.4
VersionInfoVersion=4.0.4.0
DefaultDirName={localappdata}\Programs\Herps 4
DefaultGroupName=Herps Launcher 4
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=Herps-4.0.4-Windows-x64-Setup
SetupIconFile=desktop\herps.ico
UninstallDisplayIcon={app}\Herps Launcher.exe
WizardStyle=modern
DisableProgramGroupPage=yes
Compression=lzma2/fast
SolidCompression=yes
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "bundle\Herps 4\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Herps Launcher 4"; Filename: "{app}\Herps Launcher.exe"; IconFilename: "{app}\Herps Launcher.exe"; AppUserModelID: "Herspers.HerpsLauncher.4"
Name: "{autodesktop}\Herps Launcher 4"; Filename: "{app}\Herps Launcher.exe"; IconFilename: "{app}\Herps Launcher.exe"; AppUserModelID: "Herspers.HerpsLauncher.4"; Tasks: desktopicon
[Run]
Filename: "{app}\Herps Launcher.exe"; Description: "Open Herps Launcher 4"; Flags: nowait postinstall skipifsilent
