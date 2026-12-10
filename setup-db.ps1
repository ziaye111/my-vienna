param([int]$Port = 55436)
$ErrorActionPreference = 'Stop'
if ($Port -lt 1024 -or $Port -gt 65535) { throw 'Choose a local port from 1024 through 65535.' }
$root = Join-Path $env:LOCALAPPDATA 'MyViennaPg18'
$config = Join-Path $root 'app-db.json'
if (Test-Path -LiteralPath $config) { Write-Host 'My Vienna database is already configured.'; return }
if (Test-Path -LiteralPath $root) { throw 'The My Vienna data folder exists without a connection file. Inspect it before retrying; setup will not overwrite it.' }
$psqlCommand = Get-Command psql.exe -ErrorAction SilentlyContinue
if (-not $psqlCommand) { throw 'Install PostgreSQL 18 tools and put psql.exe on PATH before setup.' }
$psql = $psqlCommand.Source
$bin = Split-Path $psql
$initdb = Join-Path $bin 'initdb.exe'
$ctl = Join-Path $bin 'pg_ctl.exe'
$version = & $psql --version
if ($LASTEXITCODE -ne 0 -or $version -notmatch '\b18\.') { throw 'Use the PostgreSQL 18 client and server binaries.' }
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { throw "Local port $Port is already in use." }

[void](New-Item -ItemType Directory -Path $root)
$acl = Get-Acl -LiteralPath $root
$acl.SetAccessRuleProtection($true, $false)
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
$rule = [Security.AccessControl.FileSystemAccessRule]::new(
    $owner, 'FullControl','ContainerInherit,ObjectInherit','None','Allow'
)
$acl.SetAccessRule($rule)
Set-Acl -LiteralPath $root -AclObject $acl

function New-RandomPassword {
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    -join ($bytes | ForEach-Object {$_.ToString('x2')})
}
function Assert-Cmd([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step failed. The local data folder was not removed." }
}
$admin = New-RandomPassword
$app = New-RandomPassword
$data = Join-Path $root 'data'
$passwordFile = Join-Path $root 'init-password.txt'
try {
    Set-Content -Encoding ASCII -LiteralPath $passwordFile -Value $admin
    & $initdb -D $data -U myvienna_bootstrap --encoding=UTF8 --locale=C --auth=scram-sha-256 "--pwfile=$passwordFile" | Out-Null
    Assert-Cmd 'Database initialization'
} finally {
    if (Test-Path -LiteralPath $passwordFile) { Remove-Item -LiteralPath $passwordFile }
}
Add-Content -Encoding ASCII -LiteralPath (Join-Path $data 'postgresql.conf') -Value @"
listen_addresses = '127.0.0.1'
port = $Port
"@
# File-backed output prevents the background server inheriting the caller's pipe.
$arguments=@('start','-D',('"' + $data + '"'),'-l',('"' + (Join-Path $root 'postgres.log') + '"'),'-w','-t','25')
$started=Start-Process -FilePath $ctl -ArgumentList $arguments -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $root 'startup.log') -RedirectStandardError (Join-Path $root 'startup-error.log')
if (-not $started.WaitForExit(30000) -or $started.ExitCode -ne 0) { throw 'PostgreSQL startup failed. See startup-error.log in the local data folder.' }
$env:PGPASSWORD = $admin
try {
    @"
CREATE ROLE myvienna_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$app';
CREATE DATABASE myvienna;
REVOKE CONNECT ON DATABASE myvienna FROM PUBLIC;
GRANT CONNECT ON DATABASE myvienna TO myvienna_app;
\connect myvienna
GRANT USAGE, CREATE ON SCHEMA public TO myvienna_app;
"@ | & $psql -X -w -q -v ON_ERROR_STOP=1 -h 127.0.0.1 -p $Port -U myvienna_bootstrap -d postgres
    Assert-Cmd 'Creating the application role and database'
} finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}
@{psql=$psql;host='127.0.0.1';port=$Port;user='myvienna_app';dbname='myvienna';password=$app} |
    ConvertTo-Json -Compress | Set-Content -Encoding UTF8 -LiteralPath $config
# The bootstrap account is not used by the app. Keep its credentials private.
Set-Content -Encoding ASCII -LiteralPath (Join-Path $root 'bootstrap-password.txt') -Value $admin
Write-Host "My Vienna database is ready on 127.0.0.1:$Port."
