<#
.SYNOPSIS
    Dependency checker and automatic installer for AlphaNumeric Pattern Series Generator (Windows).
.DESCRIPTION
    Checks and optionally installs:
      1. Microsoft Visual C++ 2015-2022 Redistributable (x64)
      2. Python 3.13 (x64)
      3. Project Python dependencies from requirements.txt into source\.venv
#>

param(
    [switch]$CheckOnly,
    [switch]$InstallVCRedist,
    [switch]$InstallPython,
    [switch]$InstallPipDeps,
    [string]$SourceDir = ""
)

$ErrorActionPreference = "Continue"
$ArchToken = if (
    ([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture -eq [System.Runtime.InteropServices.Architecture]::Arm64) -or
    ($env:PROCESSOR_ARCHITECTURE -eq "ARM64")
) { "arm64" } else { "x64" }

function Refresh-PathEnv {
    $machinePath = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    $userPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$userPath;$machinePath"
}

function Test-VCRedist {
    $dllPath = Join-Path $env:SystemRoot "System32\vcruntime140.dll"
    $regSub = if ($ArchToken -eq "arm64") { "ARM64" } else { "x64" }
    $regKey = "HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\$regSub"
    $regInstalled = $false
    if (Test-Path $regKey) {
        try {
            $val = (Get-ItemProperty -Path $regKey -ErrorAction SilentlyContinue).Installed
            if ($val -eq 1) { $regInstalled = $true }
        } catch {}
    }
    return ((Test-Path $dllPath) -or $regInstalled)
}

function Find-PythonExe {
    Refresh-PathEnv
    $candidates = @()
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $candidates += $cmd.Source }
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd) {
        try {
            $resolved = & $pyCmd.Source -3 -c "import sys; print(sys.executable)" 2>$null
            if ($resolved -and (Test-Path $resolved.Trim())) { $candidates += $resolved.Trim() }
        } catch {}
    }
    $pyDirs = if ($ArchToken -eq "arm64") {
        @("Python313-arm64", "Python313", "Python312-arm64", "Python312", "Python311-arm64", "Python311", "Python310")
    } else {
        @("Python313", "Python312", "Python311", "Python310", "Python313-arm64", "Python312-arm64")
    }
    foreach ($ver in $pyDirs) {
        $p1 = Join-Path $env:LOCALAPPDATA "Programs\Python\$ver\python.exe"
        $p2 = "C:\Program Files\$ver\python.exe"
        if (Test-Path $p1) { $candidates += $p1 }
        if (Test-Path $p2) { $candidates += $p2 }
    }
    foreach ($c in $candidates | Select-Object -Unique) {
        if ($c -like "*WindowsApps*") { continue }
        try {
            $verOut = & $c -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $verOut) {
                return @{ Path = $c; Version = $verOut.Trim() }
            }
        } catch {}
    }
    return $null
}

$hasVC = Test-VCRedist
$pyInfo = Find-PythonExe

