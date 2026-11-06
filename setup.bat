@echo off
echo Setting up local Antigravity configuration...

:: %~dp0 is the directory containing this script
set "SOURCE_DIR=%~dp0"
set "ANTIGRAVITY_DIR=.\.antigravity"
set "WORKFLOWS_DIR=.\.agents\workflows"
set "RULES_DIR=.\.agents\rules"
set "WORKFLOWS_DIR=.\.agents\workflows"
set "RULES_DIR=.\.agents\rules"
set "ANTIGRAVITY_DIR=.\.antigravity"

echo Targeting: %CD%
echo Source: %SOURCE_DIR%

:: Create directories
if not exist "%ANTIGRAVITY_DIR%" mkdir "%ANTIGRAVITY_DIR%"
if not exist "%WORKFLOWS_DIR%" mkdir "%WORKFLOWS_DIR%"
if not exist "%RULES_DIR%" mkdir "%RULES_DIR%"

:: Copy Rules
copy /Y "%SOURCE_DIR%GEMINI.md" "%RULES_DIR%\GEMINI.md"

:: Copy Workflows
copy /Y "%SOURCE_DIR%.agents\workflows\create_function_diagram.md" "%WORKFLOWS_DIR%\create_function_diagram.md"
copy /Y "%SOURCE_DIR%.agents\workflows\update_diagram.md" "%WORKFLOWS_DIR%\update_diagram.md"

echo.
echo Local setup complete!
echo Skills: %SKILLS_DIR%
echo Rules: %RULES_DIR%\GEMINI.md
echo Workflows: %WORKFLOWS_DIR%
pause
