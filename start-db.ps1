$ErrorActionPreference='Stop'
$root=Join-Path $env:LOCALAPPDATA 'MyViennaPg18'
if (-not (Test-Path -LiteralPath (Join-Path $root 'app-db.json'))) { & (Join-Path $PSScriptRoot 'setup-db.ps1') }
$config=Get-Content -Raw -LiteralPath (Join-Path $root 'app-db.json') | ConvertFrom-Json
$ctl=Join-Path (Split-Path $config.psql) 'pg_ctl.exe'
$data=Join-Path $root 'data'
& $ctl status -D $data *> $null
if($LASTEXITCODE -ne 0){
  & $ctl start -D $data -l (Join-Path $root 'postgres.log') -w -t 25
  exit $LASTEXITCODE
}
exit 0
