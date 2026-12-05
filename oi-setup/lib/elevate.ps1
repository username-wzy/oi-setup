param([Parameter(Mandatory=$true)][string]$Plan)
$ErrorActionPreference='Stop'
$target=Join-Path $PSScriptRoot 'windows-admin.ps1'
$arguments=@('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$target+'"'),'-Plan',('"'+$Plan+'"'))
$process=Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $arguments -Wait -PassThru -WindowStyle Hidden
if($process.ExitCode -ne 0){throw "Administrative step failed ($($process.ExitCode))"}
