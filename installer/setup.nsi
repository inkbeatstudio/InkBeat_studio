Unicode true
!ifdef NSIS_WIN32_MAKENSIS
!define PSEP "\"
!else
!define PSEP "/"
!endif
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "Sections.nsh"
!include "FileFunc.nsh"

Name "InkBeat"
Caption "Встановлення InkBeat ${APPVER}"
!ifdef FULL
OutFile "${OUTDIR}/InkBeat-Setup-${APPVER}-Full.exe"
!else
OutFile "${OUTDIR}/InkBeat-Setup-${APPVER}.exe"
!endif
InstallDir "$LOCALAPPDATA\Programs\InkBeat"
InstallDirRegKey HKCU "Software\InkBeat" "InstallDir"
RequestExecutionLevel admin
ManifestDPIAware true
SetCompressor /SOLID lzma
BrandingText "InkBeat ${APPVER}"
ShowInstDetails show
ShowUninstDetails show
VIProductVersion "${APPVER}.0"
VIAddVersionKey "ProductName" "InkBeat"
VIAddVersionKey "FileDescription" "Встановлення InkBeat"
VIAddVersionKey "FileVersion" "${APPVER}"
VIAddVersionKey "ProductVersion" "${APPVER}"
VIAddVersionKey "CompanyName" "InkBeat"
VIAddVersionKey "LegalCopyright" "InkBeat"

!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\InkBeat"
!define BG "0c0d11"
!define FG "e9ebf1"

!define MUI_ICON "inkbeat.ico"
!define MUI_UNICON "inkbeat.ico"
!define MUI_BGCOLOR "${BG}"
!define MUI_TEXTCOLOR "${FG}"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "header.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "header.bmp"
!define MUI_HEADERIMAGE_BITMAP_STRETCH "AspectFitHeight"
!define MUI_HEADERIMAGE_UNBITMAP_STRETCH "AspectFitHeight"
!define MUI_WELCOMEFINISHPAGE_BITMAP_STRETCH "AspectFitHeight"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP_STRETCH "AspectFitHeight"
!define MUI_CUSTOMFUNCTION_GUIINIT DarkInit
!define MUI_CUSTOMFUNCTION_UNGUIINIT un.DarkInit
!define MUI_WELCOMEFINISHPAGE_BITMAP "welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "welcome.bmp"
!define MUI_INSTFILESPAGE_COLORS "${FG} ${BG}"
!define MUI_ABORTWARNING
!define MUI_ABORTWARNING_TEXT "Перервати встановлення InkBeat?"
!define MUI_COMPONENTSPAGE_SMALLDESC

!define MUI_WELCOMEPAGE_TITLE "Встановлення InkBeat"
!ifdef FULL
!define MUI_WELCOMEPAGE_TEXT "InkBeat — музична студія: розбирає пісню на редаговані доріжки й MIDI, має вокальну студію, зведення, мастеринг і відеостудію.$\r$\n$\r$\nЦе повний інсталятор: програма й усе потрібне для неї вже всередині, тож встановлення займає близько хвилини і не потребує інтернету.$\r$\n$\r$\nМодуль розбору готової пісні на доріжки (0,25–2,5 ГБ) можна поставити одразу або пізніше з самої програми."
!endif
!ifndef FULL
!define MUI_WELCOMEPAGE_TEXT "InkBeat — музична студія: розбирає пісню на редаговані доріжки й MIDI, має вокальну студію, зведення, мастеринг і відеостудію. Результат зберігається у стандартних форматах і відкривається в будь-якій музичній програмі.$\r$\n$\r$\nPython та інші програми встановлювати не потрібно — усе необхідне інсталятор завантажить сам у папку програми.$\r$\n$\r$\nБазова програма завантажує близько 150 МБ і ставиться за кілька хвилин. Модуль розбору готової пісні на доріжки (ще 0,25–2,5 ГБ) можна поставити одразу або пізніше з самої програми — вона запропонує це сама."
!endif
!define MUI_PAGE_CUSTOMFUNCTION_SHOW DarkWelcome
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_CUSTOMFUNCTION_SHOW DarkPage
!insertmacro MUI_PAGE_COMPONENTS
!define MUI_PAGE_CUSTOMFUNCTION_SHOW DarkPage
!define MUI_DIRECTORYPAGE_TEXT_TOP "InkBeat буде встановлено в цю папку. Встановлення йде з правами адміністратора, щоб без окремих запитів поставити компоненти Windows (WebView2, Visual C++); сама програма запускається зі звичайними правами. Ваші проєкти зберігаються окремо — у «Документи\InkBeat Projects»."
!insertmacro MUI_PAGE_DIRECTORY
!define MUI_PAGE_CUSTOMFUNCTION_SHOW DarkPage
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "InkBeat готовий"
!define MUI_FINISHPAGE_TEXT "Програму встановлено. Ярлик InkBeat — на робочому столі та в меню «Пуск».$\r$\n$\r$\nПерший запуск може тривати до хвилини."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION RunAsUser
!define MUI_FINISHPAGE_RUN_TEXT "Запустити InkBeat"
!define MUI_PAGE_CUSTOMFUNCTION_SHOW DarkFinish
!insertmacro MUI_PAGE_FINISH

