#ifndef AppVersion
  #define AppVersion "2.1.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\build\Sapo"
#endif
#ifndef OutDir
  #define OutDir "..\dist"
#endif

[Setup]
AppId={{3109A472-B495-4AB1-B39F-A92AC80695FE}
AppName=Sapo
AppVersion={#AppVersion}
AppVerName=Sapo {#AppVersion}
AppPublisher=yokyznt
AppPublisherURL=https://github.com/yokyznt/sapo-jarvis
AppSupportURL=https://github.com/yokyznt/sapo-jarvis/issues
AppUpdatesURL=https://github.com/yokyznt/sapo-jarvis/releases/latest
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Sapo
DefaultGroupName=Sapo
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableDirPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutDir}
OutputBaseFilename=Sapo-Setup-{#AppVersion}
SetupIconFile=..\pc\icon.ico
UninstallDisplayIcon={app}\Sapo.exe
UninstallDisplayName=Sapo
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern light hidebevels
WizardSizePercent=110,105
WizardBackColor=#fffdf4
WizardImageFile=arte\lado.png
WizardSmallImageFile=arte\chico.png
CloseApplications=no
RestartApplications=no
UsedUserAreasWarning=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
es.Autostart=Arrancar Sapo con Windows
es.OpenSapo=Abrir Sapo ahora
es.Prefs=Sapo Preferencias

[Messages]
es.SetupWindowTitle=Instalar %1
es.WelcomeLabel1=Hola, soy Sapo
es.WelcomeLabel2=Vivo en tu escritorio, te contesto y te ayudo con la PC.%n%nAl terminar te enseño lo que sé hacer y cómo activarme. Puedes saltarte la guía.
es.WizardInstalling=Instalando a Sapo
es.InstallingLabel=Tarda un minuto. No tienes que hacer nada.
es.FinishedHeadingLabel=¡Ya llegué!
es.FinishedLabelNoIcons=Al abrirme sale la guía. Me actualizo solo cuando hay una versión nueva.
es.FinishedLabel=Al abrirme sale la guía. Me actualizo solo cuando hay una versión nueva.
es.ClickNext=
es.ClickFinish=
es.ButtonFinish=&Listo

[InstallDelete]
Type: filesandordirs; Name: "{app}\core"
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\data_Sapo_windows_x86_64"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Sapo"; Filename: "{app}\Sapo.exe"; WorkingDir: "{app}"
Name: "{group}\{cm:Prefs}"; Filename: "{app}\SapoPreferencias.exe"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,Sapo}"; Filename: "{uninstallexe}"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Sapo"; ValueData: """{app}\Sapo.exe"""; Check: WantsAutostart

[Run]
Filename: "{app}\Sapo.exe"; Description: "{cm:OpenSapo}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\Sapo.exe"; WorkingDir: "{app}"; Flags: nowait; Check: IsUpdate

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{userappdata}\Sapo"
Type: filesandordirs; Name: "{localappdata}\Sapo"
Type: filesandordirs; Name: "{userappdata}\Godot\app_userdata\Sapo"

[Code]
var
  AutoBox: TNewCheckBox;

const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

procedure KillOurs(Dir: String);
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM Sapo.exe /IM sapo-brain.exe /IM sapo-voice.exe /IM SapoPreferencias.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(800);
end;

procedure RemoveRun(Dir: String);
var
  Value: String;
begin
  if RegQueryStringValue(HKCU, RunKey, 'Sapo', Value) then
    if Pos(Lowercase(AddBackslash(Dir)), Lowercase(Value)) > 0 then
      RegDeleteValue(HKCU, RunKey, 'Sapo');
end;

function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|0}') = '1';
end;

function WantsAutostart: Boolean;
begin
  Result := not IsUpdate and AutoBox.Checked;
end;

procedure InitializeWizard;
begin
  WizardForm.WelcomeLabel1.Font.Size := 20;
  WizardForm.WelcomeLabel2.Font.Size := 11;
  WizardForm.FinishedHeadingLabel.Font.Size := 20;
  WizardForm.FinishedLabel.Font.Size := 11;
  WizardForm.WelcomeLabel2.Height := ScaleY(150);
  AutoBox := TNewCheckBox.Create(WizardForm);
  AutoBox.Parent := WizardForm.WelcomePage;
  AutoBox.Left := WizardForm.WelcomeLabel2.Left;
  AutoBox.Top := WizardForm.WelcomeLabel2.Top + WizardForm.WelcomeLabel2.Height + ScaleY(8);
  AutoBox.Width := WizardForm.WelcomeLabel2.Width;
  AutoBox.Height := ScaleY(24);
  AutoBox.Font.Size := 10;
  AutoBox.Caption := CustomMessage('Autostart');
  AutoBox.Checked := True;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpWelcome then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  KillOurs(ExpandConstant('{app}'));
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not IsUpdate and not AutoBox.Checked then
    RemoveRun(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    KillOurs(ExpandConstant('{app}'));
    RemoveRun(ExpandConstant('{app}'));
  end;
end;
