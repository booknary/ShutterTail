param([ValidateSet('onefile', 'portable', 'both')][string]$Mode = 'both', [string]$OutputDirectory = 'dist')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root
$destination = [IO.Path]::GetFullPath((Join-Path $root $OutputDirectory))
$conda = (Get-Command conda.exe -ErrorAction Stop).Source
$cpu = Join-Path $root 'vendor\python_deps'
$web = Join-Path $root 'vendor\webview_deps'
$numpy = Join-Path $root 'vendor\numpy_runtime'
$model = Join-Path $root 'models\yolox_s.onnx'
$exiftool = Join-Path $root 'vendor\exiftool\ExifTool.exe'
$exiftoolFiles = Join-Path $root 'vendor\exiftool\exiftool_files'
foreach ($path in @($conda, $model, $exiftool, $exiftoolFiles, "$cpu\onnxruntime", "$numpy\numpy", "$web\webview", "$web\pythonnet", "$root\web_ui\app.js")) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing build input: $path" }
}
if ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash.ToLowerInvariant() -ne 'c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063') {
    throw 'YOLOX-S model hash mismatch.'
}
$oldPythonPath = $env:PYTHONPATH
$oldBuildMode = $env:SHUTTERTRAIL_BUILD_MODE
$modes = if ($Mode -eq 'both') { @('portable', 'onefile') } else { @($Mode) }
foreach ($kind in $modes) {
    $target = Join-Path $destination $(if ($kind -eq 'portable') { 'ShutterTailPortable\ShutterTailPortable.exe' } else { 'ShutterTail.exe' })
    if (Test-Path -LiteralPath $target) {
        $running = Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($target)) -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $target }
        if ($running) { throw "Release is in use or not writable: $target. Close it or choose -OutputDirectory for a separate build." }
        try { $handle = [IO.File]::Open($target, 'Open', 'ReadWrite', 'None'); $handle.Dispose() }
        catch { throw "Release is in use or not writable: $target. Close it or choose -OutputDirectory for a separate build." }
    }
}
try {
    $env:PYTHONPATH = "$numpy;$web;$cpu"
    $env:SHUTTERTRAIL_BUILD_MODE = $Mode
    foreach ($kind in $modes) {
        $name = if ($kind -eq 'portable') { 'ShutterTailPortable' } else { 'ShutterTail' }
        $previous = Join-Path $destination $(if ($kind -eq 'portable') { $name } else { "$name.exe" })
        if (Test-Path -LiteralPath $previous) {
            $backup = Join-Path $destination ("${name}_backup_" + (Get-Date -Format 'yyyyMMdd_HHmmss_fff') + $(if ($kind -eq 'onefile') { '.exe' } else { '' }))
            Copy-Item -LiteralPath $previous -Destination $backup -Recurse
        }
    }
    & $conda run --no-capture-output -n python_learn python -m PyInstaller --noconfirm --clean `
        --distpath $destination --workpath "$root\build\details_portable" "$root\desktop.spec"
    if ($LASTEXITCODE -ne 0) { throw "Desktop build failed with exit code $LASTEXITCODE" }
    if ($Mode -ne 'onefile') {
        Copy-Item -LiteralPath "$root\PORTABLE.md" -Destination "$destination\ShutterTailPortable\使用说明.md"
    }
    Write-Output "Built $Mode in $destination"
} finally {
    $env:PYTHONPATH = $oldPythonPath
    $env:SHUTTERTRAIL_BUILD_MODE = $oldBuildMode
}
