@echo off
cd /d "%~dp0"
taskkill /F /IM LiberiaDPI.exe >nul 2>&1
timeout /t 2 /nobreak >nul
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('MyDocuments')"`) do set "OUT=%%i\LiberiaDPI"
if exist "%OUT%\LiberiaDPI.exe" del /f /q "%OUT%\LiberiaDPI.exe"
if exist "%OUT%\LiberiaDPI.exe" (
  echo Eski uygulama silinemedi. Gorev Yoneticisi'nden LiberiaDPI'yi kapat, sonra tekrar dene.
  goto hata
)
rmdir /s /q "%TEMP%\liberia_build" >nul 2>&1
echo Python 3.13 hazirlaniyor, bekle...
py install --yes 3.13 || (echo y | py install 3.13)
py -3.13 -c "import sys" || goto nopy
echo LiberiaDPI kuruluyor, bekle...
py -3.13 -m pip install -r requirements.txt pyinstaller || goto hata
py -3.13 -m PyInstaller --clean --noconfirm --onefile --windowed --uac-admin --collect-all pydivert --collect-all pystray --collect-all webview --collect-all clr_loader --collect-all pythonnet --hidden-import pystray._win32 --hidden-import webview.platforms.edgechromium --hidden-import webview.platforms.winforms --icon "%~dp0app\icon.ico" --add-data "%~dp0app\symbol.png;." --add-data "%~dp0app\ui.html;." --add-data "%~dp0app\icon.ico;." --add-data "%~dp0app\donate.json;." --name "LiberiaDPI" --workpath "%TEMP%\liberia_build" --specpath "%TEMP%\liberia_build" --distpath "%OUT%" "%~dp0app\liberia_dpi.pyw" || goto hata
if not exist "%OUT%\LiberiaDPI.exe" goto hata
rmdir /s /q "%TEMP%\liberia_build" >nul 2>&1
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Programs')+'\LiberiaDPI.lnk'); $s.TargetPath=$env:OUT+'\LiberiaDPI.exe'; $s.Save()" || goto hata
echo.
echo BITTI. Baslat menusune LiberiaDPI yaz.
pause
exit /b
:nopy
echo.
echo Python 3.13 kurulamadi. python.org/downloads adresinden 3.13 surumunu kur, sonra kur.bat dosyasini tekrar calistir.
:hata
echo.
echo HATA oldu. Bu pencerenin fotografini at.
pause
