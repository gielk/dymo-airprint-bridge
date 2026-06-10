param(
  [string]$TaskName = "DYMO AirPrint Bridge"
)

$ErrorActionPreference = "Continue"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
  Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name $TaskName -ErrorAction SilentlyContinue

Get-NetFirewallRule -DisplayName "DYMO AirPrint Bridge TCP" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Get-NetFirewallRule -DisplayName "DYMO AirPrint Bridge mDNS" -ErrorAction SilentlyContinue | Remove-NetFirewallRule

Write-Host "DYMO AirPrint Bridge startup task removed."
