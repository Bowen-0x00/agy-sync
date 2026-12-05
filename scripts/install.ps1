# Standalone zero-dependency installer for agy-sync on Windows PowerShell 5.1 & 7+
# Installs package to %USERPROFILE%\.local\share\agy-sync and shims (.ps1/.cmd/sh) to %USERPROFILE%\.local\bin.

$ErrorActionPreference = "Stop"

$repo = if ($env:AGY_SYNC_REPO) { $env:AGY_SYNC_REPO } else { "Bowen-0x00/agy-sync" }
$ref = if ($env:AGY_SYNC_REF) { $env:AGY_SYNC_REF } else { "main" }
$installDir = if ($env:AGY_SYNC_INSTALL_DIR) { $env:AGY_SYNC_INSTALL_DIR } else { Join-Path $env:USERPROFILE ".local\share\agy-sync" }
$binDir = if ($env:AGY_SYNC_BIN_DIR) { $env:AGY_SYNC_BIN_DIR } else { Join-Path $env:USERPROFILE ".local\bin" }

function Resolve-Python {
    foreach ($cand in @("python", "python3", "py")) {
        $cmd = Get-Command $cand -ErrorAction SilentlyContinue
        if ($cmd) {
            try {
                if ($cand -eq "py") {
                    & $cmd.Source -3 -c "import sys; assert sys.version_info >= (3, 10)" 2>$null
                    if ($LASTEXITCODE -eq 0) {
                        $p = & $cmd.Source -3 -c "import sys; print(sys.executable)"
                        if ($p) { return $p.Trim() }
                    }
                } else {
                    & $cmd.Source -c "import sys; assert sys.version_info >= (3, 10)" 2>$null
                    if ($LASTEXITCODE -eq 0) { return $cmd.Source }
                }
            } catch {}
        }
    }
    throw "Python 3.10+ is required and was not found on PATH."
}

$pyExe = Resolve-Python
New-Item -ItemType Directory -Force -Path $installDir, $binDir | Out-Null

$localSrc = $null
if ($PSScriptRoot) {
    $candSrc = Join-Path (Split-Path -Parent $PSScriptRoot) "src\agy_sync"
    if (Test-Path -LiteralPath $candSrc) {
        $localSrc = $candSrc
    }
}

$pkgDst = Join-Path $installDir "agy_sync"
if ($localSrc) {
    Write-Host "Installing agy-sync from local repository..."
    if (Test-Path -LiteralPath $pkgDst) { Remove-Item -Recurse -Force -LiteralPath $pkgDst }
    Copy-Item -Recurse -Force -LiteralPath $localSrc -Destination $pkgDst
} else {
    Write-Host "Downloading agy-sync ($repo@$ref)..."
    $tmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("agy_sync_install_" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
    try {
        $zipPath = Join-Path $tmpDir "agy-sync.zip"
        $url = "https://github.com/$repo/archive/refs/heads/$ref.zip"
        Invoke-WebRequest -Uri $url -OutFile $zipPath -UseBasicParsing
        Expand-Archive -Path $zipPath -DestinationPath $tmpDir -Force
        $found = Get-ChildItem -Path $tmpDir -Directory -Recurse | Where-Object { $_.FullName -like "*\src\agy_sync" } | Select-Object -First 1
        if (-not $found) { throw "Failed to locate src\agy_sync in downloaded archive." }
        if (Test-Path -LiteralPath $pkgDst) { Remove-Item -Recurse -Force -LiteralPath $pkgDst }
        Copy-Item -Recurse -Force -LiteralPath $found.FullName -Destination $pkgDst
    } finally {
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue -LiteralPath $tmpDir
    }
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

# 1. PowerShell launcher
$ps1Content = @"
# agy-sync PowerShell launcher (Windows PowerShell 5.1 & PowerShell 7+)
`$ErrorActionPreference = "Continue"

`$installDir = '$installDir'
`$pyExe = `$null
foreach (`$cand in @("python", "python3")) {
    `$cmd = Get-Command `$cand -ErrorAction SilentlyContinue
    if (`$cmd) { `$pyExe = `$cmd.Source; break }
}
if (-not `$pyExe) { `$pyExe = "python" }

`$tmpBase = [System.IO.Path]::GetTempPath()
`$runId = [System.Guid]::NewGuid().ToString("N")
`$argsFile = Join-Path `$tmpBase "agy_sync_args_`$runId.json"
`$utf8NoBom = New-Object System.Text.UTF8Encoding(`$false)
`$prevPyUtf8 = [System.Environment]::GetEnvironmentVariable("PYTHONUTF8", "Process")
`$prevPyPath = [System.Environment]::GetEnvironmentVariable("PYTHONPATH", "Process")
`$newPyPath = if (`$prevPyPath) { "`$installDir;`$prevPyPath" } else { `$installDir }

try {
    `$jsonArgs = ConvertTo-Json -InputObject @(`$args) -Compress -Depth 4
    [System.IO.File]::WriteAllText(`$argsFile, `$jsonArgs, `$utf8NoBom)

    [System.Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "Process")
    [System.Environment]::SetEnvironmentVariable("PYTHONPATH", `$newPyPath, "Process")
    & `$pyExe -m agy_sync --args-file `$argsFile
    `$code = `$LASTEXITCODE
} finally {
    [System.Environment]::SetEnvironmentVariable("PYTHONUTF8", `$prevPyUtf8, "Process")
    [System.Environment]::SetEnvironmentVariable("PYTHONPATH", `$prevPyPath, "Process")
    Remove-Item -LiteralPath `$argsFile -Force -ErrorAction SilentlyContinue
}
exit `$code
"@
[System.IO.File]::WriteAllText((Join-Path $binDir "agy-sync.ps1"), $ps1Content, $utf8NoBom)

# 2. CMD launcher
$cmdContent = @"
@ECHO off
endLocal 2>NUL & goto #_undefined_# 2>NUL || title %COMSPEC% & python -c "import os,sys; sys.path.insert(0, r'$installDir'); from agy_sync.cli import cli; cli()" -- %*
"@
[System.IO.File]::WriteAllText((Join-Path $binDir "agy-sync.cmd"), $cmdContent, $utf8NoBom)

# 3. Git Bash / MSYS2 launcher
$installDirPosix = $installDir -replace "\\", "/"
$shContent = "#!/bin/sh`nexport PYTHONPATH=`"$installDirPosix`${PYTHONPATH:+:`$PYTHONPATH}`"`nexport PYTHONUTF8=1`nexec python -m agy_sync -- `"`$@`"`n"
[System.IO.File]::WriteAllText((Join-Path $binDir "agy-sync"), $shContent, $utf8NoBom)

# Ensure binDir is in User PATH
$userPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
$parts = if ($userPath) { $userPath -split ";" | Where-Object { $_ } } else { @() }
if ($parts -notcontains $binDir) {
    $newPath = (@($parts) + $binDir) -join ";"
    [System.Environment]::SetEnvironmentVariable("Path", $newPath, "User")
    Write-Host "Added $binDir to your User PATH. Restart your terminal to apply."
}

Write-Host "Installed agy-sync to $binDir (using $pyExe)"
Write-Host "Verify with: agy-sync --help"
