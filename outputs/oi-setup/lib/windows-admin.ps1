param([Parameter(Mandatory=$true)][string]$Plan)
$ErrorActionPreference='Stop'
$operation=Get-Content -Raw -Encoding UTF8 -LiteralPath $Plan | ConvertFrom-Json
$target=Join-Path $env:ProgramFiles 'OI-Setup\FlClash'
$helper=Join-Path $target 'FlClashHelperService.exe'
$service=Get-CimInstance Win32_Service -Filter "Name='FlClashHelperService'" -ErrorAction SilentlyContinue
if($service -and -not $service.PathName.StartsWith(('"'+$helper+'"'),[StringComparison]::OrdinalIgnoreCase) -and -not $service.PathName.StartsWith($helper,[StringComparison]::OrdinalIgnoreCase)){
    throw 'An existing FlClash helper belongs to another installation. It was not replaced.'
}
switch($operation.action){
 'flclash-install'{
    $source=[IO.Path]::GetFullPath([string]$operation.source)
    if(-not(Test-Path -LiteralPath (Join-Path $source 'FlClashHelperService.exe'))){throw 'Local helper binary missing'}
    if((Test-Path -LiteralPath $target) -and -not(Test-Path -LiteralPath (Join-Path $target '.oi-owned'))){throw 'Protected target is not owned by this setup'}
    if(-not(Test-Path -LiteralPath (Join-Path $target '.oi-owned'))){
       New-Item -ItemType Directory -Path $target -Force | Out-Null
       Get-ChildItem -LiteralPath $source -Force | Copy-Item -Destination $target -Recurse -Force
       Set-Content -LiteralPath (Join-Path $target '.oi-owned') -Value 'FlClash v0.9.1'
    }
    if(-not $service){
       & $helper install --owner-pid ([int]$operation.owner_pid)
       if($LASTEXITCODE -ne 0){throw 'FlClash helper installation failed'}
    }
    & sc.exe config FlClashHelperService start= demand | Out-Null
    if($LASTEXITCODE -ne 0){throw 'Could not set helper to manual startup'}
    Start-Service FlClashHelperService
 }
 'flclash-stop'{
    Get-Process -Name FlClash -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq (Join-Path $target 'FlClash.exe')} | Stop-Process
    if($service){Stop-Service FlClashHelperService -ErrorAction Stop}
 }
 default{throw 'Unknown administrative operation'}
}
