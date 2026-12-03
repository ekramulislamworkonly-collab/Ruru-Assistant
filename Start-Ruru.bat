<# :
@echo off
setlocal
set "RURU_ROOT=%~dp0"
set "RURU_ARGS=%*"
powershell -NoProfile -ExecutionPolicy Bypass -Command "& ([ScriptBlock]::Create([System.IO.File]::ReadAllText('%~f0')))"
exit /b %ERRORLEVEL%
#>

$ErrorActionPreference = "Stop"
$Root = $env:RURU_ROOT.TrimEnd("\")
$SmokeTest = ($env:RURU_ARGS -match "--smoke-test")

Set-Location $Root
[Console]::Title = "Ruru Assistant Launcher"

Write-Host "============================================================================" -ForegroundColor Cyan
Write-Host "  Ruru Assistant - One-Click Launcher (100% Free & Open-Source Stack)" -ForegroundColor Cyan
Write-Host "============================================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Ensure environment files exist
if (-not (Test-Path "$Root\.env") -and (Test-Path "$Root\.env.example")) {
    Copy-Item "$Root\.env.example" "$Root\.env" -Force
    Write-Host "[SETUP] Created .env from .env.example" -ForegroundColor DarkGray
}
if (-not (Test-Path "$Root\frontend\.env.local") -and (Test-Path "$Root\frontend\.env.example")) {
    Copy-Item "$Root\frontend\.env.example" "$Root\frontend\.env.local" -Force
    Write-Host "[SETUP] Created frontend\.env.local from frontend\.env.example" -ForegroundColor DarkGray
}

# 2. Start PostgreSQL & Redis via Docker Compose if Docker is available
Write-Host "[1/4] Checking Docker for PostgreSQL and Redis..."
$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
if ($dockerCmd) {
    $null = & docker info 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "      Starting PostgreSQL and Redis containers..." -ForegroundColor Green
        & docker compose up -d
    } else {
        Write-Host "      Docker installed but daemon is not running - skipping containers." -ForegroundColor Yellow
    }
} else {
    Write-Host "      Docker not installed - skipping containers (PostgreSQL offline)." -ForegroundColor Yellow
}
Write-Host ""

$beProc = $null
$feProc = $null
$backendMode = "none"

function Stop-ProcessTree([int]$ProcessId) {
    if ($ProcessId -gt 0) {
        $null = & taskkill /PID $ProcessId /T /F 2>$null
    }
}

function Stop-PortListener([int]$Port) {
    $lines = & netstat -ano -p TCP 2>$null | Select-String ":$Port\s+.*LISTENING\s+(\d+)"
    foreach ($match in $lines) {
        if ($match.Matches.Count -gt 0) {
            $ownerPid = [int]$match.Matches[0].Groups[1].Value
            if ($ownerPid -gt 0) {
                Stop-Process -Id $ownerPid -Force -ErrorAction SilentlyContinue
            }
        }
    }
}

