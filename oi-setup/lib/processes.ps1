param([Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9_.-]+$')][string]$Name)
$ErrorActionPreference='Stop'
$items=@(Get-CimInstance Win32_Process -Filter ("Name='"+$Name+"'") | ForEach-Object {
 @{path=$_.ExecutablePath;command=$_.CommandLine}
})
ConvertTo-Json -InputObject $items -Compress
