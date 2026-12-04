; OpenGuard Kids Windows Installer (OGK-087 — Dual Service + User-Session Tray)
[Setup]
AppName=OpenGuard Kids
AppVersion=1.0.0
AppPublisher=OpenGuard Kids Team
DefaultDirName={autopf}\OpenGuardKids
DefaultGroupName=OpenGuard Kids
OutputBaseFilename=OpenGuardKids_Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "..\dist\OGKAgent.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\OGKAgentTray.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\agent\tray\icon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Registry]
; Tu dong bat Tray UI trong User Session (chong chay ngam thieu minh bach NT1/F5)
Root: HKLM; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "OpenGuardKidsTray"; ValueData: """{app}\OGKAgentTray.exe"""; Flags: uninsdeletevalue

[Run]
Filename: "{app}\OGKAgent.exe"; Parameters: "--setup-acl"; Flags: runhidden waituntilterminated
Filename: "{app}\OGKAgent.exe"; Parameters: "--install"; Flags: runhidden waituntilterminated
Filename: "{app}\OGKAgentTray.exe"; Description: "Khởi động OpenGuard Kids Tray UI"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM OGKAgentTray.exe"; Flags: runhidden; RunOnceId: "KillTray"
Filename: "{app}\OGKAgent.exe"; Parameters: "--uninstall"; Flags: runhidden waituntilterminated; RunOnceId: "UninstallService"
