# harvestwright: alla-windows-use https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/windows_use_autonomous_agent tier A 2026-12-03
# A WPF window with named controls for the `elements` live test (Tk in target_app.py exposes
# no UI Automation names; WPF has a native UIA provider, like the apps agents actually drive).
# Usage: powershell -NoProfile -STA -File target_wpf.ps1 STATE.json
# Writes {"ready": true, "controls": {name: [x, y, w, h]}, "clicked": [names]}, boxes in
# physical screen pixels from WPF's own layout; closes itself after 30 s.
param([string]$StatePath)
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
$w = New-Object Windows.Window
$w.Title = 'deskwright-wpf'; $w.Left = 160; $w.Top = 160; $w.Width = 420; $w.Height = 260; $w.Topmost = $true
$p = New-Object Windows.Controls.Canvas; $w.Content = $p
$ctl = @()
function Put($c, $x, $y, $cw, $ch) { [Windows.Controls.Canvas]::SetLeft($c, $x); [Windows.Controls.Canvas]::SetTop($c, $y)
  $c.Width = $cw; $c.Height = $ch; [void]$p.Children.Add($c); $script:ctl += $c }
$clicked = New-Object System.Collections.ArrayList
foreach ($s in @(@('Apply', 20), @('Cancel', 140), @('Reset', 260))) {
  $b = New-Object Windows.Controls.Button; $b.Content = $s[0]; Put $b $s[1] 20 100 32
  $b.Add_Click({ param($src) [void]$clicked.Add([string]$src.Content); & $save })
}
$c = New-Object Windows.Controls.CheckBox; $c.Content = 'Remember me'; Put $c 20 70 160 24
$t = New-Object Windows.Controls.TextBox; [Windows.Automation.AutomationProperties]::SetName($t, 'Query'); Put $t 20 110 340 26
$d = New-Object Windows.Controls.Button; $d.Content = 'Disabled'; $d.IsEnabled = $false; Put $d 20 150 100 32
$save = {
  $m = @{}
  foreach ($x in $ctl) {
    $k = [Windows.Automation.AutomationProperties]::GetName($x); if (-not $k) { $k = [string]$x.Content }
    $a = $x.PointToScreen((New-Object Windows.Point 0, 0))
    $b = $x.PointToScreen((New-Object Windows.Point $x.ActualWidth, $x.ActualHeight))
    $m[$k] = @([int]$a.X, [int]$a.Y, [int]($b.X - $a.X), [int]($b.Y - $a.Y))
  }
  @{ ready = $true; controls = $m; clicked = @($clicked) } | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 $StatePath
}
$w.Add_ContentRendered({ & $save })
$timer = New-Object Windows.Threading.DispatcherTimer; $timer.Interval = [TimeSpan]::FromSeconds(30)
$timer.Add_Tick({ $w.Close() }); $timer.Start()
[void]$w.ShowDialog()
