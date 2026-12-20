; fitskit Windows installer (Inno Setup 6). One setup .exe that installs two apps:
;   fitskit           - the window app (fitskit-gui.exe)
;   fitskit terminal  - the command app (fitskit.exe in a ready-made command window)
; plus the user manual (HTML + PDF). Build with packaging\build_installer.ps1, which passes
; /DAppVersion=... and /O"<output folder>". Installs per user: no administrator rights needed.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define Dist "..\..\dist\fitskit"

[Setup]
AppId={{6C1E2F0A-5B7D-4E2B-9C1F-F175C17A0001}
AppName=fitskit
AppVersion={#AppVersion}
AppVerName=fitskit {#AppVersion}
AppPublisher=fitskit
AppComments=Look at, calibrate and measure astronomy FITS images
DefaultDirName={autopf}\fitskit
DefaultGroupName=fitskit
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=fitskit-setup-{#AppVersion}
SetupIconFile=..\..\src\fitskit\theme\fitskit.ico
UninstallDisplayIcon={app}\fitskit-gui.exe
UninstallDisplayName=fitskit {#AppVersion}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ChangesEnvironment=yes
CloseApplications=yes
InfoBeforeFile=welcome.txt

[Types]
Name: "full"; Description: "Both apps (recommended)"
Name: "custom"; Description: "Choose"; Flags: iscustom

[Components]
Name: "gui"; Description: "fitskit - the window app (click, see, measure)"; Types: full custom
Name: "cli"; Description: "fitskit terminal - the command app (type commands, repeat work)"; Types: full custom

[Tasks]
Name: "desktopicon"; Description: "Desktop icon for the window app"; Components: gui
Name: "terminalicon"; Description: "Desktop icon for the terminal app"; Components: cli; Flags: unchecked
Name: "addpath"; Description: "Let 'fitskit' work in any command window (adds it to your PATH)"; Components: cli

[Files]
; one shared program folder; both apps use it
Source: "{#Dist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "install.ps1,uninstall.ps1,desktop.ini"
Source: "fitskit-terminal.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\src\fitskit\manual\index.html"; DestDir: "{app}\manual"; Flags: ignoreversion
Source: "..\..\src\fitskit\manual\img\*"; DestDir: "{app}\manual\img"; Flags: ignoreversion
Source: "..\..\docs\fitskit-user-manual.pdf"; DestDir: "{app}\manual"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\fitskit"; Filename: "{app}\fitskit-gui.exe"; WorkingDir: "{userdocs}"; Comment: "fitskit window app"; Components: gui
Name: "{group}\fitskit tutorial"; Filename: "{app}\fitskit-gui.exe"; Parameters: "--tutorial"; WorkingDir: "{userdocs}"; Comment: "Step-by-step lessons with practice data"; Components: gui
Name: "{group}\fitskit terminal"; Filename: "{app}\fitskit-terminal.cmd"; WorkingDir: "{userdocs}"; IconFilename: "{app}\fitskit.exe"; Comment: "A command window where fitskit works"; Components: cli
Name: "{group}\fitskit user manual"; Filename: "{app}\manual\index.html"; IconFilename: "{app}\fitskit.exe"; Comment: "How to use both apps, every command"
Name: "{group}\fitskit user manual (PDF)"; Filename: "{app}\manual\fitskit-user-manual.pdf"; Check: PdfExists
Name: "{group}\Uninstall fitskit"; Filename: "{uninstallexe}"
Name: "{userdesktop}\fitskit"; Filename: "{app}\fitskit-gui.exe"; WorkingDir: "{userdocs}"; Tasks: desktopicon
Name: "{userdesktop}\fitskit terminal"; Filename: "{app}\fitskit-terminal.cmd"; WorkingDir: "{userdocs}"; IconFilename: "{app}\fitskit.exe"; Tasks: terminalicon

[Run]
Filename: "{app}\fitskit.exe"; Parameters: "selftest --no-gui"; Description: "Check the installation (about 30 seconds)"; Flags: postinstall skipifsilent
Filename: "{app}\manual\index.html"; Description: "Open the user manual"; Flags: postinstall skipifsilent shellexec unchecked
Filename: "{app}\fitskit-gui.exe"; Description: "Start fitskit"; WorkingDir: "{userdocs}"; Flags: postinstall skipifsilent nowait; Components: gui

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal\__pycache__"

[Code]
const EnvKey = 'Environment';

function PdfExists: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\manual\fitskit-user-manual.pdf'));
end;

{ Read and write the raw PATH value so entries like %USERPROFILE%\... stay as they are. }
function PathHas(const Dir: string; const Path: string): Boolean;
begin
  Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Path) + ';') > 0;
end;

procedure AddToPath(const Dir: string);
var Path: string;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Path) then Path := '';
  if PathHas(Dir, Path) then exit;
  if (Path <> '') and (Path[Length(Path)] <> ';') then Path := Path + ';';
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Path + Dir);
end;

procedure RemoveFromPath(const Dir: string);
var Path: string; P: Integer;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Path) then exit;
  Path := ';' + Path + ';';
  P := Pos(';' + Uppercase(Dir) + ';', Uppercase(Path));
  if P = 0 then exit;
  Delete(Path, P, Length(Dir) + 1);
  Path := Copy(Path, 2, Length(Path) - 2);
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Path);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('addpath') then
    AddToPath(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
