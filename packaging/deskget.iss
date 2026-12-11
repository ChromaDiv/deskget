; DeskGet installer (Inno Setup 6). Installs for the current user: no admin rights needed.
#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif

[Setup]
AppId={{6B0E3C1D-6F64-4F3E-9D59-2C8B5E7A1D42}
AppName=DeskGet
AppVersion={#AppVersion}
AppPublisher=ChromaDiv (MyMacLab)
AppPublisherURL=https://mymaclab.com/deskget/
AppSupportURL=https://github.com/ChromaDiv/deskget/issues
DefaultDirName={localappdata}\Programs\DeskGet
DefaultGroupName=DeskGet
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=DeskGet-windows-x64-setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\DeskGet.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Put DeskGet on the desktop"; Flags: unchecked
Name: "startup"; Description: "Start DeskGet with Windows (waits in the tray)"; Flags: unchecked

[Files]
Source: "..\dist\DeskGet\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\DeskGet"; Filename: "{app}\DeskGet.exe"
Name: "{userdesktop}\DeskGet"; Filename: "{app}\DeskGet.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DeskGet"; ValueData: """{app}\DeskGet.exe"" --background"; Tasks: startup; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Google\Chrome\NativeMessagingHosts\com.desk.dm"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\com.desk.dm"; Flags: uninsdeletekey dontcreatekey

[Run]
Filename: "{app}\DeskGet.exe"; Description: "Open DeskGet"; Flags: nowait postinstall skipifsilent
