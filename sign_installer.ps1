param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][ValidatePattern('^[0-9A-Fa-f]{40}$')][string]$Thumbprint,
    [Parameter(Mandatory)][ValidatePattern('^[0-9A-Fa-f]{64}$')][string]$ExpectedHash,
    [ValidateSet('CurrentUser','LocalMachine')][string]$Store = 'CurrentUser'
)
$ErrorActionPreference = 'Stop'
$source = Get-Item -LiteralPath $Installer
if ($source.Name -notmatch '^Dex-Setup-\d+\.\d+\.\d+-x64\.exe$') {
    throw 'Expected a versioned Dex installer.'
}
$signTool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" |
    Sort-Object { [version]$_.Directory.Parent.Name } -Descending | Select-Object -First 1
if (!$signTool) { throw 'Install Windows SDK Signing Tools.' }
$cert = Get-ChildItem "Cert:\$Store\My" -CodeSigningCert |
    Where-Object { $_.Thumbprint -eq $Thumbprint -and $_.HasPrivateKey }
if (!$cert -or $cert.Subject -eq $cert.Issuer -or !$cert.Verify()) {
    throw 'A valid trusted code-signing certificate with access to its private key is required.'
}
$directory = Join-Path $PSScriptRoot ('build\signed\' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $directory | Out-Null
$copy = Copy-Item -LiteralPath $source.FullName -Destination $directory -PassThru
if ((Get-FileHash -LiteralPath $copy.FullName).Hash -ne $ExpectedHash) {
    throw 'The installer does not match the expected SHA-256 digest.'
}
$options = @('/sha1', $Thumbprint, '/fd', 'SHA256', '/tr', 'http://timestamp.digicert.com', '/td', 'SHA256')
if ($Store -eq 'LocalMachine') { $options += '/sm' }
& $signTool.FullName sign @options $copy.FullName
if ($LASTEXITCODE) { throw 'Signing or timestamping failed.' }
& $signTool.FullName verify /pa /all /tw $copy.FullName
if ($LASTEXITCODE) { throw 'Authenticode verification failed.' }
$result = Get-AuthenticodeSignature -LiteralPath $copy.FullName
if ($result.Status -ne 'Valid' -or !$result.TimeStamperCertificate -or $result.SignerCertificate.Thumbprint -ne $Thumbprint) {
    throw 'The signature, timestamp or publisher could not be verified.'
}
$hash = (Get-FileHash -LiteralPath $copy.FullName).Hash.ToLowerInvariant()
"$hash  $($copy.Name)" | Set-Content -LiteralPath (Join-Path $directory 'SHA256SUMS.txt') -Encoding ascii
$copy.FullName
