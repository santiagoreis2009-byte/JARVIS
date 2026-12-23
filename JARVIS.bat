@echo off
chcp 65001 >nul
cd /d "%~dp0desktop"

where node >nul 2>&1 || (echo Falta instalar o Node.js. & pause & exit /b 1)
if not exist "..\frontend\node_modules\vite" (echo Falta instalar o frontend: corre "npm install" na pasta frontend. & pause & exit /b 1)

rem So na primeira vez: instala a aplicacao
if not exist "node_modules\electron\package.json" call npm install
if not exist "node_modules\electron\dist\electron.exe" node "node_modules\electron\install.js"
if not exist "node_modules\electron\dist\electron.exe" (echo Nao consegui instalar o Electron. & pause & exit /b 1)

start "" "node_modules\electron\dist\electron.exe" "%~dp0desktop"
