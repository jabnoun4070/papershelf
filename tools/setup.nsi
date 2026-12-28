; The installer of Papershelf. tools/installer.py calls it with VERSION, FROM, OUT, SIZE and ART.
Unicode true
!ifdef WIDE                                     ; the NSIS for Windows makes 32-bit installers only, which run on every Windows of 64 bits
Target amd64-unicode
!endif
SetCompressor /SOLID /FINAL lzma
SetCompressorDictSize 64
!include MUI2.nsh
!include FileFunc.nsh
!include LogicLib.nsh
!include x64.nsh

Name "Papershelf"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\Papershelf"
InstallDirRegKey HKCU "Software\Papershelf" "Folder"
RequestExecutionLevel user
BrandingText "Papershelf ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Papershelf"
VIAddVersionKey "FileDescription" "Installs Papershelf"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Jihed Jabnoun, MIT licence"

!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Papershelf"
!define RUN "Software\Microsoft\Windows\CurrentVersion\Run"
!define MUI_ICON "${FROM}${SEP}papershelf.ico"
!define MUI_UNICON "${FROM}${SEP}papershelf.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${ART}"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${ART}"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "$(WTITLE)"
!define MUI_WELCOMEPAGE_TEXT "$(WTEXT)"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "$(FTITLE)"
!define MUI_FINISHPAGE_TEXT "$(FTEXT)"
!define MUI_FINISHPAGE_RUN "$INSTDIR\python\pythonw.exe"
!define MUI_FINISHPAGE_RUN_PARAMETERS "-m papershelf app"
!define MUI_FINISHPAGE_RUN_TEXT "$(FRUN)"
!define MUI_FINISHPAGE_SHOWREADME "https://github.com/jabnoun4070/flowcraft"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "$(FOTHER)"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "French"

LangString WTITLE ${LANG_ENGLISH} "Install Papershelf ${VERSION}"
LangString WTITLE ${LANG_FRENCH} "Installer Papershelf ${VERSION}"
LangString WTEXT ${LANG_ENGLISH} "Papershelf turns a folder of your files into a library.$\r$\n$\r$\nIt is installed for you only. Your files are not touched, and a library you already have is kept.$\r$\n$\r$\nAn open Papershelf is closed first."
LangString WTEXT ${LANG_FRENCH} "Papershelf fait d'un dossier de vos fichiers une bibliothèque.$\r$\n$\r$\nIl est installé pour vous seulement. Vos fichiers ne sont pas touchés, et une bibliothèque déjà faite est gardée.$\r$\n$\r$\nUn Papershelf ouvert est d'abord fermé."
LangString FTITLE ${LANG_ENGLISH} "Papershelf is ready"
LangString FTITLE ${LANG_FRENCH} "Papershelf est prêt"
LangString FTEXT ${LANG_ENGLISH} "Its icon is on the desktop and in the Start menu. The first time, it asks which folder holds your files."
LangString FTEXT ${LANG_FRENCH} "Son icône est sur le bureau et dans le menu Démarrer. La première fois, il demande quel dossier contient vos fichiers."
LangString FRUN ${LANG_ENGLISH} "Open Papershelf"
LangString FRUN ${LANG_FRENCH} "Ouvrir Papershelf"
LangString FOTHER ${LANG_ENGLISH} "Show me FlowCraft, the free drawing program that works with it"
LangString FOTHER ${LANG_FRENCH} "Me montrer FlowCraft, le programme de dessin gratuit qui va avec"
LangString BUSY ${LANG_ENGLISH} "Papershelf is still open. Quit it with its icon beside the clock, then press Retry."
LangString BUSY ${LANG_FRENCH} "Papershelf est encore ouvert. Quittez-le avec son icône près de l'horloge, puis cliquez sur Réessayer."
LangString MODELS ${LANG_ENGLISH} "Also remove what Papershelf downloaded later (the eyes and the mind of Warqa)?$\r$\n$\r$\nYour files and your library stay in any case."
LangString MODELS ${LANG_FRENCH} "Supprimer aussi ce que Papershelf a téléchargé ensuite (les yeux et l'esprit de Warqa) ?$\r$\n$\r$\nVos fichiers et votre bibliothèque restent dans tous les cas."

Function .onInit
  InitPluginsDir
FunctionEnd

; The files of a program that runs cannot be replaced.
!macro CLOSE UN
Function ${UN}CloseIt
  IfFileExists "$INSTDIR\python\pythonw.exe" 0 done
  ExecWait '"$INSTDIR\python\pythonw.exe" -m papershelf quit'
  again:
  StrCpy $1 0
  wait:                                         ; it needs a moment to put its things away
  ClearErrors
  Delete "$INSTDIR\python\python3.dll"
  IfErrors 0 done
  IntOp $1 $1 + 1
  Sleep 500
  IntCmp $1 40 0 wait 0
  IfSilent 0 +2
  Abort
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(BUSY)" IDRETRY again
  Abort
  done:
FunctionEnd
!macroend
!insertmacro CLOSE ""
!insertmacro CLOSE "un."

Section "Papershelf"
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Papershelf needs Windows with 64 bits." /SD IDOK
    Abort
  ${EndIf}
  Call CloseIt
  SetOutPath "$INSTDIR"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\tesseract"
  File /r "${FROM}${SEP}*.*"
  ; a library opened by the earlier start file is closed too, and the program part it made is not needed any more
  ExecWait '"$INSTDIR\python\pythonw.exe" -m papershelf quit'
  IfFileExists "$LOCALAPPDATA\PapershelfApp\pyvenv.cfg" 0 +3
  IfFileExists "$LOCALAPPDATA\PapershelfApp\Scripts\pythonw.exe" 0 +2
  RMDir /r "$LOCALAPPDATA\PapershelfApp"
  SetOutPath "$PROFILE"
  CreateShortcut "$SMPROGRAMS\Papershelf.lnk" "$INSTDIR\python\pythonw.exe" "-m papershelf app" "$INSTDIR\papershelf.ico" 0
  CreateShortcut "$DESKTOP\Papershelf.lnk" "$INSTDIR\python\pythonw.exe" "-m papershelf app" "$INSTDIR\papershelf.ico" 0
  ReadRegStr $0 HKCU "${RUN}" "Papershelf"
  ${If} $0 != ""
    WriteRegStr HKCU "${RUN}" "Papershelf" '"$INSTDIR\python\pythonw.exe" -m papershelf app --hidden'
  ${EndIf}
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Papershelf" "Folder" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "DisplayName" "Papershelf"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "Publisher" "Jihed Jabnoun"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\papershelf.ico"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" ${SIZE}
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Call un.CloseIt
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\tesseract"
  Delete "$INSTDIR\update-result.json"
  Delete "$INSTDIR\papershelf.ico"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\OTHER LICENSES.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Papershelf.lnk"
  Delete "$DESKTOP\Papershelf.lnk"
  DeleteRegValue HKCU "${RUN}" "Papershelf"
  DeleteRegKey HKCU "${KEY}"
  DeleteRegKey HKCU "Software\Papershelf"
  IfFileExists "$LOCALAPPDATA\Papershelf\*.*" 0 keep
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "$(MODELS)" /SD IDNO IDNO keep
  RMDir /r "$LOCALAPPDATA\Papershelf\eyes"
  RMDir /r "$LOCALAPPDATA\Papershelf\spirit"
  RMDir "$LOCALAPPDATA\Papershelf"
  keep:
SectionEnd
