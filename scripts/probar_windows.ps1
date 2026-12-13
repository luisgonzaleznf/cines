# Ejecutar únicamente en un directorio de prueba. Los binarios y los datos quedan aislados.
param([Parameter(Mandatory)][string]$Revision, [Parameter(Mandatory)][string]$Arquitectura)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$env:PYTHONUTF8 = '1'
$repo = (Resolve-Path "$PSScriptRoot\..").Path
$work = Join-Path ([System.IO.Path]::GetTempPath()) "CINES pruebas $([guid]::NewGuid())"
$env:UV_TOOL_DIR = Join-Path $work 'tools'
$env:UV_TOOL_BIN_DIR = Join-Path $work 'bin'
$env:CINES_HOME = Join-Path $work 'Perfil Béjar'
$env:PATH = "$env:UV_TOOL_BIN_DIR;$env:PATH"
New-Item $work -ItemType Directory | Out-Null
$git = ([System.Uri]::new($repo)).AbsoluteUri
# Resolver la URL de instalación con el checkout de la CI sin enviar credenciales.
# El separador de unidad de Windows en git+file:///D:/...@SHA es ambiguo para uv.
$env:GIT_CONFIG_COUNT = '1'
$env:GIT_CONFIG_KEY_0 = "url.$git.insteadOf"
$env:GIT_CONFIG_VALUE_0 = 'https://github.com/mugar123/cines'
Push-Location $work
try {
    uv tool install --python 3.14 "git+https://github.com/mugar123/cines@$Revision"
    $exe = (Get-Command cines.exe).Source
    if ($exe -ne (Join-Path $env:UV_TOOL_BIN_DIR 'cines.exe')) { throw 'Lanzador inesperado' }
    $python = Join-Path $env:UV_TOOL_DIR 'cines\Scripts\python.exe'
    & $python -c "import struct,sys; print(sys.version, sys.platform); assert struct.calcsize('P')==8"
    & $python -c "import sysconfig; assert sysconfig.get_platform().lower()=='$Arquitectura', sysconfig.get_platform()"
    & $python -c "from cines.geografia import resolve; assert resolve('Bejar')['ine']=='37046'"
    cines --version
    cines config set ciudad 'Béjar'
    cines catalogo listar
    $plan = cines search Madrid 'La última órbita' --demo --format IMAX --ida 15 --vuelta 20 | ConvertFrom-Json
    if ($plan.sesiones[0].regreso_estimado -notmatch 'T22:53:') { throw 'Hora de regreso incorrecta' }
    cines watch Madrid --once --demo
    & $python "$repo\scripts\test_mcp.py"
    uv tool upgrade cines
    if ((cines config ver | ConvertFrom-Json).ciudad -ne 'Béjar') { throw 'Perfil dañado al actualizar' }
    uv tool uninstall cines
    if (Test-Path $exe) { throw 'Quedó un ejecutable tras desinstalar' }
    if (-not (Test-Path "$env:CINES_HOME\config.json")) { throw 'Se ha eliminado el perfil' }
} finally {
    Pop-Location
}
