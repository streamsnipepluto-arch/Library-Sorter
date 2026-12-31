[Setup]
AppId=BerserkStudios.LibrarySorter
AppName=Berserk Studios Library Sorter
AppVersion=05.55-pilot
AppPublisher=Berserk Studios
DefaultDirName={localappdata}\Programs\Library-Sorter
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
OutputDir=output
OutputBaseFilename=Library-Sorter-05.55-pilot-Setup
UninstallFilesDir={localappdata}\BerserkStudios\LibrarySorterSetup
WizardStyle=modern
Compression=lzma2
[Files]
Source: "Library-Sorter.bundle"; Flags: dontcopy
[Icons]
Name: "{userprograms}\Berserk Studios\Library Sorter"; Filename: "{app}\Start.cmd"; WorkingDir: "{app}"
Name: "{userprograms}\Berserk Studios\Library Sorter Classic"; Filename: "{app}\Classic.cmd"; WorkingDir: "{app}"
[Run]
Filename: "{app}\Start.cmd"; Description: "Launch Library Sorter and set up Qt"; Flags: postinstall shellexec skipifsilent nowait
[Code]
function Git(Args: String): Boolean;
var ExitCode: Integer;
begin
  Result := Exec('git.exe', Args, ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode) and (ExitCode = 0);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var Folder, Bundle: String;
begin
  Result := '';
  Folder := ExpandConstant('{app}');
  if not Git('--version') then begin
    Result := 'Install Git for Windows, then restart Setup.';
    exit;
  end;
  if DirExists(Folder + '\.git') then begin
    if not (FileExists(Folder + '\Start.cmd') and FileExists(Folder + '\sorter.py') and FileExists(Folder + '\Classic.cmd')) then
      Result := 'Existing checkout preserved. Update Library Sorter with Git before installing shortcuts.';
    exit;
  end;
  ExtractTemporaryFile('Library-Sorter.bundle');
  Bundle := ExpandConstant('{tmp}\Library-Sorter.bundle');
  if not Git('clone --branch main "' + Bundle + '" "' + Folder + '"') then begin
    Result := 'Cannot clone into this folder. Check that the installation folder is empty.';
    exit;
  end;
  if not Git('-C "' + Folder + '" remote set-url origin https://github.com/streamsnipepluto-arch/Library-Sorter.git') then
    Result := 'Installed files preserved. Cannot configure GitHub updates.';
end;
