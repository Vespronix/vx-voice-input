#ifndef AppVersion
  #define AppVersion "2.4.0"
#endif

[Setup]
AppId={{8D6E4A7B-3F21-4C9A-9D5E-1A2B3C4D5E6F}
AppName=VX Voice Input
AppVersion={#AppVersion}
AppPublisher=Vespronix
AppPublisherURL=https://vespronix.com
AppSupportURL=mailto:support@vespronix.com
DefaultDirName={autopf}\Vespronix\VX Voice Input
DefaultGroupName=VX Voice Input
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=VX-Voice-Input-{#AppVersion}-Windows-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\VX-Voice-Input.exe
SetupIconFile=vx-voice-input.ico
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\VX-Voice-Input.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\VX Voice Input"; Filename: "{app}\VX-Voice-Input.exe"
Name: "{group}\Uninstall VX Voice Input"; Filename: "{uninstallexe}"
Name: "{autodesktop}\VX Voice Input"; Filename: "{app}\VX-Voice-Input.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\VX-Voice-Input.exe"; Description: "{cm:LaunchProgram,VX Voice Input}"; Flags: nowait postinstall skipifsilent
