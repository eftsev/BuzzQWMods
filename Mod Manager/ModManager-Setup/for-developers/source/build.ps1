# Builds BuzzModManager.exe and the installable package in dist\.
#   powershell -ExecutionPolicy Bypass -File build.ps1 [-QtPrefix <Qt 6 msvc2022_64 folder>]
param([string]$QtPrefix = $(if ($env:QT_ROOT_DIR) { $env:QT_ROOT_DIR } else { Join-Path $PSScriptRoot '..\_build_tools\qt\6.8.3\msvc2022_64' }))
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$QtPrefix = (Resolve-Path -LiteralPath $QtPrefix).Path
$vswhere = 'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'
$vsRoot = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
    & (Join-Path $vsRoot 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
}
$vsCmake = Join-Path $vsRoot 'Common7/IDE/CommonExtensions/Microsoft/CMake'
$cmake = if (Get-Command cmake -ErrorAction SilentlyContinue) { 'cmake' } else { Join-Path $vsCmake 'CMake/bin/cmake.exe' }
$ninja = Join-Path $vsCmake 'Ninja/ninja.exe'
$build = Join-Path $here 'build'
& $cmake -S (Join-Path $here 'src') -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_PREFIX_PATH=$QtPrefix" "-DCMAKE_MAKE_PROGRAM=$ninja"
if ($LASTEXITCODE) { throw 'Configure failed.' }
& $cmake --build $build
if ($LASTEXITCODE) { throw 'Build failed.' }

# Deliverables (E:\Buzz Projects\Deliverables):
#   Mod Manager\                  copy its contents into a BuzzPrepare folder, run Install-ModManager.bat
#   Character Roster Expansion\   copy this folder into BuzzPrepare\addons\
$out = Join-Path $here '..\Deliverables'
$mm = Join-Path $out 'Mod Manager'
$setup = Join-Path $mm 'ModManager-Setup'
if (Test-Path -LiteralPath $mm) { Remove-Item -LiteralPath $mm -Recurse -Force }
New-Item -ItemType Directory -Force $setup | Out-Null
Copy-Item (Join-Path $here 'installer/Install-ModManager.bat'), (Join-Path $here 'installer/Uninstall-ModManager.bat') $mm
Copy-Item (Join-Path $build 'BuzzModManager.exe') $setup
Copy-Item (Join-Path $here 'installer/README.txt') $setup
# Question Studio with the menu entry, one per known original Studio (folder = SHA-256 of the original).
foreach ($v in Get-ChildItem (Join-Path $here 'studio-builds') -Directory) {
    $dst = Join-Path $setup "studio/$($v.Name)"
    New-Item -ItemType Directory -Force $dst | Out-Null
    Copy-Item (Join-Path $v.FullName 'BuzzQuestionStudio.exe') $dst
}
$dev = Join-Path $setup 'for-developers'
New-Item -ItemType Directory -Force $dev | Out-Null
Copy-Item -Recurse (Join-Path $here 'docs'), (Join-Path $here 'studio-patch'), (Join-Path $here 'tools') $dev
Get-ChildItem -Recurse -Filter __pycache__ $dev | Remove-Item -Recurse -Force
New-Item -ItemType Directory -Force (Join-Path $dev 'source') | Out-Null
Copy-Item (Join-Path $here 'src/*') (Join-Path $dev 'source')
Copy-Item (Join-Path $here 'build.ps1') (Join-Path $dev 'source')
$mod = Join-Path $here 'mods-dist/Character Roster Expansion'
$modOut = Join-Path $out 'Character Roster Expansion'
if (Test-Path -LiteralPath $modOut) { Remove-Item -LiteralPath $modOut -Recurse -Force }
New-Item -ItemType Directory -Force $modOut | Out-Null
foreach ($f in 'mod.json', 'recipe.bmm', 'README.txt') { Copy-Item (Join-Path $mod $f) $modOut }
# Mods without a recipe ship their whole folder (mod.json, lua\, README.txt, CHANGELOG.md).
foreach ($name in 'Studio Cleanup', 'Multiple Categories + No Repeats', 'Refined Media + Import-Export', 'HostVoice + Training (by HandyLemons)', 'RoundFix', '8-Player Rounds') {
    $src = Join-Path $here "mods-dist/$name"
    $dst = Join-Path $out $name
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }
    Copy-Item -Recurse -LiteralPath $src -Destination $dst
}
Copy-Item (Join-Path $here 'installer/DELIVERABLES-README.txt') (Join-Path $out 'README.txt')
Write-Host "Deliverables in $((Resolve-Path $out).Path)"
