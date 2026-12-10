$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$root=Join-Path $env:LOCALAPPDATA 'MyViennaPg18'
$file=Join-Path $root 'google-places.dpapi'
if(Test-Path -LiteralPath $file){
  $secure=(Get-Content -Raw -LiteralPath $file).Trim() | ConvertTo-SecureString
  $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try { $env:MYVIENNA_PLACES_KEY=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
try {
  python app.py
  $result=$LASTEXITCODE
} finally {
  Remove-Item Env:MYVIENNA_PLACES_KEY -ErrorAction SilentlyContinue
}
exit $result