!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.DarkPage
!insertmacro MUI_UNPAGE_CONFIRM
!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.DarkPage
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Ukrainian"


!define CR_BG 0x00110d0c
!define CR_PANEL 0x001b1614
!define CR_FG 0x00f1ebe9
!define CR_AMBER 0x0047b5ff

!macro DarkTheme H
  ${If} $R8 == 1
    System::Call 'uxtheme::#133(p ${H}, i 1)'
    System::Call 'uxtheme::SetWindowTheme(p ${H}, w "DarkMode_Explorer", p 0)'
  ${EndIf}
!macroend

!macro DarkWalk PARENT ID
  StrCpy $1 0
  StrCpy $2 0
  loop_${ID}:
    FindWindow $1 "" "" ${PARENT} $1
    StrCmp $1 0 done_${ID}
    System::Call 'user32::GetClassName(p r1, t .r3, i 64)'
    ${If} $3 == "Static"
      SetCtlColors $1 ${FG} ${BG}
    ${ElseIf} $3 == "Button"
      System::Call 'user32::GetWindowLong(p r1, i -16) i .r4'
      IntOp $4 $4 & 0xF
      ${If} $4 == 7
      ${OrIf} $4 == 2
      ${OrIf} $4 == 3
      ${OrIf} $4 == 4
      ${OrIf} $4 == 5
      ${OrIf} $4 == 6
      ${OrIf} $4 == 9
        System::Call 'uxtheme::SetWindowTheme(p r1, w "", w "")'
        SetCtlColors $1 ${FG} ${BG}
      ${Else}
        !insertmacro DarkTheme $1
      ${EndIf}
    ${ElseIf} $3 == "Edit"
      SetCtlColors $1 ${FG} 1b1e26
    ${ElseIf} $3 == "SysTreeView32"
      !insertmacro DarkTheme $1
      SetCtlColors $1 ${FG} 14161b
      SendMessage $1 0x111D 0 ${CR_PANEL}
      SendMessage $1 0x111E 0 ${CR_FG}
      SendMessage $1 0x1128 0 0x00463f36
    ${ElseIf} $3 == "SysListView32"
      !insertmacro DarkTheme $1
      SetCtlColors $1 ${FG} 14161b
      SendMessage $1 0x1001 0 ${CR_PANEL}
      SendMessage $1 0x1026 0 ${CR_PANEL}
      SendMessage $1 0x1024 0 ${CR_FG}
    ${ElseIf} $3 == "msctls_progress32"
      System::Call 'uxtheme::SetWindowTheme(p r1, w "", w "")'
      SendMessage $1 0x0409 0 ${CR_AMBER}
      SendMessage $1 0x2001 0 ${CR_PANEL}
    ${ElseIf} $3 == "ScrollBar"
      !insertmacro DarkTheme $1
    ${EndIf}
    System::Call 'user32::InvalidateRect(p r1, p 0, i 1)'
    IntOp $2 $2 + 1
    IntCmp $2 80 done_${ID}
    Goto loop_${ID}
  done_${ID}:
  StrCpy $1 0
!macroend

!macro DarkInitBody ID
  StrCpy $R8 0
  ReadRegStr $0 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "CurrentBuildNumber"
  IntCmp $0 17763 0 skip_${ID}
    StrCpy $R8 1
    System::Call 'uxtheme::#135(i 2)'
    System::Call 'uxtheme::#136()'
    System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 20, *i 1, i 4) i .r0'
    ${If} $0 != 0
      System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 19, *i 1, i 4)'
    ${EndIf}
  skip_${ID}:
  SetCtlColors $HWNDPARENT ${FG} ${BG}
  !insertmacro DarkWalk $HWNDPARENT ${ID}
!macroend

!macro DarkPageBody ID
  FindWindow $0 "#32770" "" $HWNDPARENT
  SetCtlColors $0 ${FG} ${BG}
  !insertmacro DarkWalk $0 ${ID}
  !insertmacro DarkWalk $HWNDPARENT ${ID}o
