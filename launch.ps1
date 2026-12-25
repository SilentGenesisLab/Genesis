param(
    [int] $Port = 8765,
    [switch] $Restore,
    [switch] $Fresh,
    [switch] $Video,
    [switch] $Trace,
    [switch] $NoBrowser,
    [switch] $Paused,
    [switch] $Check,
    [switch] $CpuOnly
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$base = Join-Path $env:LOCALAPPDATA 'GenesisLab'
$venv = Join-Path $base 'python'
$env:NUMBA_CACHE_DIR = Join-Path $base 'jit'
$env:UV_SYSTEM_CERTS = 'true'
$env:UV_LINK_MODE = 'copy'
$python = Join-Path $venv 'Scripts\python.exe'
$url = "http://127.0.0.1:$Port"
if (!$Check) {
    $instance = $null
    try { $instance = Invoke-RestMethod -Uri "$url/api/health" -TimeoutSec 2 } catch {}
    if ($instance -and $instance.app -eq 'genesis') {
        Write-Host "Genesis is running at $url"
        if (!$NoBrowser) { Start-Process -FilePath $url }
        exit 0
    }
}
$bundle = Join-Path $PSScriptRoot '_runtime\python.exe'
$portable = Test-Path -LiteralPath $bundle
if ($portable) {
    $python = $bundle
    $CpuOnly = $true
}
$uv = Get-Command uv.exe -ErrorAction SilentlyContinue
if (!(Test-Path -LiteralPath $python)) {
    Write-Host 'Creating a private Python environment...'
    if ($uv) { & $uv.Source venv --python 3.12 $venv }
    elseif (Get-Command py.exe -ErrorAction SilentlyContinue) { & py.exe -3.12 -m venv $venv }
    else { throw 'Install uv or Python 3.12, then run Start.cmd again.' }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python 3.12 environment.' }
}
function Install-GenesisPackages([string] $file) {
    if ($uv) { & $uv.Source pip install --python $python -r $file }
    else { & $python -m pip install -r $file }
}
& $python -B -X utf8 -c "import importlib.metadata as m; from pathlib import Path; installed={d.name.lower():d.version for d in m.distributions()}; exit(any(installed.get(a)!=v for a,v in (s.split('==') for s in Path('requirements.txt').read_text().splitlines() if '==' in s)))"
if ($LASTEXITCODE -ne 0) {
    if ($portable) { throw 'Incomplete offline package. Extract the entire ZIP before starting.' }
    Install-GenesisPackages 'requirements.txt'
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
}
if (!$CpuOnly -and $env:CUDA_PATH -and (Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue)) {
    & $python -c "import importlib.util as m; exit(m.find_spec('cupy') is None)"
    if ($LASTEXITCODE -ne 0) {
        Install-GenesisPackages 'requirements-gpu.txt'
        if ($LASTEXITCODE -ne 0) { Write-Warning 'GPU package unavailable. Using CPU.' }
    }
}
if ($Check) {
    if ($CpuOnly) { $env:GENESIS_DEVICE = 'cpu' }
    & $python -B -X utf8 -c "import os; from genesis.server import Engine; w=Engine.demo(os.getenv('GENESIS_DEVICE')); w.run(8); print('Ready:', w.backend, w.n, 'organisms')"
    exit $LASTEXITCODE
}
$runArgs = @('-m','genesis','--port',"$Port")
if ($NoBrowser) { $runArgs += '--no-browser' }
if ($Paused) { $runArgs += '--paused' }
if ($Trace) { $runArgs += @('--video','trace') }
elseif ($Video) { $runArgs += '--video' }
elseif ($Restore -or !$Fresh) { $runArgs += '--restore' }
if ($CpuOnly) { $runArgs += @('--backend','cpu') }
Write-Host "Genesis | $url"
Write-Host 'First launch may take a few seconds to compile. Keep this terminal open.'
Write-Host 'Press Ctrl+C to save and exit.'
& $python -B -X utf8 @runArgs
exit $LASTEXITCODE
