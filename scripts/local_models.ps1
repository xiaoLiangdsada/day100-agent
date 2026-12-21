param(
 [ValidateSet("start","stop","status")][string]$Action="start",
 [ValidateSet("qwen","deepseek","embedding","all")][string]$Model="all",
 [switch]$Cpu
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../.local/ai')).Path
$binary=Join-Path $root 'bin/llama-server.exe'
$env:LLAMA_CACHE=Join-Path $root 'cache'
$env:CUDA_CACHE_PATH=Join-Path $root 'cuda'
$env:TMP=$root
$env:TEMP=$root
$targets=@(
 @('qwen','qwen3-4b-instruct',18761,12288),
 @('deepseek','deepseek-r1-1.5b',18762,4096),
 @('embedding','qwen3-embedding',18763,2048)
)
foreach ($record in $targets){
 $name,$aliasName,$port,$ctx=$record
 if ($Model -ne "all" -and $Model -ne $name){continue}
 $file=Join-Path $root "$aliasName.gguf"
 $log=Join-Path $root "$name.stderr.log"
 $stamp=Join-Path $root "$name.pid"
 $proc=$null
 if(Test-Path -LiteralPath $stamp){
  $proc=Get-Process -Id ([int](Get-Content -LiteralPath $stamp -First 1)) -ErrorAction SilentlyContinue
  if ($proc -and $proc.Path -ne $binary){$proc=$null}
 }
 if($Action -eq 'stop'){
  if($proc){Stop-Process -Id $proc.Id}
  continue
 }
 if(!$proc -and $Action -eq 'start'){
  if(!(Test-Path -LiteralPath $file)){Write-Warning "Missing $aliasName.gguf";continue}
  $layers=if($name -eq 'qwen' -and !$Cpu){'70'}else{'0'}
  $params=@('-m',"$aliasName.gguf",'-a',$aliasName,'--host','127.0.0.1','--port',"$port",'-ngl',$layers,'--ctx-size',"$ctx",'-np','1','--threads','6','--no-webui','--cache-ram','0','--log-disable')
  if($name -eq 'embedding'){$params+=@('--embedding','--pooling','last','-ub','2048','-b','2048')}
  elseif($name -eq 'qwen'){$params+=@('--jinja','-fa','off','-ub','128')}
  else{$params+=@('--jinja','--reasoning','off')}
  $proc=Start-Process -FilePath $binary -WorkingDirectory $root -ArgumentList $params -WindowStyle Hidden -RedirectStandardOutput (Join-Path $root "$name.stdout.log") -RedirectStandardError $log -PassThru
  Set-Content -LiteralPath $stamp -Value $proc.Id -Encoding ascii
 }
 $status=if($proc){"starting"}else{"stopped"}
 if($proc){try{$status=(Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 2).status}catch{$status="starting or unavailable"}}
 Write-Output "$aliasName 127.0.0.1:$port $status"
}
