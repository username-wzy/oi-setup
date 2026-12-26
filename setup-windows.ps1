param(
 [ValidateSet('install','resume','check','configure','login','browser-open','code-open','proxy-start','proxy-stop','proxy-status','refresh','menu','prepare')]
 [string]$Action='install',
 [string]$Config='',
 [string]$Steps='',
 [ValidateSet('windows')][string]$Platform='windows',
 [switch]$Repair,
 [switch]$VSCodeOnly
)
$ErrorActionPreference='Stop'
$bundle=$PSScriptRoot
$manifest=Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $bundle 'resources.lock.json') | ConvertFrom-Json
$entry=$manifest.resources.python_windows
$archive=if($entry){Join-Path $bundle $entry.path}else{$null}
$python=$null
if($archive -and (Test-Path -LiteralPath $archive)){
 if((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.sha256){throw 'Local Python runtime checksum mismatch.'}
 $runtime=Join-Path $bundle '.runtime\python'
 $marker=Join-Path $runtime '.oi-python-ready'
 $python=Join-Path $runtime 'python.exe'
 $ready=(Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $marker) -and ((Get-Content -Raw -LiteralPath $marker).Trim() -eq $entry.sha256)
 if(-not $ready){
  if(Test-Path -LiteralPath $runtime){
   $resolved=[IO.Path]::GetFullPath($runtime)
   $expected=[IO.Path]::GetFullPath((Join-Path $bundle '.runtime'))+[IO.Path]::DirectorySeparatorChar
   if(-not $resolved.StartsWith($expected,[StringComparison]::OrdinalIgnoreCase)){throw 'Unexpected private runtime directory'}
   Remove-Item -LiteralPath $runtime -Recurse -Force
  }
  New-Item -ItemType Directory -Path $runtime -Force | Out-Null
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  [IO.Compression.ZipFile]::ExtractToDirectory($archive,$runtime)
  Set-Content -LiteralPath $marker -Value $entry.sha256 -Encoding ASCII
 }
}
if(-not $python){
 # Lightweight scripts bundle has no private runtime; use system Python 3 for prepare/check.
 $launcher=Get-Command py -ErrorAction SilentlyContinue
 if($launcher){
  try{$python=([string](& $launcher.Source '-3' '-c' 'import sys;print(sys.executable)')).Trim()}catch{$python=$null}
 }
 if(-not $python -or -not(Test-Path -LiteralPath $python)){
  $system=Get-Command python -ErrorAction SilentlyContinue
  $python=if($system){$system.Source}else{$null}
 }
 if(-not $python){throw 'No private Python runtime and no system Python 3.8+ found. Use the full offline bundle or install Python.'}
}
if(-not $Config){$Config=Join-Path $bundle 'config.json'}
$arguments=@((Join-Path $bundle 'setup.py'),$Action,'--config',$Config)
if($Steps){$arguments+=@('--steps',$Steps)}
if($Action -eq 'prepare'){
 $arguments=@((Join-Path $bundle 'prepare.py'),'--platform',$Platform)
 if($Repair){$arguments+='--repair'}
 if($VSCodeOnly){$arguments+='--vscode-only'}
}
$env:PYTHONIOENCODING='utf-8'
[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding($false)
& $python @arguments
exit $LASTEXITCODE