!macroend

Function DarkInit
  !insertmacro DarkInitBody ia
FunctionEnd
Function un.DarkInit
  !insertmacro DarkInitBody ib
FunctionEnd
Function DarkPage
  !insertmacro DarkPageBody pa
FunctionEnd
Function un.DarkPage
  !insertmacro DarkPageBody pb
FunctionEnd
Function DarkWelcome
  !insertmacro DarkWalk $HWNDPARENT wo
FunctionEnd
Function DarkFinish
  ${If} $mui.FinishPage.Run != ""
    System::Call 'uxtheme::SetWindowTheme(p $mui.FinishPage.Run, w "", w "")'
    SetCtlColors $mui.FinishPage.Run ${FG} ${BG}
  ${EndIf}
  !insertmacro DarkWalk $HWNDPARENT fo
FunctionEnd

!macro Step NUM TOTAL TEXT STEP NAME
  step_${NAME}:
  DetailPrint " "
  DetailPrint "Крок ${NUM} з ${TOTAL}: ${TEXT}"
  nsExec::ExecToLog 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\installer\bootstrap.ps1" -Step ${STEP} -Root "$INSTDIR" -Gpu $R9'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_ICONEXCLAMATION|MB_ABORTRETRYIGNORE "Не вдалося виконати крок «${TEXT}».$\r$\n$\r$\nПеревірте підключення до інтернету і натисніть «Повторити». Повний журнал збережено на робочому столі: «InkBeat - install log.txt». Якщо помилка повторюється, надішліть цей файл.$\r$\n$\r$\n«Пропустити» — продовжити без цього кроку (програма може працювати неповністю)." /SD IDABORT IDRETRY step_${NAME} IDIGNORE next_${NAME}
    Abort "Встановлення перервано на кроці «${TEXT}»."
  ${EndIf}
  next_${NAME}:
!macroend

Section "InkBeat (обов'язково)" SecMain
  SectionIn RO
  nsExec::Exec `powershell.exe -NoProfile -Command "Get-Process python,pythonw -ErrorAction SilentlyContinue | Where-Object { $$_.Path -like '$INSTDIR\runtime\*' } | Stop-Process -Force"`
  Pop $0
  SetOutPath "$INSTDIR"
  RMDir /r "$INSTDIR\app"
  File /r "${PAYLOAD}${PSEP}*"
  File "${OUTDIR}${PSEP}InkBeat.exe"
  WriteUninstaller "$INSTDIR\Видалити InkBeat.exe"
  WriteRegStr HKCU "Software\InkBeat" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "InkBeat"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${APPVER}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "InkBeat"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\InkBeat.exe"
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Видалити InkBeat.exe"'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${UNKEY}" "EstimatedSize" 1500000
  CreateDirectory "$SMPROGRAMS\InkBeat"
  CreateShortcut "$SMPROGRAMS\InkBeat\InkBeat.lnk" "$INSTDIR\InkBeat.exe" "" "$INSTDIR\InkBeat.exe" 0
  CreateShortcut "$SMPROGRAMS\InkBeat\Діагностика InkBeat.lnk" "$INSTDIR\Діагностика.bat" "" "$INSTDIR\InkBeat.exe" 0
  CreateShortcut "$SMPROGRAMS\InkBeat\Видалити InkBeat.lnk" "$INSTDIR\Видалити InkBeat.exe"
SectionEnd

Section /o "Розбір готової пісні на доріжки — встановити зараз" SecSep
SectionEnd

Section "Прискорення відеокартою NVIDIA для розбору (якщо є)" SecGpu
SectionEnd

Section "Ярлик на робочому столі" SecDesk
  CreateShortcut "$DESKTOP\InkBeat.lnk" "$INSTDIR\InkBeat.exe" "" "$INSTDIR\InkBeat.exe" 0
SectionEnd

Section "-Компоненти" SecDeps
  StrCpy $R9 "cpu"
  ${If} ${SectionIsSelected} ${SecGpu}
    StrCpy $R9 "auto"
  ${EndIf}
  SetDetailsPrint both
  ${If} ${SectionIsSelected} ${SecSep}
    !insertmacro Step 1 8 "Перевіряю WebView2 (рушій вікна програми)" webview2 webview2
    !insertmacro Step 2 8 "Перевіряю бібліотеки Visual C++ (може з'явитися запит Windows)" vcredist vcredist
    !insertmacro Step 3 8 "Завантажую власний Python для InkBeat" python python
    !insertmacro Step 4 8 "Готую швидкий встановлювач пакетів" pip pip
    !insertmacro Step 5 8 "Встановлюю модулі звуку, вікна й VST" deps deps
    !insertmacro Step 6 8 "Завантажую обчислювальний рушій для розбору пісні (найбільший крок)" torch torch
    !insertmacro Step 7 8 "Завантажую модель розділення доріжок" model model
    !insertmacro Step 8 8 "Перевіряю встановлення і готую перший запуск" verify verify
  ${Else}
