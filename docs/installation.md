# Installation Guide

This guide installs DYMO AirPrint Bridge on the Windows PC that has the DYMO
LabelWriter 4XL connected by USB.

## 1. Prepare the Windows Printer

Before installing the bridge:

1. Install the official DYMO Windows driver.
2. Confirm the printer works from Windows.
3. Open the printer preferences and select the correct label size.
4. Print one label from a normal Windows application.

The bridge forwards jobs to the installed Windows printer. If the DYMO driver
cannot print locally, the bridge cannot fix that.

## 2. Install Python

Install Python 3.11 or newer from:

```text
https://www.python.org/downloads/windows/
```

During installation, enable:

```text
Add python.exe to PATH
```

Check from PowerShell:

```powershell
python --version
```

## 3. Clone or Download the Repository

Using Git:

```powershell
git clone https://github.com/<your-user>/<your-repo>.git
cd <your-repo>
```

Or download the repository ZIP from GitHub, extract it, and open PowerShell in
that folder.

## 4. Run the Installer

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force
.\scripts\install.ps1
```

The installer creates a local `.venv`, installs dependencies, creates
`config.json`, and starts the bridge.

For best results, run PowerShell as Administrator. Without administrator rights,
the installer may not be able to create firewall rules or a scheduled task. In
that case it falls back to a current-user startup entry when possible.

## 5. Verify the Bridge

```powershell
.\.venv\Scripts\dymo-airprint.exe doctor --config .\config.json
```

Expected output includes:

```text
Printer: DYMO LabelWriter 4XL
IPP URL: http://<windows-pc-ip>:8631/ipp/print
Doctor looks good.
```

Open the local status endpoint:

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8631/
```

## 6. Allow Firewall Access

If clients cannot discover or reach the printer, allow:

```text
TCP 8631 inbound
UDP 5353 inbound
```

PowerShell as Administrator:

```powershell
New-NetFirewallRule -DisplayName "DYMO AirPrint Bridge TCP" -Direction Inbound -Protocol TCP -LocalPort 8631 -Action Allow
New-NetFirewallRule -DisplayName "DYMO AirPrint Bridge mDNS" -Direction Inbound -Protocol UDP -LocalPort 5353 -Action Allow
```

## 7. Add the Printer on macOS

The printer should appear automatically on the same LAN.

If it does not, add it manually:

```text
Protocol: IPP
Address: <windows-pc-ip>
Queue: /ipp/print
Name: DYMO LabelWriter 4XL
Use: AirPrint or IPP Everywhere if offered
```

Avoid `Generic PostScript Printer`; the bridge does not accept PostScript jobs.

## 8. Add the Printer on iPhone or iPad

On the same LAN, open any app that supports printing and choose:

```text
Share -> Print -> Printer
```

The DYMO should appear if Bonjour/mDNS is working.

For remote printing, see [Remote Printing](remote-printing.md).

## 9. Start and Stop Manually

Start in the foreground for debugging:

```powershell
.\.venv\Scripts\dymo-airprint.exe serve --config .\config.json
```

Stop a foreground server with `Ctrl+C`.

If the bridge is already running in the background, stop it by killing the
process listening on port `8631`:

```powershell
$conns = Get-NetTCPConnection -LocalPort 8631 -State Listen -ErrorAction SilentlyContinue
foreach ($c in $conns) { Stop-Process -Id $c.OwningProcess -Force }
```

## 10. Uninstall

```powershell
.\scripts\uninstall.ps1
```

This removes startup integration and firewall rules created by the installer
when possible. It does not remove Python, the DYMO driver, or your saved logs.
