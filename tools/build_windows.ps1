# Builds the Windows program: dist\SoundSausage (folder with SoundSausage.exe), a zip of that folder
# and the installer (Inno Setup).
#
# Needs on Windows (x64): Python 3.13 in PATH, Visual Studio 2022 (or Build Tools) with the C++ workload,
# vcpkg (VCPKG_ROOT or VCPKG_INSTALLATION_ROOT) and, for the installer, Inno Setup 6.
#
# Usage: powershell -ExecutionPolicy Bypass -File tools\build_windows.ps1 [-Python py] [-NativeOnly] [-NoInstaller]
#   -NativeOnly   only fill build\ (native libraries, helper, third-party DLLs, ffmpeg.exe); used by the test job
param(
    [string]$Python = "python",
    [switch]$NativeOnly,
    [switch]$NoInstaller
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Version = (Select-String -Path src\soundsausage\__init__.py -Pattern '^__version__ = "(.*)"').Matches[0].Groups[1].Value
Write-Host "SoundSausage $Version"
$Deps = Get-Content packaging\windows\dependencies.json -Raw | ConvertFrom-Json
New-Item -ItemType Directory -Force build, build\licenses, build\obj, build\downloads, dist | Out-Null

# --- Visual Studio compiler environment (skipped when cl.exe is already on PATH) ---
if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
    $VsWhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    $Vs = & $VsWhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (-not $Vs) { throw "Visual Studio with the C++ workload (x64 tools) not found" }
    $VcVars = Join-Path $Vs "VC\Auxiliary\Build\vcvars64.bat"
    cmd /c "`"$VcVars`" >nul && set" | ForEach-Object {
        if ($_ -match '^([^=]+)=(.*)$') { Set-Item -Path "Env:$($Matches[1])" -Value $Matches[2] }
    }
}

# --- libsamplerate and Rubber Band (vcpkg, dynamic libraries loaded through ctypes) ---
$VcpkgRoot = if ($env:VCPKG_ROOT) { $env:VCPKG_ROOT } else { $env:VCPKG_INSTALLATION_ROOT }
if (-not $VcpkgRoot -or -not (Test-Path "$VcpkgRoot\vcpkg.exe")) { throw "vcpkg not found; set VCPKG_ROOT" }
# Manifest mode: the ports and the vcpkg baseline are pinned in packaging\windows\vcpkg.json.
# An older git checkout of vcpkg first fetches that baseline commit; the vcpkg bundled with
# Visual Studio is no git checkout and downloads the baseline by itself.
if (Test-Path "$VcpkgRoot\.git") {
    $Baseline = (Get-Content packaging\windows\vcpkg.json -Raw | ConvertFrom-Json)."builtin-baseline"
    git -C $VcpkgRoot cat-file -e "$Baseline^{commit}" 2>$null
    if ($LASTEXITCODE) {
        git -C $VcpkgRoot fetch --quiet origin
        if ($LASTEXITCODE) { throw "could not fetch the vcpkg baseline $Baseline" }
    }
}
& "$VcpkgRoot\vcpkg.exe" install --triplet x64-windows "--x-manifest-root=$Root\packaging\windows" "--x-install-root=$Root\build\vcpkg" --clean-after-build
if ($LASTEXITCODE) { throw "vcpkg install failed" }
$Installed = "$Root\build\vcpkg\x64-windows"
Copy-Item "$Installed\bin\*.dll" build\ -Force
Get-ChildItem "$Installed\share" -Directory | ForEach-Object {
    $Copyright = Join-Path $_.FullName "copyright"
    if (Test-Path $Copyright) { Copy-Item $Copyright "build\licenses\$($_.Name).txt" -Force }
}
if (-not (Get-ChildItem build\samplerate.dll -ErrorAction SilentlyContinue)) { throw "samplerate.dll missing" }
if (-not (Get-ChildItem build\rubberband*.dll -ErrorAction SilentlyContinue)) { throw "rubberband DLL missing" }

# --- FFmpeg for MP3 (pinned release, checked against its SHA256) ---
$FfmpegZip = "build\downloads\ffmpeg-$($Deps.ffmpeg.version).zip"
if (-not (Test-Path $FfmpegZip) -or (Get-FileHash $FfmpegZip -Algorithm SHA256).Hash -ne $Deps.ffmpeg.sha256.ToUpper()) {
    Invoke-WebRequest $Deps.ffmpeg.url -OutFile $FfmpegZip
}
$Hash = (Get-FileHash $FfmpegZip -Algorithm SHA256).Hash
if ($Hash -ne $Deps.ffmpeg.sha256.ToUpper()) { throw "FFmpeg download has SHA256 $Hash, expected $($Deps.ffmpeg.sha256)" }
$FfmpegDir = "build\downloads\ffmpeg"
if (Test-Path $FfmpegDir) { Remove-Item -Recurse -Force $FfmpegDir }
Expand-Archive $FfmpegZip -DestinationPath $FfmpegDir
$Unpacked = Get-ChildItem $FfmpegDir -Directory | Select-Object -First 1
Copy-Item "$($Unpacked.FullName)\bin\ffmpeg.exe" build\ -Force
Copy-Item "$($Unpacked.FullName)\LICENSE" build\licenses\FFmpeg.txt -Force
Copy-Item third_party\vst3\pluginterfaces\LICENSE.txt build\licenses\VST3-MIT.txt -Force

# --- Our own native parts (MSVC, static runtime so no Visual C++ redistributable is needed) ---
$Cl = @("/nologo", "/O2", "/std:c++20", "/EHsc", "/MT", "/W3", "/Fobuild\obj\")
function Invoke-Cl([string[]]$Arguments) {
    & cl.exe @Cl @Arguments
    if ($LASTEXITCODE) { throw "cl failed: $Arguments" }
}
Invoke-Cl @("/LD", "native\dsp.cpp", "/Febuild\soundsausage_dsp.dll")
Invoke-Cl @("/LD", "/Ithird_party\vst3", "native\vst3_host.cpp", "third_party\vst3\pluginterfaces\base\funknown.cpp",
            "/Febuild\soundsausage_vst3.dll", "/link", "ole32.lib", "user32.lib")
# A windowless helper: Qt starts it with pipes and no console may flash up.
Invoke-Cl @("native\wasapi_loopback.cpp", "/Febuild\soundsausage-loopback.exe",
            "/link", "ole32.lib", "user32.lib", "/SUBSYSTEM:WINDOWS", "/ENTRY:mainCRTStartup")
# The test gain plug-in for the self-test (never packaged: the spec skips vst3-test*).
Invoke-Cl @("/LD", "/Ithird_party\vst3", "tests\fixtures\vst3_gain.cpp", "third_party\vst3\pluginterfaces\base\funknown.cpp",
            "/Febuild\vst3-test-gain.vst3", "/link", "ole32.lib", "user32.lib")
Remove-Item build\soundsausage_*.lib, build\soundsausage_*.exp, build\vst3-test-gain.lib, build\vst3-test-gain.exp -ErrorAction SilentlyContinue
Write-Host "Native parts ready in build\"
if ($NativeOnly) { exit 0 }

# --- The program (separate environment, so only the pinned packages end up in it) ---
$Venv = Join-Path $Root "build\venv"
if (-not (Test-Path "$Venv\Scripts\python.exe")) { & $Python -m venv $Venv }
$Py = "$Venv\Scripts\python.exe"
& $Py -m pip install --disable-pip-version-check -q --only-binary=:all: --require-hashes -r packaging\windows\requirements.txt
if ($LASTEXITCODE) { throw "pip install failed" }
& $Py -I packaging\windows\make_ico.py src\soundsausage\assets\soundsausage.png build\soundsausage.ico
if ($LASTEXITCODE) { throw "icon failed" }

# version resource of SoundSausage.exe (Properties > Details in Explorer)
$Parts = ($Version.Split(".") + @("0", "0", "0"))[0..3] -join ", "
$VersionInfo = @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($Parts), prodvers=($Parts)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'SoundSausage'),
    StringStruct('FileDescription', 'SoundSausage'),
    StringStruct('FileVersion', '$Version'),
    StringStruct('InternalName', 'SoundSausage'),
    StringStruct('LegalCopyright', 'GNU GPL v3 or later'),
    StringStruct('OriginalFilename', 'SoundSausage.exe'),
    StringStruct('ProductName', 'SoundSausage'),
    StringStruct('ProductVersion', '$Version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
"@
[IO.File]::WriteAllText((Join-Path $Root "build\version_info.txt"), $VersionInfo)  # UTF-8 without BOM

if (Test-Path dist\SoundSausage) { Remove-Item -Recurse -Force dist\SoundSausage }
& $Py -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller packaging\windows\soundsausage.spec
if ($LASTEXITCODE) { throw "PyInstaller failed" }
Copy-Item LICENSE dist\SoundSausage\LICENSE.txt

$Zip = "dist\soundsausage-$Version-windows-x64.zip"
if (Test-Path $Zip) { Remove-Item $Zip }
Compress-Archive -Path dist\SoundSausage -DestinationPath $Zip
Write-Host $Zip

if (-not $NoInstaller) {
    $Iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
    if (-not $Iscc) {
        $Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
                  "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $Iscc) { throw "Inno Setup 6 (ISCC.exe) not found; install it or use -NoInstaller" }
    & $Iscc /Q "/DAppVersion=$Version" "/DAppFiles=$Root\dist\SoundSausage" "/DOutputDir=$Root\dist" packaging\windows\soundsausage.iss
    if ($LASTEXITCODE) { throw "Inno Setup failed" }
    Write-Host "dist\soundsausage-$Version-windows-x64-setup.exe"
}
