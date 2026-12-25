; Script do Instalador Windows do ACE via Inno Setup 6
; Preserva distribuicao --onedir (conformidade LGPLv3/GPL) e dados locais do usuario.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

#ifndef SourceDir
  #define SourceDir "..\dist\ACE"
#endif

#ifndef OutputDir
  #define OutputDir "..\dist"
#endif

[Setup]
AppId={{7D2C6E5B-9E3A-4B61-A53E-6E8B93F2184C}}
AppName=ACE
AppVersion={#AppVersion}
AppVerName=ACE v{#AppVersion}
AppPublisher=CaioRosa96
AppPublisherURL=https://github.com/CaioRosa96/Omnime
AppSupportURL=https://github.com/CaioRosa96/Omnime/issues
AppUpdatesURL=https://github.com/CaioRosa96/Omnime/releases
DefaultDirName={localappdata}\Programs\ACE
DefaultGroupName=ACE
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=ACE-v{#AppVersion}-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\ACE.exe
UninstallDisplayName=ACE
#ifdef SetupIcon
SetupIconFile={#SetupIcon}
#endif

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

; Upgrades sobre distribuicao --onedir preservam .env, preferencias.json, ace.db*, Biblioteca/, cache_capas/, logs/, bin/ e qbittorrent_profile/.

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\ACE"; Filename: "{app}\ACE.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\ACE"; Filename: "{app}\ACE.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\ACE.exe"; Description: "{cm:LaunchProgram,ACE}"; Flags: nowait postinstall skipifsilent
