# PowerShell steps of scripts\win\signability.py (TP-9.2 SIG-01; D9-11; [Q-13]). One step per
# call, JSON on stdout. Certificates: New-SelfSignedCertificate -Type CodeSigningCert
# -CertStoreLocation Cert:\CurrentUser\My; the search and the removal cover every store under
# Cert:\CurrentUser (-Recurse; U9-24). cert_state also returns codesign, the sorted thumbprints
# of the code-signing certificates in Cert:\CurrentUser\My and \CA (P-S12-1); with no
# -Thumbprint, present is false.
# Usage: pwsh -NoProfile -File sign_steps.ps1 -Step <status|new_cert|sign|remove_cert|cert_state>
#        [-Path FILE] [-Thumbprint HEX]
param([string]$Step, [string]$Path, [string]$Thumbprint)
$ErrorActionPreference = "Stop"

function Find-Thumbprint([string]$thumb) {
    @(Get-ChildItem Cert:\CurrentUser -Recurse | Where-Object { $_.Thumbprint -eq $thumb })
}

function Get-StoreNames([object[]]$hits) {
    @($hits | ForEach-Object { ($_.PSParentPath -split '::')[-1] } | Sort-Object -Unique)
}

switch ($Step) {
    "status" {
        $s = Get-AuthenticodeSignature -FilePath $Path
        @{ status = "$($s.Status)" } | ConvertTo-Json -Compress
    }
    "new_cert" {
        $c = New-SelfSignedCertificate -Type CodeSigningCert -Subject "CN=Variety signability test (Step 9)" -CertStoreLocation Cert:\CurrentUser\My
        @{ thumbprint = $c.Thumbprint; stores = @(Get-StoreNames (Find-Thumbprint $c.Thumbprint)) } | ConvertTo-Json -Compress
    }
    "sign" {
        $c = Get-Item "Cert:\CurrentUser\My\$Thumbprint"
        $s = Set-AuthenticodeSignature -FilePath $Path -Certificate $c
        @{ status = "$($s.Status)" } | ConvertTo-Json -Compress
    }
    "remove_cert" {
        $hits = @(Get-ChildItem Cert:\CurrentUser -Recurse | Where-Object { $_.Thumbprint -eq $Thumbprint })
        $stores = @(Get-StoreNames $hits)
        $hits | ForEach-Object { Remove-Item -Path $_.PSPath }
        @{ removed = $hits.Count; stores = $stores } | ConvertTo-Json -Compress
    }
    "cert_state" {
        $hits = @(Get-ChildItem Cert:\CurrentUser -Recurse | Where-Object { $_.Thumbprint -eq $Thumbprint })
        $my = @(Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert)
        $ca = @(Get-ChildItem Cert:\CurrentUser\CA -CodeSigningCert)
        $codesign = @(@($my + $ca) | ForEach-Object { $_.Thumbprint } | Sort-Object -Unique)
        @{ present = ($hits.Count -gt 0); codesign_count = $my.Count; codesign = $codesign; stores = @(Get-StoreNames $hits) } | ConvertTo-Json -Compress
    }
    default { Write-Error "unknown step: $Step"; exit 2 }
}
