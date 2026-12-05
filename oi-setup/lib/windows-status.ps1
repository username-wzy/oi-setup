$ErrorActionPreference='Stop'
$adapter=Get-NetAdapter -Name 'FlClash' -ErrorAction SilentlyContinue
$routes=@()
if($adapter){$routes=@(Get-NetRoute -InterfaceIndex $adapter.ifIndex -ErrorAction SilentlyContinue)}
@{tun_up=($null -ne $adapter -and $adapter.Status -eq 'Up');routes=$routes.Count} | ConvertTo-Json -Compress
