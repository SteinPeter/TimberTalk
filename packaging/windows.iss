; Das Installationsprogramm für Windows (Inno Setup). build.py ruft es mit Version, Programmordner
; und Symbol auf. Administratorrechte braucht es nur für den Programmordner und die Firewall-Regel.

#define VpnRule "TimberTalk Handy-Zugang"

[Setup]
AppId={{6E0B0C6B-2B0E-4B4B-9C39-9B1E5C6C1A77}
AppName=TimberTalk
AppVersion={#Version}
AppPublisher=TimberTalk
DefaultDirName={autopf}\TimberTalk
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=TimberTalk-{#Version}-Setup
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\TimberTalk.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "autostart"; Description: "TimberTalk beim Anmelden automatisch starten"

[InstallDelete]
; Update: Dateien der alten Version ganz entfernen. Daten liegen nie im Programmordner.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Program}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\TimberTalk"; Filename: "{app}\TimberTalk.exe"
Name: "{autodesktop}\TimberTalk"; Filename: "{app}\TimberTalk.exe"
Name: "{commonstartup}\TimberTalk"; Filename: "{app}\TimberTalk.exe"; Tasks: autostart

[Run]
; Nur das VPN-Programm darf Pakete von außen annehmen, und nur über UDP.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#VpnRule}"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""{#VpnRule}"" dir=in action=allow protocol=UDP program=""{app}\_internal\bin\wireproxy.exe"""; Flags: runhidden
Filename: "{app}\TimberTalk.exe"; Description: "TimberTalk jetzt starten"; Flags: postinstall nowait skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{app}\TimberTalk.exe"; Parameters: "--aufraeumen"; RunOnceId: "aufraeumen"; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#VpnRule}"""; RunOnceId: "firewall"; Flags: runhidden

[Code]
{ Vor einem Update das laufende TimberTalk beenden, sonst sind seine Dateien gesperrt. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  Old: String;
begin
  Result := '';
  Old := ExpandConstant('{app}\TimberTalk.exe');
  if FileExists(Old) then
    if (not Exec(Old, '--beenden', '', SW_HIDE, ewWaitUntilTerminated, Code)) or (Code <> 0) then
      Result := 'TimberTalk läuft noch. Bitte das Fenster „TimberTalk“ schließen und noch einmal versuchen.';
end;
