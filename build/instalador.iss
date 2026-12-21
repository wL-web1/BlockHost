; El instalador de Windows. Lo arma  python build/empaquetar.py --instalador
; Aqui solo se copian archivos. Que se quita y que se queda al desinstalar lo decide app/desinstalar.py,
; y las preguntas las hace app/instalado.py: BlockHost.exe --desinstalar

#ifndef Version
  #error Falta /DVersion: usa python build/empaquetar.py --instalador
#endif

[Setup]
AppId={{6D0B5C8E-3F0B-4B57-9C55-0B2E8A1D7F42}
AppName=BlockHost
; sin numero de version: BlockHost se actualiza solo, y Windows seguiria mostrando el del dia que se instalo
AppVerName=BlockHost
AppPublisher=BlockHost
AppPublisherURL=https://github.com/wL-web1/BlockHost
VersionInfoVersion={#Version}
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\BlockHost
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=no
WizardStyle=modern
SetupIconFile=..\app\icono.ico
UninstallDisplayIcon={app}\app\BlockHost.exe
Compression=lzma2/max
SolidCompression=yes
OutputDir=salida
OutputBaseFilename=BlockHost-instalar

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
en.ConfirmUninstall=Uninstall BlockHost? If you have worlds, it asks whether to keep them first.
es.ConfirmUninstall=¿Desinstalar BlockHost? Si tienes mundos, antes te pregunta si los conservas.
pt.ConfirmUninstall=Desinstalar o BlockHost? Se você tem mundos, antes ele pergunta se quer manter.

[CustomMessages]
en.Soltar=Couldn't close BlockHost to replace it. Close it and try again.
es.Soltar=No se pudo cerrar BlockHost para cambiarlo. Ciérralo y prueba otra vez.
pt.Soltar=Não foi possível fechar o BlockHost para trocar. Feche e tente de novo.

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; lo que ya no trae la version nueva
Type: filesandordirs; Name: "{app}\app\_internal"
Type: filesandordirs; Name: "{app}\app\web"

[Files]
Source: "salida\BlockHost\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\BlockHost"; Filename: "{app}\app\BlockHost.exe"; WorkingDir: "{app}\app"
Name: "{userdesktop}\BlockHost"; Filename: "{app}\app\BlockHost.exe"; WorkingDir: "{app}\app"; Tasks: escritorio

[Run]
; quien ya usaba el zip: lo que se prende solo con Windows pasa a esta copia
Filename: "{app}\app\BlockHost.exe"; Parameters: "--estrenar --idioma {language} {code:Callado}"; Flags: waituntilterminated
Filename: "{app}\app\BlockHost.exe"; Description: "{cm:LaunchProgram,BlockHost}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; las actualizaciones agregan archivos que este instalador no conoce
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\minipc"
Type: files; Name: "{app}\LEEME.txt"
Type: files; Name: "{app}\LICENSE"

[Code]
function Callado(Param: String): String;
begin
  Result := '';
  if WizardSilent then
    Result := '--silencio';
end;

function Programa: String;
begin
  Result := ExpandConstant('{app}\app\BlockHost.exe');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Codigo: Integer;
begin
  Result := '';
  if FileExists(Programa) then
    if not Exec(Programa, '--soltar --idioma ' + ActiveLanguage + ' ' + Callado(''), '', SW_SHOWNORMAL, ewWaitUntilTerminated, Codigo) or (Codigo <> 0) then
      Result := CustomMessage('Soltar');
end;

{ /MUNDOS=borrar solo vale con /SILENT o /VERYSILENT: con alguien delante siempre se pregunta }
function BorrarMundos: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/MUNDOS=borrar') = 0 then
      Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Codigo: Integer;
  Orden: String;
begin
  if (CurUninstallStep <> usUninstall) or not FileExists(Programa) then
    Exit;
  Orden := '--desinstalar --idioma ' + ActiveLanguage;
  if UninstallSilent then
  begin
    Orden := Orden + ' --silencio';
    if BorrarMundos then
      Orden := Orden + ' --mundos borrar';
  end;
  { si no se pudo o la persona cancelo, no se quita nada }
  if not Exec(Programa, Orden, '', SW_SHOWNORMAL, ewWaitUntilTerminated, Codigo) or (Codigo <> 0) then
    Abort;
end;
