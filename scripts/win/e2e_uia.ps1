# UI Automation and shortcut reads for scripts\win\e2e_installed.py (TP-9.3a E-04, E-07, E-08, I-18).
# Usage: pwsh -NoProfile -File e2e_uia.ps1 -Action <state|on|off|close|invoke|uncheck|lnk> [-Hwnd N] [-Path P]
#   state|on|off: the autostart box of the window Hwnd: AutomationId `autostart` (or ending in
#     `.autostart`) first, then the name "Start Variety when the computer starts" (U9-14);
#     on/off toggle through TogglePattern only when the state differs.
#   close: WindowPattern.Close on Hwnd.
#   invoke|uncheck: the element of Hwnd whose AutomationId is Path (or ends in ".Path"):
#     InvokePattern.Invoke, or TogglePattern to Off.
#   lnk: TargetPath and Arguments of the shortcut Path (WScript.Shell, read only).
# Prints one JSON line; exit 0, or 3 when the box or pattern is not found, 4 on an error.
param([string]$Action, [long]$Hwnd = 0, [string]$Path = "")
$ErrorActionPreference = "Stop"
function Out($o) { $o | ConvertTo-Json -Compress -Depth 4 }
try {
    if ($Action -eq "lnk") {
        $s = (New-Object -ComObject WScript.Shell).CreateShortcut($Path)
        Out @{ target = $s.TargetPath; arguments = $s.Arguments; exists = (Test-Path -LiteralPath $Path) }
        exit 0
    }
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    $AE = [System.Windows.Automation.AutomationElement]
    $win = $AE::FromHandle([IntPtr]$Hwnd)
    if ($Action -eq "close") {
        $wp = $win.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern)
        $wp.Close()
        Out @{ result = "closed"; name = $win.Current.Name }
        exit 0
    }
    if ($Action -eq "invoke" -or $Action -eq "uncheck") {
        # invoke: the button whose AutomationId is Path or ends in ".Path" (InvokePattern);
        # uncheck: the box of that id set Off (TogglePattern). E-17 first-run dialogs.
        $all = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants,
            [System.Windows.Automation.Condition]::TrueCondition)
        $el = $null
        foreach ($b in $all) {
            $id = $b.Current.AutomationId
            if ($id -eq $Path -or $id -like "*.$Path") { $el = $b; break }
        }
        if (-not $el) { Out @{ error = "element $Path not found"; elements = $all.Count }; exit 3 }
        if ($Action -eq "invoke") {
            $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
            Out @{ result = "invoked"; id = $el.Current.AutomationId; name = $el.Current.Name }
        } else {
            $tp = $el.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
            $before = $tp.Current.ToggleState.ToString()
            if ($before -ne "Off") { $tp.Toggle() }
            Out @{ result = "unchecked"; id = $el.Current.AutomationId; before = $before; after = $tp.Current.ToggleState.ToString() }
        }
        exit 0
    }
    $cond = New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::CheckBox)
    $boxes = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
    $box = $null; $how = ""
    foreach ($b in $boxes) {
        $id = $b.Current.AutomationId
        if ($id -eq "autostart" -or $id -like "*.autostart") { $box = $b; $how = "automationid:$id"; break }
    }
    if (-not $box) {
        foreach ($b in $boxes) {
            if (($b.Current.Name -replace "&", "") -eq "Start Variety when the computer starts") {
                $box = $b; $how = "name (automationid '$($b.Current.AutomationId)')"; break
            }
        }
    }
    if (-not $box) {
        $ids = @($boxes | % { "$($_.Current.AutomationId)|$($_.Current.Name)" })
        Out @{ error = "autostart box not found"; boxes = $boxes.Count; ids = $ids }
        exit 3
    }
    $tp = $box.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
    $before = $tp.Current.ToggleState.ToString()
    $want = @{ on = "On"; off = "Off" }[$Action]
    if ($want -and $before -ne $want) { $tp.Toggle() }
    Start-Sleep -Milliseconds 200
    Out @{ matched = $how; before = $before; after = $tp.Current.ToggleState.ToString(); boxes = $boxes.Count }
    exit 0
} catch {
    Out @{ error = "$($_.Exception.GetType().Name): $($_.Exception.Message)" }
    exit 4
}
