$ErrorActionPreference='Stop'
$root=Join-Path $env:LOCALAPPDATA 'MyViennaPg18'
$file=Join-Path $root 'google-places.dpapi'
if(!(Test-Path -LiteralPath (Join-Path $root 'app-db.json'))){throw 'Run the My Vienna database setup first.'}
Write-Host 'Enter a Google Maps Demo Key or a Places API key restricted to Places API (New). Never paste your key into chat.' -ForegroundColor Cyan
$secret=Read-Host 'Key' -AsSecureString
if($secret.Length -lt 20 -or $secret.Length -gt 200){throw 'No key was saved. Check its length and try again.'}
ConvertFrom-SecureString $secret | Set-Content -LiteralPath $file -Encoding ascii
Write-Host 'Key saved for this Windows account. Restart My Vienna to load the key.' -ForegroundColor Green
