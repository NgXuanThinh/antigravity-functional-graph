@echo off
setlocal
echo Setting up Antigravity Function Mapper v2 (Portable Local Setup)...

:: %~dp0 is the directory containing this script
set "SOURCE_DIR=%~dp0"
set "ANTIGRAVITY_DIR=.\.antigravity"
set "WORKFLOWS_DIR=.\.agents\workflows"
set "RULES_DIR=.\.agents\rules"

echo Targeting: %CD%
echo Source: %SOURCE_DIR%

:: Create directories
if not exist "%ANTIGRAVITY_DIR%" mkdir "%ANTIGRAVITY_DIR%"
if not exist "%WORKFLOWS_DIR%" mkdir "%WORKFLOWS_DIR%"
if not exist "%RULES_DIR%" mkdir "%RULES_DIR%"

:: Copy Rules
copy /Y "%SOURCE_DIR%GEMINI.md" "%RULES_DIR%\GEMINI.md" >nul

:: Copy Workflows
copy /Y "%SOURCE_DIR%.agents\workflows\create_function_diagram.md" "%WORKFLOWS_DIR%\create_function_diagram.md" >nul
copy /Y "%SOURCE_DIR%.agents\workflows\update_diagram.md" "%WORKFLOWS_DIR%\update_diagram.md" >nul

:: Copy Pre-Packaged Zero-Dependency Mapper Engines (Python + Node.js)
copy /Y "%SOURCE_DIR%engine\mapper.py" "%ANTIGRAVITY_DIR%\mapper.py" >nul
copy /Y "%SOURCE_DIR%engine\mapper.js" "%ANTIGRAVITY_DIR%\mapper.js" >nul

echo.
echo Local setup complete (v2)!
echo   Rules     : %RULES_DIR%\GEMINI.md
echo   Workflows : %WORKFLOWS_DIR%\create_function_diagram.md, update_diagram.md
echo   Engines   : %ANTIGRAVITY_DIR%\mapper.py, mapper.js
echo.
echo Tip: Add ".antigravity/scan_result.json" and ".antigravity/need_duty.json" to your .gitignore.
pause
