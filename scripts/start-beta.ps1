<#
.SYNOPSIS
福晓通 Beta 版一键启动脚本（Windows）
自动构建 React 前端并启动 FastAPI 单端口服务，适合发布会现场演示。
#>
param(
    [int]$Port = 8000,
    [switch]$SkipBuild,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$FrontendDir = Join-Path $RepoRoot "frontend"
$BackendDir = Join-Path $RepoRoot "backend"

Write-Host "=== 福晓通 · 校园事务智能办事助手 (Beta) ===" -ForegroundColor Cyan

if (-not (Test-Path $VenvPython)) {
    Write-Host "[1/3] 正在初始化 Python 虚拟环境并安装后端依赖..." -ForegroundColor Yellow
    $pyExe = (Get-Command py -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
    if ($pyExe) {
        & $pyExe -m venv (Join-Path $RepoRoot ".venv")
    } else {
        python -m venv (Join-Path $RepoRoot ".venv")
    }
    & $VenvPython -m pip install -r (Join-Path $BackendDir "requirements.txt") -q
}

if (-not $SkipBuild) {
    Write-Host "[2/3] 正在检查并构建前端应用..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    try {
        if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
            npm install --no-audit --no-fund
        }
        npm run build
    } finally {
        Pop-Location
    }
}

$Url = "http://127.0.0.1:$Port"
Write-Host "[3/3] 正在启动福晓通全栈服务：$Url" -ForegroundColor Green
Write-Host "提示：按 Ctrl+C 停止服务；API 文档见 $Url/docs" -ForegroundColor Gray

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($u)
        Start-Sleep -Seconds 2
        Start-Process $u
    } -ArgumentList $Url | Out-Null
}

Set-Location $BackendDir
& $VenvPython -m uvicorn app.main:app --host 127.0.0.1 --port $Port
