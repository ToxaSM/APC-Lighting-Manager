[Setup]
AppId=APCLightingManager
AppName=APC Lighting Manager
AppVersion=2.0.0
DefaultDirName={localappdata}\Programs\APC Lighting Manager
DefaultGroupName=APC Lighting Manager
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=APC_Lighting_Manager_Setup
SetupIconFile=apc.ico
UninstallDisplayIcon={app}\APC_Lighting_Manager.exe
CloseApplications=yes
[Files]
Source: "dist\APC_Lighting_Manager.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\APC Lighting Manager"; Filename: "{app}\APC_Lighting_Manager.exe"
Name: "{userdesktop}\APC Lighting Manager"; Filename: "{app}\APC_Lighting_Manager.exe"