if ($CheckOnly) {
    Write-Output "VC_REDIST_OK=$hasVC"
    if ($pyInfo) {
        Write-Output "PYTHON_OK=True"
        Write-Output "PYTHON_PATH=$($pyInfo.Path)"
        Write-Output "PYTHON_VERSION=$($pyInfo.Version)"
    } else {
        Write-Output "PYTHON_OK=False"
    }
    exit 0
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " AlphaNumeric Pattern Series Generator - Dependency Setup" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Visual C++ Redistributable (x64 / ARM64)
if ($InstallVCRedist) {
    if ($hasVC) {
        Write-Host "[OK] Microsoft Visual C++ $ArchToken Runtime is already installed." -ForegroundColor Green
    } else {
        Write-Host "[*] Installing Microsoft Visual C++ 2015-2022 Redistributable ($ArchToken)..." -ForegroundColor Yellow
        $winget = Get-Command winget -ErrorAction SilentlyContinue
        $vcPkgId = if ($ArchToken -eq "arm64") { "Microsoft.VCRedist.2015+.arm64" } else { "Microsoft.VCRedist.2015+.x64" }
        $vcUrlName = if ($ArchToken -eq "arm64") { "vc_redist.arm64.exe" } else { "vc_redist.x64.exe" }
        $installed = $false
        if ($winget) {
            & $winget.Source install --id $vcPkgId --silent --accept-package-agreements --accept-source-agreements
            if ($LASTEXITCODE -eq 0 -or (Test-VCRedist)) { $installed = $true }
        }
        if (-not $installed) {
            $tmpVc = Join-Path $env:TEMP $vcUrlName
            try {
                [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                Invoke-WebRequest -Uri "https://aka.ms/vs/17/release/$vcUrlName" -OutFile $tmpVc -UseBasicParsing
                Start-Process -FilePath $tmpVc -ArgumentList "/install", "/quiet", "/norestart" -Wait
                Remove-Item $tmpVc -Force -ErrorAction SilentlyContinue
            } catch {
                Write-Host "[WARN] Could not auto-download VC++ Runtime: $_" -ForegroundColor Red
            }
        }
    }
}

# 2. Python 3.13
if ($InstallPython) {
    $pyInfo = Find-PythonExe
    if ($pyInfo) {
        Write-Host "[OK] Python $($pyInfo.Version) is already installed at: $($pyInfo.Path)" -ForegroundColor Green
    } else {
        Write-Host "[*] Installing Python 3.13 automatically..." -ForegroundColor Yellow
        $winget = Get-Command winget -ErrorAction SilentlyContinue
        $pyInstalled = $false
        if ($winget) {
            & $winget.Source install --id Python.Python.3.13 --silent --accept-package-agreements --accept-source-agreements
            Refresh-PathEnv
            $pyInfo = Find-PythonExe
            if ($pyInfo) { $pyInstalled = $true }
        }
        if (-not $pyInstalled) {
            $pyInstallerFile = if ($ArchToken -eq "arm64") { "python-3.13.7-arm64.exe" } else { "python-3.13.7-amd64.exe" }
            $tmpPy = Join-Path $env:TEMP $pyInstallerFile
            try {
                [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.13.7/$pyInstallerFile" -OutFile $tmpPy -UseBasicParsing
                Start-Process -FilePath $tmpPy -ArgumentList "/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_pip=1", "Include_test=0" -Wait
                Remove-Item $tmpPy -Force -ErrorAction SilentlyContinue
                Refresh-PathEnv
                $pyInfo = Find-PythonExe
            } catch {
                Write-Host "[WARN] Could not auto-download Python 3.13: $_" -ForegroundColor Red
            }
        }
        if ($pyInfo) {
            Write-Host "[OK] Python $($pyInfo.Version) installed successfully." -ForegroundColor Green
        } else {
            Write-Host "[WARN] Python installation did not complete. Please check your internet connection." -ForegroundColor Red
        }
    }
}

# 3. Pip / Virtual Environment Dependencies
if ($InstallPipDeps -and $SourceDir -and (Test-Path (Join-Path $SourceDir "requirements.txt"))) {
    $pyInfo = Find-PythonExe
    if (-not $pyInfo) {
        Write-Host "[WARN] Skipping pip dependencies because Python was not found." -ForegroundColor Red
    } else {
        $venvDir = Join-Path $SourceDir ".venv"
        $venvPy = Join-Path $venvDir "Scripts\python.exe"
        if (-not (Test-Path $venvPy)) {
            Write-Host "[*] Creating Python virtual environment in $venvDir..." -ForegroundColor Yellow
            & $pyInfo.Path -m venv $venvDir
        }
        if (Test-Path $venvPy) {
            Write-Host "[*] Installing dependencies from requirements.txt (PySide6, pytest, Pillow, pyinstaller)..." -ForegroundColor Yellow
            & $venvPy -m pip install --upgrade pip
            & $venvPy -m pip install -r (Join-Path $SourceDir "requirements.txt")
            if ($LASTEXITCODE -eq 0) {
                Write-Host "[OK] All Python source dependencies installed cleanly!" -ForegroundColor Green
            } else {
                Write-Host "[WARN] pip install finished with exit code $LASTEXITCODE." -ForegroundColor Yellow
            }
        }
    }
}

Write-Host ""
Write-Host "Dependency setup step completed." -ForegroundColor Cyan
