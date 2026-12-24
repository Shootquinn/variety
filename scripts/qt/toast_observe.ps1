# O1 of the toast run (TP-7.1f1; [Q-23]; phase 3 plan rule 19): UI Automation text of the toast.
# Usage: pwsh -NoProfile -File toast_observe.ps1 -Token <hex> -Seconds <n> -Out <file>
#        [-StopFile <file>] [-HandleFile <file>]
# Started by scripts\qt\toast_run.py before each case. Read only: it clicks nothing, moves no
# window and takes no picture. It polls the children of the UI Automation root every 250 ms
# until -Seconds have passed since its ready line or the file -StopFile exists (review S10s
# FIX-1). A root child is read when it was not there at the start, or when its class is
# Windows.UI.Core.CoreWindow (the shell shows a toast in a window of that class and may keep
# one from an earlier toast). -HandleFile is a JSON list of window handles that toast_run.py
# rewrites; each handle that is no root child is read through AutomationElement.FromHandle
# (FIX-3). The Name of the window and of each element under it is read; the texts are written
# only when one of them holds the token, so no other window's text reaches the file. Each
# event is one JSON line appended to -Out:
#   {"kind":"ready","root_children":<n>,"classes":{<class>:<count>}}   the assemblies are loaded
#   {"kind":"hit","class":..,"process":..,"handle":..,"via":..,"rect":[x,y,w,h],"texts":[..],
#    "t":<s>}
#   {"kind":"window","class":..,"process":..,"handle":..,"via":..,"rect":[x,y,w,h],"t":<s>}
#       a new root child ("via":"root") or a window of the handle file ("via":"handle"), no token
#   {"kind":"done","polls":<n>,"errors":<n>,"error_first":[..],"core_reads":<n>,
#    "max_poll_ms":<n>,"stopped":<bool>}
# error_first: the first three distinct error messages, 200 characters each. core_reads: subtree
# reads of a Windows.UI.Core.CoreWindow window. stopped: the loop ended on the stop file.
# pwsh 7 loads UIAutomationClient and UIAutomationTypes by name (probe 7n).
param([Parameter(Mandatory)][string]$Token, [int]$Seconds = 20, [Parameter(Mandatory)][string]$Out,
      [string]$StopFile = "", [string]$HandleFile = "")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$auto = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]
$all = [System.Windows.Automation.Condition]::TrueCondition
$toastClass = "Windows.UI.Core.CoreWindow"
$polls = 0; $errors = 0; $coreReads = 0; $maxPollMs = 0
$errorFirst = New-Object System.Collections.Generic.List[string]
function Emit($item) {
    ($item | ConvertTo-Json -Compress -Depth 4) | Add-Content -Path $Out -Encoding utf8
}
function Note($record) {
    $script:errors++
    $message = [string]$record.Exception.Message
    if ($message.Length -gt 200) { $message = $message.Substring(0, 200) }
    if ($script:errorFirst.Count -lt 3 -and -not $script:errorFirst.Contains($message)) {
        $script:errorFirst.Add($message)
    }
}
function Handles() {
    $seen = @{}
    foreach ($w in $auto::RootElement.FindAll($scope::Children, $all)) {
        try { $seen[$w.Current.NativeWindowHandle] = $w } catch { }
    }
    return $seen
}
function ExtraHandles() {
    if (-not $HandleFile -or -not (Test-Path -LiteralPath $HandleFile)) { return @() }
    try { return @(Get-Content -LiteralPath $HandleFile -Raw | ConvertFrom-Json) }
    catch { return @() }
}
function Stopped() { return [bool]($StopFile -and (Test-Path -LiteralPath $StopFile)) }
$start = Handles
$classes = @{}
foreach ($w in $start.Values) {
    $name = "(unread)"
    try { $name = [string]$w.Current.ClassName } catch { }
    if (-not $name) { $name = "(none)" }
    $classes[$name] = 1 + [int]$classes[$name]
}
$clock = [System.Diagnostics.Stopwatch]::StartNew()
$reported = @{}
Emit @{ kind = "ready"; root_children = $start.Count; classes = $classes }
while ($clock.Elapsed.TotalSeconds -lt $Seconds -and -not (Stopped)) {
    $polls++
    $pollStart = $clock.Elapsed.TotalMilliseconds
    $now = @{}
    try { $now = Handles } catch { Note $_ }
    $targets = New-Object System.Collections.Generic.List[object]
    foreach ($handle in $now.Keys) {
        $targets.Add([pscustomobject]@{ handle = $handle; window = $now[$handle]; via = "root" })
    }
    foreach ($extra in (ExtraHandles)) {
        try {
            $handle = [int]$extra
            if ($now.ContainsKey($handle)) { continue }
            $targets.Add([pscustomobject]@{ handle = $handle
                    window = $auto::FromHandle([IntPtr]$handle); via = "handle" })
        } catch { Note $_ }
    }
    foreach ($target in $targets) {
        $handle = $target.handle; $window = $target.window
        try {
            $class = $window.Current.ClassName
            $fresh = ($target.via -eq "handle") -or -not $start.ContainsKey($handle)
            if (-not $fresh -and $class -ne $toastClass) { continue }
            if ($class -eq $toastClass) { $coreReads++ }
            $texts = New-Object System.Collections.Generic.List[string]
            foreach ($element in $window.FindAll($scope::Subtree, $all)) {
                $name = $element.Current.Name
                if ($name -and -not $texts.Contains($name)) { $texts.Add($name) }
            }
            $rect = $window.Current.BoundingRectangle
            $box = @(0, 0, 0, 0)
            if (-not $rect.IsEmpty) {
                $box = @([int]$rect.X, [int]$rect.Y, [int]$rect.Width, [int]$rect.Height)
            }
            $owner = Get-Process -Id $window.Current.ProcessId -ErrorAction SilentlyContinue
            $item = @{ class = $class; process = $owner.ProcessName; handle = $handle
                via = $target.via; t = [math]::Round($clock.Elapsed.TotalSeconds, 2); rect = $box }
            $held = @($texts | Where-Object { $_.Contains($Token) })
            if ($held.Count -gt 0) {
                $key = "hit $handle " + ($texts -join "|")
                if (-not $reported.ContainsKey($key)) {
                    $reported[$key] = 1
                    $item.kind = "hit"; $item.texts = @($texts)
                    Emit $item
                }
            } elseif ($fresh -and -not $reported.ContainsKey("window $handle")) {
                $reported["window $handle"] = 1
                $item.kind = "window"
                Emit $item
            }
        } catch { Note $_ }
    }
    $pollMs = [int]($clock.Elapsed.TotalMilliseconds - $pollStart)
    if ($pollMs -gt $maxPollMs) { $maxPollMs = $pollMs }
    Start-Sleep -Milliseconds 250
}
Emit @{ kind = "done"; polls = $polls; errors = $errors; error_first = @($errorFirst)
    core_reads = $coreReads; max_poll_ms = $maxPollMs; stopped = (Stopped) }
exit 0
