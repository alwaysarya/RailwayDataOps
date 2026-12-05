@echo off
setlocal
cd /d "%~dp0"

set "SRC=state_backup\latest"
if not exist "%SRC%\database\railguard.db" goto :missing
if not exist "%SRC%\.env" goto :missing

echo This will overwrite the current RailGuard database, storage, reports, templates, static files, configs and .env.
set /p CONFIRM=Type YES to continue:
if /I not "%CONFIRM%"=="YES" exit /b 0

copy /Y "%SRC%\.env" ".env" >nul
xcopy /E /I /Y /Q "%SRC%\configs\*" "configs\" >nul
copy /Y "%SRC%\database\railguard.db" "database\railguard.db" >nul
if exist "%SRC%\storage" xcopy /E /I /Y /Q "%SRC%\storage\*" "storage\" >nul
if exist "%SRC%\artifacts\reports" xcopy /E /I /Y /Q "%SRC%\artifacts\reports\*" "artifacts\reports\" >nul
xcopy /E /I /Y /Q "%SRC%\templates\*" "templates\" >nul
if exist "%SRC%\static" xcopy /E /I /Y /Q "%SRC%\static\*" "static\" >nul

echo Restored the saved RailGuard state.
pause
exit /b 0

:missing
echo No saved RailGuard state found. Run SAVE_STATE.bat first.
pause
exit /b 1
