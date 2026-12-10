$ErrorActionPreference='Stop'
$root=Join-Path $env:LOCALAPPDATA 'MyViennaPg18'
$c=Get-Content -Raw -LiteralPath (Join-Path $root 'app-db.json') | ConvertFrom-Json
$env:PGPASSWORD=$c.password
$env:PGOPTIONS='-c default_transaction_read_only=on'
try {
  Write-Host "My Vienna - real PostgreSQL search history (read-only)" -ForegroundColor Cyan
  & $c.psql -X -w -v ON_ERROR_STOP=1 -P 'pager=off' -h $c.host -p $c.port -U $c.user -d $c.dbname -f (Join-Path $PSScriptRoot 'search-history.sql')
  if($LASTEXITCODE -ne 0){throw 'The database view could not be loaded.'}
} finally {
  Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
  Remove-Item Env:PGOPTIONS -ErrorAction SilentlyContinue
}
