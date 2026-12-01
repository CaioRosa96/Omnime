; Script do Instalador Windows do Omnime via Inno Setup 6
; Preserva distribuicao --onedir (conformidade LGPLv3/GPL) e dados locais do usuario.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

#ifndef SourceDir
  #define SourceDir "..\dist\Omnime"
#endif

#ifndef OutputDir
  #define OutputDir "..\dist"
#endif

[Setup]
AppId={{7D2C6E5B-9E3A-4B61-A53E-6E8B93F2184C}}
AppName=Omnime
AppVersion={#AppVersion}
AppVerName=Omnime v{#AppVersion}
AppPublisher=CaioRosa96
AppPublisherURL=https://github.com/CaioRosa96/Omnime
AppSupportURL=https://github.com/CaioRosa96/Omnime/issues
AppUpdatesURL=https://github.com/CaioRosa96/Omnime/releases
DefaultDirName={localappdata}\Programs\Omnime
DefaultGroupName=Omnime
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=Omnime-v{#AppVersion}-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\Omnime.exe
UninstallDisplayName=Omnime
#ifdef SetupIcon
SetupIconFile={#SetupIcon}
#endif

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Remove apenas dependencias internas antigas do PyInstaller para evitar DLLs orfas em upgrades.
; Nunca toca em .env, preferencias.json, omnime.db*, Biblioteca/, cache_capas/, logs/, bin/ ou qbittorrent_profile/.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Omnime"; Filename: "{app}\Omnime.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Omnime"; Filename: "{app}\Omnime.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Omnime.exe"; Description: "{cm:LaunchProgram,Omnime}"; Flags: nowait postinstall skipifsilent