!ifdef FULL
    !insertmacro Step 1 3 "Перевіряю WebView2 (рушій вікна програми)" webview2 webview2c
    !insertmacro Step 2 3 "Перевіряю бібліотеки Visual C++ (може з'явитися запит Windows)" vcredist vcredistc
    !insertmacro Step 3 3 "Перевіряю встановлення і готую перший запуск" verify verifyc
!else
    !insertmacro Step 1 6 "Перевіряю WebView2 (рушій вікна програми)" webview2 webview2b
    !insertmacro Step 2 6 "Перевіряю бібліотеки Visual C++ (може з'явитися запит Windows)" vcredist vcredistb
    !insertmacro Step 3 6 "Завантажую власний Python для InkBeat" python pythonb
    !insertmacro Step 4 6 "Готую швидкий встановлювач пакетів" pip pipb
    !insertmacro Step 5 6 "Встановлюю модулі звуку, вікна й VST" deps depsb
    !insertmacro Step 6 6 "Перевіряю встановлення і готую перший запуск" verify verifyb
!endif
  ${EndIf}
  DetailPrint " "
  DetailPrint "Готово."
SectionEnd

Function .onInit
  SetShellVarContext current
  UserInfo::GetAccountType
  Pop $0
  ${If} $0 != "admin"
    MessageBox MB_ICONSTOP|MB_OK "Для встановлення InkBeat потрібні права адміністратора. Запустіть інсталятор ще раз і погодьтеся на запит Windows." /SD IDOK
    Quit
  ${EndIf}
  UserInfo::GetName
  Pop $1
  System::Call 'wtsapi32::WTSQuerySessionInformationW(p 0, i -1, i 5, *p .r2, *i .r3) i .r4'
  ${If} $4 != 0
    System::Call '*$2(&w256 .r5)'
    System::Call 'wtsapi32::WTSFreeMemory(p r2)'
    ${If} $5 != ""
    ${AndIf} $5 != $1
      MessageBox MB_ICONEXCLAMATION|MB_OK "Інсталятор запущено від імені облікового запису «$1», а у Windows працює «$5». Тоді InkBeat встановився б для «$1», і «$5» його не побачив би.$\r$\n$\r$\nУвійдіть у Windows як адміністратор («$5» має бути адміністратором) або попросіть адміністратора встановити InkBeat у його обліковому записі." /SD IDOK
      Quit
    ${EndIf}
  ${EndIf}
FunctionEnd

Function RunAsUser
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\InkBeat.exe"'
FunctionEnd

Section "Uninstall"
  nsExec::Exec `powershell.exe -NoProfile -Command "Get-Process python,pythonw -ErrorAction SilentlyContinue | Where-Object { $$_.Path -like '$INSTDIR\runtime\*' } | Stop-Process -Force"`
  Pop $0
  Delete "$DESKTOP\InkBeat.lnk"
  RMDir /r "$SMPROGRAMS\InkBeat"
  StrCpy $1 "0"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Видалити також ваші проєкти, бібліотеку семплів, пресети та завантажені модулі (папки «Документи\InkBeat Projects» і «data» у папці програми)?$\r$\n$\r$\nЯкщо ви не впевнені — натисніть «Ні»." /SD IDNO IDNO keep
    StrCpy $1 "1"
  keep:
  ${If} $1 == "0"
    IfFileExists "$INSTDIR\data\*.*" 0 nodata_out
      Rename "$INSTDIR\data" "$INSTDIR-data-keep"
    nodata_out:
  ${EndIf}
  RMDir /r "$INSTDIR"
  ${If} $1 == "0"
    IfFileExists "$INSTDIR-data-keep\*.*" 0 nodata_in
      CreateDirectory "$INSTDIR"
      Rename "$INSTDIR-data-keep" "$INSTDIR\data"
    nodata_in:
  ${Else}
    RMDir /r "$DOCUMENTS\InkBeat Projects"
    RMDir /r "$PROFILE\.inkbeat"
  ${EndIf}
  DeleteRegKey HKCU "${UNKEY}"
  DeleteRegKey HKCU "Software\InkBeat"
SectionEnd
