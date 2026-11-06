param([Parameter(Mandatory=$true)][string]$Plan)
$ErrorActionPreference='Stop'
$items=Get-Content -Raw -Encoding UTF8 -LiteralPath $Plan | ConvertFrom-Json
$desktop=[Environment]::GetFolderPath('Desktop')
$shell=New-Object -ComObject WScript.Shell
foreach($item in $items){
    $link=$shell.CreateShortcut((Join-Path $desktop ($item.name+'.lnk')))
    $link.TargetPath=$item.target
    $link.Arguments=$item.arguments
    $link.WorkingDirectory=$item.directory
    $link.Save()
}
