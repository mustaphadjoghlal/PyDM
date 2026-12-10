# اختبار التجمّد على ويندوز: يشغّل PyDM، يطلق عشرات الإشعارات ونوافذ معلومات الملف وطلبات "التفاصيل"،
# ويتحقق كل ربع ثانية من أن نافذة البرنامج الرئيسية تستجيب (مثل "لا يستجيب" في مدير المهام).
param([string]$Exe = "", [int]$Rounds = 25)
$ErrorActionPreference = "Continue"
Add-Type @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public class HW {
  delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsHungAppWindow(IntPtr h);
  [DllImport("user32.dll")] static extern IntPtr SendMessageTimeoutW(IntPtr h, uint m, IntPtr w, IntPtr l, uint f, uint t, out IntPtr r);
  [DllImport("user32.dll", EntryPoint="GetWindowLongPtrW")] static extern IntPtr GetWindowLongPtr(IntPtr h, int i);
  public static List<string> Titles() {
    var r = new List<string>();
    EnumWindows((h, l) => { if (IsWindowVisible(h)) { var sb = new StringBuilder(256); GetWindowTextW(h, sb, 256);
      if (sb.ToString().StartsWith("PyDM")) r.Add(sb.ToString() + "|topmost=" + ((GetWindowLongPtr(h, -20).ToInt64() & 8) != 0)); } return true; }, IntPtr.Zero);
    return r; }
  public static IntPtr Find(string title) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => { var sb = new StringBuilder(256); GetWindowTextW(h, sb, 256); if (sb.ToString() == title && IsWindowVisible(h)) { found = h; return false; } return true; }, IntPtr.Zero);
    return found; }
  public static bool Responds(IntPtr h, uint ms) { IntPtr r; return SendMessageTimeoutW(h, 0, IntPtr.Zero, IntPtr.Zero, 2, ms, out r) != IntPtr.Zero; }
}
"@
$cfgDir = "$env:USERPROFILE\.pydm"
New-Item -ItemType Directory -Force $cfgDir | Out-Null
Remove-Item "$cfgDir\downloads.json","$cfgDir\error.log" -ErrorAction SilentlyContinue
function Set-Ask($v) { "{""ask"": $v, ""folder"": ""$($env:RUNNER_TEMP -replace '\\','\\')\\dl""}" | Set-Content "$cfgDir\config.json" -Encoding utf8NoBOM }
function Start-App {
  if ($Exe) { $p = Start-Process $Exe -PassThru } else { $p = Start-Process python -ArgumentList 'pydm.py' -PassThru }
  for ($i = 0; $i -lt 40; $i++) { Start-Sleep 1; try { if ((Invoke-WebRequest http://127.0.0.1:9614/ping -UseBasicParsing -TimeoutSec 2).Content -match '"ui": true') { return $p } } catch {} }
  throw "app did not start"
}
function Send($url) {
  try { Invoke-WebRequest http://127.0.0.1:9614/add -Method Post -ContentType 'application/json' -Headers @{Origin='chrome-extension://ci'} -Body ("{""url"":""$url""}") -UseBasicParsing -TimeoutSec 3 | Out-Null } catch { Write-Host "send failed: $($_.Exception.Message)" }
}
$script:hangs = 0; $script:checks = 0; $script:toastTop = $false
function Check-Main($phase) {
  $h = [HW]::Find("PyDM")
  if ($h -eq [IntPtr]::Zero) { Write-Host "[$phase] main window not found"; $script:hangs++; return }
  $script:checks++
  if (-not $script:toastTop) { $script:toastTop = [bool]([HW]::Titles() | Where-Object { $_ -eq 'PyDM-Toast|topmost=True' }) }
  $ok = [HW]::Responds($h, 3000)
  if (-not $ok -or [HW]::IsHungAppWindow($h)) { $script:hangs++; Write-Host "[$phase] MAIN WINDOW NOT RESPONDING" }
}
function Stress($phase, $count) {
  for ($i = 0; $i -lt $count; $i++) {
    Send "http://127.0.0.1:9614/ping?n=$phase$i"
    if ($i % 3 -eq 1) { Start-Job { try { Invoke-WebRequest http://127.0.0.1:9614/show -UseBasicParsing -TimeoutSec 5 | Out-Null } catch {} } | Out-Null }   # مثل زر "التفاصيل"
    for ($k = 0; $k -lt 2; $k++) { Start-Sleep -Milliseconds 150; Check-Main $phase }
  }
  for ($k = 0; $k -lt 30; $k++) { Start-Sleep -Milliseconds 250; Check-Main "$phase-after" }
}

Set-Ask "false"
$p = Start-App
Stress "toasts" $Rounds
Write-Host "visible PyDM windows: $([HW]::Titles() -join '; ')"
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Get-Process PyDM -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep 2

Set-Ask "true"
$p = Start-App
Stress "dialogs" 6
Write-Host "visible PyDM windows: $([HW]::Titles() -join '; ')"
$dialogs = ([HW]::Titles() | Where-Object { $_ -like 'PyDM - *|topmost=True' }).Count
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Get-Process PyDM -ErrorAction SilentlyContinue | Stop-Process -Force
Get-Process python -ErrorAction SilentlyContinue | Stop-Process -Force

foreach ($f in 'startup.log','error.log') { if (Test-Path "$cfgDir\$f") { Write-Host "===== $f"; Get-Content "$cfgDir\$f" | Select-Object -Last 40 } }
Write-Host "RESULT checks=$($script:checks) hangs=$($script:hangs) dialogs_on_top=$dialogs toast_on_top=$($script:toastTop)"
if ($script:hangs -gt 0) { throw "main window stopped responding $($script:hangs) times" }
if ($dialogs -lt 1) { throw "no file-info dialog appeared on top" }
if (-not $script:toastTop) { throw "the notification never appeared on top" }
