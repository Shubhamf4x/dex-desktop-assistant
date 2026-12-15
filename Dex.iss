#define Version "1.0.0"
#define Project "https://github.com/Shubhamf4x/dex-desktop-assistant"
[Setup]
AppId={{AE643731-FD6E-440C-9A50-575B93E35BAC}
AppName=Dex
AppVersion={#Version}
AppPublisher=Shubhamf4x
AppPublisherURL={#Project}
AppSupportURL={#Project}/issues
AppUpdatesURL={#Project}/releases
VersionInfoVersion={#Version}.0
VersionInfoDescription=Dex Desktop Assistant Setup
DefaultDirName={localappdata}\Programs\Dex
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
SetupIconFile=Dex.ico
UninstallDisplayIcon={app}\Dex.exe
OutputDir=build\release
OutputBaseFilename=Dex-Setup-{#Version}-x64
WizardStyle=modern
DisableWelcomePage=no
DisableProgramGroupPage=yes
AllowNoIcons=yes
Compression=lzma2/fast
SolidCompression=yes
ArchiveExtraction=full
CloseApplications=no
RestartApplications=no
ChangesAssociations=no

[Messages]
WelcomeLabel1=Install Dex on this PC
WelcomeLabel2=Talk to Dex, run Windows commands and chat offline.%n%nSetup downloads about 2.5 GB of verified chat and speech components. Stay connected until setup finishes. Allow 6 GB of free space.%n%nExit any installed copy of Dex from the system tray before continuing.
FinishedLabel=Dex is installed. Type a message or say "Hey Dex, open Calculator" when the listener is ready. Closing the window keeps Dex in the system tray. Choose Exit Dex there to stop listening.

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "https://files.pythonhosted.org/packages/9b/70/681cea1684270c8d70b4e0fd7f17aaeb4e97fa9fc17b7bc2a6dee6a74e96/phonemizer-3.6.0-py3-none-any.whl"; DestName: "phonemizer.zip"; DestDir: "{app}\_internal"; Hash: "efb0703d3204f334756cafc9c97390c588446469c69214af4092836ca128cbab"; ExternalSize: 125087; Flags: external download extractarchive recursesubdirs ignoreversion
Source: "https://files.pythonhosted.org/packages/9d/ed/a3d872fbad4f3a3f3db0e8c31768ab14e77cd77306de16b8b20b1e1df7ea/espeakng_loader-0.2.4-py3-none-win_amd64.whl"; DestName: "espeak.zip"; DestDir: "{app}\_internal"; Hash: "41f1e08ac9deda2efd1ea9de0b81dab9f5ae3c4b24284f76533d0a7b1dd7abd7"; ExternalSize: 9437292; Flags: external download extractarchive recursesubdirs ignoreversion
Source: "https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"; DestName: "chat.gguf"; DestDir: "{app}\_internal\models"; Hash: "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"; ExternalSize: 2497281120; Flags: external download ignoreversion; Check: NeedsChatModel
Source: "build\installer\Dex\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{userprograms}\Dex"; Filename: "{app}\Dex.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Dex Assistant"; Filename: "{app}\Dex.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Dex.exe"; Description: "Launch Dex"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[Code]
function NeedsChatModel: Boolean;
var
  Model: String;
begin
  Model := ExpandConstant('{app}\_internal\models\chat.gguf');
  Result := True;
  if FileExists(Model) then
    Result := CompareText(GetSHA256OfFile(Model), '3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597') <> 0;
end;
