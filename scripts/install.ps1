param(
  [string]$PrinterName = "DYMO LabelWriter 4XL",
  [int]$Port = 8631,
  [string]$TaskName = "DYMO AirPrint Bridge"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root ".venv"
$Python = Join-Path $Venv "Scripts\python.exe"
$Pythonw = Join-Path $Venv "Scripts\pythonw.exe"
$Config = Join-Path $Root "config.json"
$ServeArgs = @("-m", "airprint_dymo", "serve", "--config", $Config)
$TaskArgs = "-m airprint_dymo serve --config `"$Config`""
$RunKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"

function Write-Step($Text) {
  Write-Host "==> $Text" -ForegroundColor Cyan
}

function Test-IsAdmin {
  $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
  $principal = [Security.Principal.WindowsPrincipal]::new($identity)
  return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

$IsAdmin = Test-IsAdmin

Write-Step "Creating Python virtual environment"
if (-not (Test-Path $Python)) {
  python -m venv $Venv
}

Write-Step "Installing bridge package"
& $Python -m pip install --upgrade pip
& $Python -m pip install -e "$Root[dev]"

if (-not (Test-Path $Config)) {
  Write-Step "Creating config.json"
  Copy-Item (Join-Path $Root "config.example.json") $Config
  $json = Get-Content $Config -Raw | ConvertFrom-Json
  $json.printer_name = $PrinterName
  $json.advertised_name = $PrinterName
  $json.port = $Port
  $jsonText = $json | ConvertTo-Json -Depth 10
  [System.IO.File]::WriteAllText($Config, $jsonText, [System.Text.UTF8Encoding]::new($false))
}

Write-Step "Enabling Windows printer sharing where possible"
try {
  $Printer = Get-Printer -Name $PrinterName -ErrorAction Stop
  if ($Printer.Shared) {
    Write-Host "Printer is already shared as '$($Printer.ShareName)'."
  } elseif ($IsAdmin) {
    Set-Printer -Name $PrinterName -Shared $true -ShareName $PrinterName -ErrorAction Stop
  } else {
    Write-Warning "Printer sharing needs administrator rights. Re-run this script as administrator if Windows SMB clients need \\<pc>\$PrinterName."
  }
} catch {
  Write-Warning "Could not enable printer sharing. Run PowerShell as administrator if Windows clients need SMB sharing. $($_.Exception.Message)"
}

Write-Step "Adding firewall rules where possible"
if ($IsAdmin) {
  try {
    if (-not (Get-NetFirewallRule -DisplayName "DYMO AirPrint Bridge TCP" -ErrorAction SilentlyContinue)) {
      New-NetFirewallRule -DisplayName "DYMO AirPrint Bridge TCP" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -ErrorAction Stop | Out-Null
    }
    if (-not (Get-NetFirewallRule -DisplayName "DYMO AirPrint Bridge mDNS" -ErrorAction SilentlyContinue)) {
      New-NetFirewallRule -DisplayName "DYMO AirPrint Bridge mDNS" -Direction Inbound -Protocol UDP -LocalPort 5353 -Action Allow -ErrorAction Stop | Out-Null
    }
  } catch {
    Write-Warning "Could not add firewall rules. Allow TCP $Port and UDP 5353 manually. $($_.Exception.Message)"
  }
} else {
  Write-Warning "Firewall rules need administrator rights. If clients cannot find/connect, allow inbound TCP $Port and UDP 5353."
}

Write-Step "Registering startup task"
try {
  $Action = New-ScheduledTaskAction `
    -Execute $Pythonw `
    -Argument $TaskArgs `
    -WorkingDirectory $Root
  $Trigger = New-ScheduledTaskTrigger -AtLogOn
  $Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
  Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Shares the DYMO LabelWriter 4XL through IPP/AirPrint" -Force -ErrorAction Stop | Out-Null
  Start-ScheduledTask -TaskName $TaskName -ErrorAction Stop
  Write-Host "Startup task registered."
} catch {
  Write-Warning "Task Scheduler registration failed, using current-user Run startup instead. $($_.Exception.Message)"
  $RunCommand = "`"$Pythonw`" $TaskArgs"
  New-Item -Path $RunKey -Force | Out-Null
  New-ItemProperty -Path $RunKey -Name $TaskName -Value $RunCommand -PropertyType String -Force | Out-Null
  Start-Process -FilePath $Pythonw -ArgumentList $ServeArgs -WorkingDirectory $Root -WindowStyle Hidden
}

Write-Step "Checking bridge"
Start-Sleep -Seconds 2
& $Python -m airprint_dymo doctor --config $Config

Write-Host ""
Write-Host "Installed. Logs: $Root\logs\bridge.log" -ForegroundColor Green
Write-Host "IPP URL: http://<this-pc-ip>:$Port/ipp/print" -ForegroundColor Green
