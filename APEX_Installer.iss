; ============================================================
;  A.P.E.X. — Inno Setup Installer Script
;  Generates: APEX_Setup.exe
; ============================================================

#define MyAppName      "A.P.E.X."
#define MyAppFullName  "A.P.E.X. Educational Assistant"
#define MyAppVersion   "2.1"
#define MyAppPublisher "A.P.E.X. Team"
#define MyAppExeName   "APEX.exe"
#define MyAppID        "{8F3A2C1D-4B7E-4F9A-8D2C-1E5F3A7B9C0D}"

[Setup]
AppId={{#MyAppID}
AppName={#MyAppFullName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com
AppSupportURL=https://github.com
AppUpdatesURL=https://github.com
VersionInfoVersion={#MyAppVersion}.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppFullName} Installer

DefaultDirName={localappdata}\APEX
DefaultGroupName={#MyAppFullName}
AllowNoIcons=yes

OutputDir=.
OutputBaseFilename=APEX_Setup
SetupIconFile=icon.ico

Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes

WizardStyle=modern
WizardSizePercent=120

PrivilegesRequired=lowest
; No admin required — installs per-user, zero UAC prompts

MinVersion=10.0

UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppFullName}

AppMutex=APEXInstallerMutex

ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

WizardImageFile=compiler:WizClassicImage.bmp
WizardSmallImageFile=compiler:WizClassicSmallImage.bmp


[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"


[Tasks]
Name: "desktopicon";     Description: "Create a &desktop shortcut";                  GroupDescription: "Additional icons:"
Name: "startmenuicon";   Description: "Create a &Start Menu entry";                  GroupDescription: "Additional icons:"
Name: "launchonstartup"; Description: "Launch {#MyAppFullName} at &Windows startup"; GroupDescription: "Startup:"


[Files]
Source: "dist\APEX\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs


[Dirs]
Name: "{userappdata}\APEX"


[Icons]
Name: "{group}\{#MyAppFullName}";           Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\icon.ico"; Tasks: startmenuicon
Name: "{group}\Uninstall {#MyAppFullName}"; Filename: "{uninstallexe}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}";         Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}";         Filename: "{app}\{#MyAppExeName}"; Tasks: launchonstartup


[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppFullName} now"; Flags: nowait postinstall skipifsilent


[UninstallDelete]
Type: filesandordirs; Name: "{app}\_MEI*"
Type: filesandordirs; Name: "{localappdata}\APEX_temp"


[Code]
procedure InitializeWizard();
begin
  WizardForm.WelcomeLabel2.Caption :=
    'This will install ' + ExpandConstant('{#MyAppFullName}') + ' v' +
    ExpandConstant('{#MyAppVersion}') + ' on your computer.' + #13#10 + #13#10 +
    'A.P.E.X. is your offline AI-powered learning assistant.' + #13#10 + #13#10 +
    'Features:' + #13#10 +
    '  - Smart text summarisation' + #13#10 +
    '  - Automatic MCQ quiz generation' + #13#10 +
    '  - AI chat tutor with voice input & speech response' + #13#10 +
    '  - Progress tracking and analytics' + #13#10 + #13#10 +
    'NOTE: On first launch, A.P.E.X. will download the AI' + #13#10 +
    'models (~500 MB). Internet is only required this once.' + #13#10 +
    'All future uses are completely offline.' + #13#10 + #13#10 +
    'Click Next to continue.';
end;
