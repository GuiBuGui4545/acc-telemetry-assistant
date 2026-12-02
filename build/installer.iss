; ACC MoTeC 助手 · 安装包脚本（Inno Setup 6）
;
; 编译（由 build_installer.py 调用）：
;   ISCC.exe /DAPPVER=0.2.1 /DAPPNAME="ACC MoTeC 助手" \
;            /DDATADIR=ACCMoTeC助手 /DOUTNAME=ACCMoTeC助手 \
;            /DICONPATH=... /DSourcePath=... installer.iss
;
; 沿用旧项目已验证的四个选择：
; 1. 每用户安装、默认不弹 UAC（PrivilegesRequired=lowest），管理员可切换给所有人装。
; 2. 显示「选择安装位置」「开始菜单组」页。
; 3. 卸载时列出应用数据目录，默认保留、询问后可清空。
; 4. 产物写到哪由应用自己决定，安装脚本只负责卸载时清干净。
;
; ⚠️ 不要用 VER 作参数名：它是 ISPP 内置常量（预处理器版本号）。
; ⚠️ #13#10 不能出现在行首：ISPP 会把行首的 # 当指令。

#ifndef APPNAME
  #define APPNAME "ACC MoTeC 助手"
#endif
#ifndef DATADIR
  #define DATADIR "ACCMoTeC助手"
#endif
#ifndef OUTNAME
  #define OUTNAME "ACCMoTeC助手"
#endif
#ifndef APPVER
  #define APPVER "0.2.1"
#endif
#ifndef ICONPATH
  #define ICONPATH "..\assets\icon.ico"
#endif
#ifndef SourcePath
  #define SourcePath "out\dist\ACC MoTeC 助手"
#endif

[Setup]
; 改名 + 新数据目录：换新 AppId，v0.1.0 由旧卸载器单独卸载
AppId={{C4D8E2A1-7B3F-4A9C-8E21-5F6D7B8C9A02}
AppName={#APPNAME}
AppVersion={#APPVER}
AppVerName={#APPNAME} {#APPVER}
AppPublisher=GuiBuGui4545
AppCopyright=© 2026 GuiBuGui4545
VersionInfoVersion={#APPVER}.0
VersionInfoCompany=GuiBuGui4545
VersionInfoDescription={#APPNAME} 安装程序
VersionInfoCopyright=© 2026 GuiBuGui4545

PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#APPNAME}
DefaultGroupName={#APPNAME}
DisableDirPage=no
DisableProgramGroupPage=no
AllowNoIcons=yes

ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
OutputDir=.
OutputBaseFilename={#OUTNAME}-{#APPVER}-安装程序
SetupIconFile={#ICONPATH}
UninstallDisplayIcon={app}\{#APPNAME}.exe
UninstallDisplayName={#APPNAME} {#APPVER}

[Languages]
Name: "chinese"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; \
    GroupDescription: "附加任务（都可以不勾）："; Flags: checkedonce
Name: "quicklaunchicon"; Description: "创建快速启动栏图标"; \
    GroupDescription: "附加任务（都可以不勾）："; Flags: unchecked

[Files]
Source: "{#SourcePath}\*"; DestDir: "{app}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#APPNAME}"; Filename: "{app}\{#APPNAME}.exe"; \
    IconFilename: "{app}\{#APPNAME}.exe"; IconIndex: 0
Name: "{group}\用户手册"; Filename: "{app}\_internal\docs\用户手册.md"
Name: "{group}\{cm:UninstallProgram,{#APPNAME}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#APPNAME}"; Filename: "{app}\{#APPNAME}.exe"; \
    IconFilename: "{app}\{#APPNAME}.exe"; IconIndex: 0; Tasks: desktopicon
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\{#APPNAME}"; \
    Filename: "{app}\{#APPNAME}.exe"; Tasks: quicklaunchicon

[Run]
Filename: "{app}\{#APPNAME}.exe"; Description: "{cm:LaunchProgram,{#APPNAME}}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal\__pycache__"

[Code]
const
  NL = #13#10;
  NL4 = #13#10 + '    ';

function IsDirEmpty(const Dir: String): Boolean;
var
  FindRec: TFindRec;
  Found: Boolean;
begin
  Found := False;
  if FindFirst(AddBackslash(Dir) + '*', FindRec) then
  begin
    try
      repeat
        if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
        begin
          Found := True;
          Break;
        end;
      until not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;
  Result := not Found;
end;

procedure DeleteDirTree(const Dir: String);
var
  FindRec: TFindRec;
  Sub: String;
begin
  if not DirExists(Dir) then
    Exit;
  if FindFirst(AddBackslash(Dir) + '*', FindRec) then
  begin
    try
      repeat
        if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
        begin
          Sub := AddBackslash(Dir) + FindRec.Name;
          if (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
            DeleteDirTree(Sub)
          else
            DeleteFile(Sub);
        end;
      until not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;
  RemoveDir(Dir);
end;

function NonEmptyDataDirs(): TArrayOfString;
var
  All, Acc: TArrayOfString;
  I, N: Integer;
begin
  SetArrayLength(All, 3);
  All[0] := ExpandConstant('{userdocs}\{#DATADIR}');
  All[1] := ExpandConstant('{userappdata}\{#DATADIR}');
  All[2] := ExpandConstant('{localappdata}\{#DATADIR}');

  N := 0;
  SetArrayLength(Acc, 0);
  for I := 0 to GetArrayLength(All) - 1 do
  begin
    if DirExists(All[I]) and (not IsDirEmpty(All[I])) then
    begin
      SetArrayLength(Acc, N + 1);
      Acc[N] := All[I];
      N := N + 1;
    end;
  end;
  Result := Acc;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Dirs: TArrayOfString;
  I: Integer;
  List: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;

  Dirs := NonEmptyDataDirs();
  if GetArrayLength(Dirs) = 0 then
    Exit;

  List := '';
  for I := 0 to GetArrayLength(Dirs) - 1 do
    List := List + NL4 + Dirs[I];

  if MsgBox('本程序的导出图片与外观设置还在这些目录里：' + List + NL + NL +
            '这些是你自己的数据，不是程序文件，所以默认不删。' +
            NL + NL + '要一起删掉吗？（删了不可恢复）',
            mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then
  begin
    MsgBox('已保留你的数据。位置：' + List, mbInformation, MB_OK);
    Exit;
  end;

  for I := 0 to GetArrayLength(Dirs) - 1 do
    DeleteDirTree(Dirs[I]);

  MsgBox('已清理：' + List, mbInformation, MB_OK);
end;
