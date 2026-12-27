# Builds StudioPatchesManager.exe and, with -Studio, Question Studio with patch support.
#   powershell -ExecutionPolicy Bypass -File build.ps1 [-Studio <repo>\studio] [-QtPrefix <Qt 6 msvc2022_64>] [-SkipTests]
# <repo> is a v0.3.32-1 source tree that studio-patch\apply.py was run on.
# Output: build\manager\StudioPatchesManager.exe, build\studio\BuzzQuestionStudio.exe. package.py makes the package.
param([string]$Studio, [switch]$SkipManager, [switch]$SkipTests, [int]$Jobs = [Math]::Max(2, [Environment]::ProcessorCount - 4),
      [string]$QtPrefix = $(if ($env:QT_ROOT_DIR) { $env:QT_ROOT_DIR } else { Join-Path $PSScriptRoot '..\_build_tools\qt\6.8.3\msvc2022_64' }))
$ErrorActionPreference = 'Stop'
$QtPrefix = (Resolve-Path -LiteralPath $QtPrefix).Path
$vsRoot = & 'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe' -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
& (Join-Path $vsRoot 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$vsCmake = Join-Path $vsRoot 'Common7/IDE/CommonExtensions/Microsoft/CMake'
$cmake = Join-Path $vsCmake 'CMake/bin/cmake.exe'
$ninja = Join-Path $vsCmake 'Ninja/ninja.exe'
function Invoke-Build([string]$source, [string]$build) {
    & $cmake -S $source -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_PREFIX_PATH=$QtPrefix" "-DCMAKE_MAKE_PROGRAM=$ninja"
    if ($LASTEXITCODE) { throw 'Configure failed.' }
    & $cmake --build $build --parallel $Jobs
    if ($LASTEXITCODE) { throw 'Build failed.' }
}
if (-not $SkipManager) { Invoke-Build (Join-Path $PSScriptRoot 'src') (Join-Path $PSScriptRoot 'build/manager') }
if ($Studio) {
    $build = Join-Path $PSScriptRoot 'build/studio'
    Invoke-Build $Studio $build
    if (-not $SkipTests) {
        $env:PATH = (Join-Path $QtPrefix 'bin') + ';' + $env:PATH
        Push-Location $build
        & (Join-Path $vsCmake 'CMake/bin/ctest.exe') --output-on-failure -j $Jobs
        $rc = $LASTEXITCODE
        Pop-Location
        if ($rc) { throw 'Studio tests failed.' }
    }
}
