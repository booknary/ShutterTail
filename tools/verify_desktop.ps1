param([ValidateSet('onefile', 'portable', 'both')][string]$Mode = 'both', [string]$ReleaseDirectory = 'dist',
      [switch]$DownloadModel, [string]$TrackFile = 'tests/fixtures/recording.gpx')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$release = [IO.Path]::GetFullPath((Join-Path $root $ReleaseDirectory))
$photos = Join-Path $root 'tests\fixtures\photos'
if (-not (Test-Path -LiteralPath $photos)) { throw 'Missing retained test fixture: tests/fixtures/photos' }
$gpx = [IO.Path]::GetFullPath($TrackFile, $root)
if (-not (Test-Path -LiteralPath $gpx -PathType Leaf)) { throw "Missing GPX fixture: $gpx. Supply -TrackFile." }
$output = Join-Path $root ('build\details-release_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $output | Out-Null
$modes = if ($Mode -eq 'both') { @('onefile', 'portable') } else { @($Mode) }
foreach ($kind in $modes) {
    $exe = Join-Path $release $(if ($kind -eq 'onefile') { 'ShutterTail.exe' } else { 'ShutterTailPortable\ShutterTailPortable.exe' })
    if (-not (Test-Path -LiteralPath $exe)) { throw "Missing release: $exe" }
    $folder = Join-Path $output $kind
    New-Item -ItemType Directory -Path $folder | Out-Null
    $report = Join-Path $folder 'report.json'
    $info = [Diagnostics.ProcessStartInfo]::new($exe)
    $info.Environment['LOCALAPPDATA'] = $folder
    if (-not $DownloadModel) {
        $models = Join-Path $folder 'ShutterTail\models'
        New-Item -ItemType Directory -Path $models | Out-Null
        Copy-Item -LiteralPath "$root\models\yolox_s.onnx" -Destination $models
    }
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
    $info.WorkingDirectory = [IO.Path]::GetTempPath()
    $verifyMode = if ($DownloadModel) { '--verify-modern-download' } else { '--verify-modern' }
    foreach ($arg in @($verifyMode, $photos, $gpx, $report)) { $info.ArgumentList.Add($arg) }
    $info.Environment['PATH'] = (($env:PATH -split ';' | Where-Object { $_ -notmatch '(?i)conda|python|ShutterTrail' }) -join ';')
    foreach ($name in @('PYTHONPATH', 'PYTHONHOME', 'CONDA_PREFIX', 'CONDA_DEFAULT_ENV')) { $null = $info.Environment.Remove($name) }
    $process = [Diagnostics.Process]::Start($info)
    $process.WaitForExit()
    if ($process.ExitCode -ne 0) { throw "$kind verification exited with $($process.ExitCode); inspect $report" }
    $result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
    if (-not $result.passed -or -not $result.frozen) { throw "$kind verification failed: $report" }
    Write-Output "$kind passed: $report"
}
Write-Output $output
