# O1 of the toast run (TP-7.1f1; [Q-23]; phase 3 plan rule 19): UI Automation text of the toast.
# Usage: pwsh -NoProfile -File toast_observe.ps1 -Token <hex> -Seconds <n> -Out <file>
# Started by scripts\qt\toast_run.py before each case. Read only: it clicks nothing, moves no
# window and takes no picture. For -Seconds it polls the children of the UI Automation root
# every 250 ms. A window is read when it was not there at the start, or when its class is
# Windows.UI.Core.CoreWindow (the shell shows a toast in a window of that class and may keep
# one from an earlier toast). The Name of the window and of each element under it is read; the
# texts are written only when one of them holds the token, so no other window's text reaches
# the file. Each event is one JSON line appended to -Out:
#   {"kind":"ready"}                                    the assemblies are loaded
#   {"kind":"hit","class":..,"process":..,"rect":[x,y,w,h],"texts":[..],"t":<s>}
#   {"kind":"window","class":..,"process":..,"rect":[x,y,w,h],"t":<s>}   a new window, no token
#   {"kind":"done","polls":<n>,"errors":<n>}
# pwsh 7 loads UIAutomationClient and UIAutomationTypes by name (probe 7n).
param([Parameter(Mandatory)][string]$Token, [int]$Seconds = 20, [Parameter(Mandatory)][string]$Out)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$auto = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]
$all = [System.Windows.Automation.Condition]::TrueCondition
$toastClass = "Windows.UI.Core.CoreWindow"
function Emit($item) {
    ($item | ConvertTo-Json -Compress -Depth 4) | Add-Content -Path $Out -Encoding utf8
}
function Handles() {
    $seen = @{}
    foreach ($w in $auto::RootElement.FindAll($scope::Children, $all)) {
        try { $seen[$w.Current.NativeWindowHandle] = $w } catch { }
    }
    return $seen
}
$start = Handles
$clock = [System.Diagnostics.Stopwatch]::StartNew()
$reported = @{}
$polls = 0; $errors = 0
Emit @{ kind = "ready" }
while ($clock.Elapsed.TotalSeconds -lt $Seconds) {
    $polls++
    $now = Handles
    foreach ($handle in $now.Keys) {
        $window = $now[$handle]
        try {
            $class = $window.Current.ClassName
            if ($start.ContainsKey($handle) -and $class -ne $toastClass) { continue }
            $texts = New-Object System.Collections.Generic.List[string]
            foreach ($element in $window.FindAll($scope::Subtree, $all)) {
                $name = $element.Current.Name
                if ($name -and -not $texts.Contains($name)) { $texts.Add($name) }
            }
            $rect = $window.Current.BoundingRectangle
            $owner = Get-Process -Id $window.Current.ProcessId -ErrorAction SilentlyContinue
            $item = @{ class = $class; process = $owner.ProcessName
                t = [math]::Round($clock.Elapsed.TotalSeconds, 2)
                rect = @([int]$rect.X, [int]$rect.Y, [int]$rect.Width, [int]$rect.Height) }
            $held = @($texts | Where-Object { $_.Contains($Token) })
            if ($held.Count -gt 0) {
                $key = "hit $handle " + ($texts -join "|")
                if (-not $reported.ContainsKey($key)) {
                    $reported[$key] = 1
                    $item.kind = "hit"; $item.texts = @($texts)
                    Emit $item
                }
            } elseif (-not $start.ContainsKey($handle) -and
                      -not $reported.ContainsKey("window $handle")) {
                $reported["window $handle"] = 1
                $item.kind = "window"
                Emit $item
            }
        } catch { $errors++ }
    }
    Start-Sleep -Milliseconds 250
}
Emit @{ kind = "done"; polls = $polls; errors = $errors }
