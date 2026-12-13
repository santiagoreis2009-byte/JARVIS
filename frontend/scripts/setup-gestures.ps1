# Prepara os ficheiros do MediaPipe para o controlo por gestos.
# Corre na pasta frontend, depois de "pnpm add @mediapipe/tasks-vision":
#
#   powershell -ExecutionPolicy Bypass -File .\scripts\setup-gestures.ps1
#
# Copia os ficheiros wasm da biblioteca e descarrega o modelo de maos uma
# unica vez. Depois disto, os gestos funcionam sem Internet.
#
# (Este ficheiro esta em ASCII de proposito: o PowerShell antigo le mal acentos.)

$ErrorActionPreference = "Stop"

$target = Join-Path $PSScriptRoot "..\public\mediapipe"
$wasmSource = Join-Path $PSScriptRoot "..\node_modules\@mediapipe\tasks-vision\wasm"
$wasmTarget = Join-Path $target "wasm"
$modelFile = Join-Path $target "hand_landmarker.task"
$modelUrl = "https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/resolve/main/hand_landmarker.task"

if (-not (Test-Path $wasmSource)) {
    Write-Host "ERRO: nao encontrei a biblioteca. Corre primeiro: pnpm add @mediapipe/tasks-vision"
    exit 1
}

New-Item -ItemType Directory -Force -Path $target | Out-Null

if (Test-Path $wasmTarget) {
    Remove-Item -Recurse -Force $wasmTarget
}

Copy-Item -Recurse -Force -Path $wasmSource -Destination $wasmTarget

if (-not (Test-Path $modelFile)) {
    Write-Host "A descarregar o modelo de maos (alguns MB)..."
    Invoke-WebRequest -Uri $modelUrl -OutFile $modelFile
}

$size = (Get-Item $modelFile).Length

if ($size -lt 1000000) {
    Remove-Item $modelFile
    Write-Host "ERRO: o modelo descarregado e demasiado pequeno ($size bytes). Volta a correr o script."
    exit 1
}

Write-Host ""
Write-Host "Pronto. Ficheiros em public\mediapipe:"
Get-ChildItem $wasmTarget | Select-Object Name, Length | Format-Table -AutoSize
Write-Host ("hand_landmarker.task: {0:N1} MB" -f ($size / 1MB))