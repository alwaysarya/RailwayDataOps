@echo off
setlocal
cd /d "%~dp0"

set "DEST=state_backup\latest"
if exist "%DEST%" rmdir /s /q "%DEST%"
mkdir "%DEST%\configs" "%DEST%\database" "%DEST%\storage" "%DEST%\artifacts\reports" "%DEST%\templates" "%DEST%\static" >nul

copy /Y ".env" "%DEST%\.env" >nul
xcopy /E /I /Y /Q "configs\*" "%DEST%\configs\" >nul
copy /Y "database\railguard.db" "%DEST%\database\railguard.db" >nul
if exist "storage" xcopy /E /I /Y /Q "storage\*" "%DEST%\storage\" >nul
if exist "artifacts\reports" xcopy /E /I /Y /Q "artifacts\reports\*" "%DEST%\artifacts\reports\" >nul
xcopy /E /I /Y /Q "templates\*" "%DEST%\templates\" >nul
if exist "static" xcopy /E /I /Y /Q "static\*" "%DEST%\static\" >nul

echo Saved current RailGuard state to:
echo %DEST%
pause
