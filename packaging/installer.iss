; Inno Setup 6 script for the RADTHERM Windows installer.
; Build: python scripts/build_release.py   (passes /DAppVersion=<radtherm.__version__>)
; or:    iscc /DAppVersion=1.0.0 packaging\installer.iss   (after the PyInstaller build)
; Input: dist\RADTHERM\ (one-folder build). Output: dist\installer\RADTHERM-Setup-<version>.exe

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "RADTHERM"
#define AppPublisher "RADTHERM Group 3, Shaggar Institute of Technology"
#define AppExe "RADTHERM.exe"
#define CliExe "radtherm-cli.exe"
#define SourceDir "..\dist\RADTHERM"

[Setup]
AppId={{EF7446A0-6FC4-4230-952E-601DB0298F77}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppComments=Educational thermal-hydraulics of a simplified PWR fuel channel (not for licensing or safety decisions)
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=commandline dialog
LicenseFile=..\LICENSE
InfoBeforeFile=disclaimer.txt
SetupIconFile=assets\radtherm.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName} {#AppVersion}
OutputDir=..\dist\installer
OutputBaseFilename=RADTHERM-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
DisableProgramGroupPage=auto

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{group}\{#AppName} command line"; Filename: "{cmd}"; Parameters: "/k ""cd /d ""{app}"" && {#CliExe} --help"""; WorkingDir: "{app}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: dirifempty; Name: "{app}"

[Messages]
UninstalledAll=%1 was removed from your computer.%n%nYour RADTHERM settings and run logs were kept; they are in %LOCALAPPDATA%\RADTHERM\radtherm (delete that folder to remove them too).