try {
    # 3. Start FastAPI Backend
    Write-Host "[2/4] Starting FastAPI Backend (http://localhost:8000)..."
    $venvUvicorn = Join-Path $Root "backend\.venv\Scripts\uvicorn.exe"
    $venvPython = Join-Path $Root "backend\.venv\Scripts\python.exe"

    $startWindowArgs = @{}
    if ($SmokeTest) {
        $startWindowArgs["NoNewWindow"] = $true
    }

    if (Test-Path $venvUvicorn) {
        $backendMode = "win-venv"
        $alembicExe = Join-Path $Root "backend\.venv\Scripts\alembic.exe"
        if (Test-Path $alembicExe) {
            try {
                $pgCheck = New-Object System.Net.Sockets.TcpClient
                $asyncPg = $pgCheck.BeginConnect("127.0.0.1", 5432, $null, $null)
                if ($asyncPg.AsyncWaitHandle.WaitOne(700) -and $pgCheck.Connected) {
                    $pgCheck.Close()
                    Write-Host "      Applying database migrations (alembic upgrade head)..." -ForegroundColor Green
                    Push-Location (Join-Path $Root "backend")
                    & $alembicExe upgrade head
                    Pop-Location
                } else {
                    $pgCheck.Close()
                }
            } catch {}
        }
        $beProc = Start-Process -FilePath $venvPython `
            -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000" `
            -WorkingDirectory (Join-Path $Root "backend") `
            @startWindowArgs `
            -PassThru
    } else {
        $winPythonWorks = $false
        try {
            $null = & python -c "import sys; raise SystemExit(0)" 2>$null
            if ($LASTEXITCODE -eq 0) { $winPythonWorks = $true }
        } catch {}

        if ($winPythonWorks) {
            $backendMode = "win-venv"
            Write-Host "      Creating Windows Python virtual environment..." -ForegroundColor Yellow
            & python -m venv (Join-Path $Root "backend\.venv")
            & (Join-Path $Root "backend\.venv\Scripts\pip.exe") install -r (Join-Path $Root "backend\requirements.txt")
            $beProc = Start-Process -FilePath $venvPython `
                -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000" `
                -WorkingDirectory (Join-Path $Root "backend") `
                @startWindowArgs `
                -PassThru
        } else {
            $wslCmd = Get-Command wsl -ErrorAction SilentlyContinue
            if ($wslCmd) {
                $null = & wsl -d Ubuntu -- which python3 2>$null
                if ($LASTEXITCODE -eq 0) {
                    $backendMode = "wsl"
                    $drive = $Root.Substring(0, 1).ToLower()
                    $rest = $Root.Substring(2).Replace("\", "/")
                    $wslBackend = "/mnt/$drive$rest/backend"
                    Write-Host "      Using WSL Ubuntu Python environment..." -ForegroundColor Green
                    $beProc = Start-Process -FilePath "wsl" `
                        -ArgumentList "-d", "Ubuntu", "--", "bash", "-lc", "set -e; cd '$wslBackend'; test -x ~/.cache/ruru-venv/bin/uvicorn || (python3 -m venv ~/.cache/ruru-venv && ~/.cache/ruru-venv/bin/pip install -r requirements.txt); ~/.cache/ruru-venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000" `
                        @startWindowArgs `
                        -PassThru
                }
            }
        }
    }

    if ($backendMode -eq "none" -or -not $beProc) {
        throw "Python 3.11+ was not found on Windows or WSL Ubuntu. Please install Python 3.11+."
    }

    # 4. Start Next.js Frontend
    Write-Host "[3/4] Starting Next.js Frontend (http://localhost:3000)..."
    $nodeCmd = Get-Command node -ErrorAction SilentlyContinue
    if (-not $nodeCmd) {
        throw "Node.js was not found. Please install Node.js 20+."
    }

    $frontendDir = Join-Path $Root "frontend"
    if (-not (Test-Path (Join-Path $frontendDir "node_modules"))) {
        Write-Host "      Installing frontend dependencies..." -ForegroundColor Yellow
        Push-Location $frontendDir
        & npm.cmd install
        Pop-Location
    }

    $feProc = Start-Process -FilePath "node" `
        -ArgumentList "node_modules/next/dist/bin/next", "dev", "-p", "3000" `
        -WorkingDirectory $frontendDir `
        @startWindowArgs `
        -PassThru

    # 5. Wait for both servers
    Write-Host "[4/4] Waiting for Backend and Frontend to respond..."
    $beReady = $false
    $feReady = $false
    for ($i = 0; $i -lt 60; $i++) {
        if (-not $beReady) {
            try {
                if ((Invoke-WebRequest -Uri "http://127.0.0.1:8000/" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) {
                    $beReady = $true
                }
            } catch {}
        }
        if (-not $feReady) {
            try {
                if ((Invoke-WebRequest -Uri "http://127.0.0.1:3000/" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) {
                    $feReady = $true
                }
            } catch {}
        }
        if ($beReady -and $feReady) { break }
        Start-Sleep -Milliseconds 500
    }

    Write-Host ""
    Write-Host "============================================================================" -ForegroundColor Green
    Write-Host "  Backend Ready: $beReady  |  Frontend Ready: $feReady" -ForegroundColor Green
    Write-Host "  - Dashboard:    http://localhost:3000"
    Write-Host "  - Backend API:  http://localhost:8000"
    Write-Host "  - Swagger Docs: http://localhost:8000/docs"
    Write-Host "  - Health Check: http://localhost:8000/api/v1/health"
    Write-Host "============================================================================" -ForegroundColor Green
    Write-Host ""

    if (-not ($beReady -and $feReady)) {
        throw "One or more services failed to become ready within timeout."
    }

    if (-not $SmokeTest) {
        Start-Process "http://localhost:3000"
        Write-Host "Press any key to STOP all Ruru Assistant servers and exit..." -ForegroundColor Yellow
        $null = [Console]::ReadKey($true)
    }
}
finally {
    $ErrorActionPreference = "Continue"
    Write-Host ""
    Write-Host "Stopping Ruru Assistant services..."
    if ($feProc) { Stop-ProcessTree $feProc.Id }
    if ($beProc) { Stop-ProcessTree $beProc.Id }
    Stop-PortListener 3000
    Stop-PortListener 8000
    Start-Sleep -Milliseconds 300
    Stop-PortListener 3000
    Stop-PortListener 8000
    if ($backendMode -eq "wsl") {
        $null = & wsl -d Ubuntu -- pkill -f "uvicorn app.main:app" 2>$null
    }
    Write-Host "Stopped."
}
