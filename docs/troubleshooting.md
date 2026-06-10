# Troubleshooting

Printers fail in layers. Work from the bottom up: Windows printer, bridge,
network, client.

## Watch Logs Live

Open PowerShell in the project folder:

```powershell
Get-Content .\logs\bridge.log -Wait -Tail 80
```

Then send a print job from the client.

Healthy job flow usually looks like:

```text
IPP Get-Printer-Attributes
IPP Validate-Job
IPP Create-Job
IPP Send-Document
Job 1 printed successfully
```

Some clients use `Print-Job` instead of `Create-Job` plus `Send-Document`.

## Run Doctor

```powershell
.\.venv\Scripts\dymo-airprint.exe doctor --config .\config.json
```

Check that:

- the configured Windows printer exists
- dependencies are installed
- the IPP URL is correct
- the Windows PC has an IP address reachable by clients

## Confirm the Bridge Is Listening

```powershell
Get-NetTCPConnection -LocalPort 8631 -State Listen
```

Expected:

```text
LocalAddress LocalPort State
0.0.0.0      8631      Listen
```

## Test the Status Endpoint

From the Windows PC:

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8631/
```

From another computer on the LAN or VPN:

```text
http://<windows-pc-ip>:8631/
```

If this fails remotely but works locally, check Windows Firewall and network
isolation.

## Check the Windows Print Queue

```powershell
Get-PrintJob -PrinterName "DYMO LabelWriter 4XL"
```

If jobs reach the Windows queue but do not print, the issue is likely the DYMO
driver, paper size, printer state, or USB connection.

## Check Saved Incoming Jobs

```powershell
Get-ChildItem .\spool\jobs | Sort-Object LastWriteTime -Descending | Select-Object -First 10
```

If files appear here, the bridge received the document. You can inspect the file
extension and size to understand what the client sent.

## macOS Shows "Waiting for job to complete"

Check the log.

If you see repeated:

```text
IPP Get-Job-Attributes
```

but no `Send-Document` or `Print-Job`, macOS is polling a job that did not
complete. Cancel the job on macOS and print again.

If you see:

```text
Bad IPP request
```

update to the latest code and restart the bridge. macOS may send document data
using chunked HTTP transfer encoding, which current versions of the bridge
handle.

Also check the driver selected on macOS. If the printer was added manually as
`Generic PostScript Printer`, macOS may send PostScript, which this bridge does
not support. Re-add the printer and choose `AirPrint` or `IPP Everywhere` if
offered.

## Printer Does Not Appear on iPhone or Mac

Discovery uses Bonjour/mDNS.

Check:

- Windows Firewall allows UDP `5353`
- client and Windows PC are on the same LAN/VLAN
- Wi-Fi client isolation is disabled
- the bridge log says it advertised the printer
- `mdns` is `true` in `config.json`

Manual IPP setup may still work even when discovery fails.

## Printer Appears but Printing Does Nothing

Check whether the log shows `Create-Job`, `Send-Document`, or `Print-Job`.

- No job-related log lines: the client has not sent the document.
- Job log lines but no spool file: request parsing failed.
- Spool file exists but no Windows queue job: rendering or backend failed.
- Windows queue job exists but no label prints: DYMO driver/printer issue.

## Wrong Size, Cropped, or Rotated Labels

Check both places:

1. `config.json`
2. Windows DYMO printer preferences

They must use the same physical label size.

Useful config fields:

```json
{
  "label_width_in": 6.28,
  "label_height_in": 4.11,
  "print_rotation": "auto",
  "scale_mode": "fit"
}
```

Try:

- `print_rotation`: `auto`, `90`, `270`, `none`
- `scale_mode`: `fit`, `fill`, `stretch`

## Run in Foreground for Debugging

Stop the background process:

```powershell
$conns = Get-NetTCPConnection -LocalPort 8631 -State Listen -ErrorAction SilentlyContinue
foreach ($c in $conns) { Stop-Process -Id $c.OwningProcess -Force }
```

Run in the terminal:

```powershell
.\.venv\Scripts\dymo-airprint.exe serve --config .\config.json
```

Now logs are written to both the terminal and `logs\bridge.log`.

## Reset macOS Printer State

If macOS has a stuck queue:

1. Open Printers & Scanners.
2. Select the DYMO bridge printer.
3. Open the queue.
4. Cancel stuck jobs.
5. Remove and re-add the printer if needed.

## Collect Information for a Bug Report

Please include:

- Windows version
- Python version
- DYMO printer model
- label size
- client type: macOS, iOS, iPadOS, Windows
- whether printing is LAN or VPN
- relevant `logs\bridge.log` lines
- output of `doctor`
- file type being printed, for example PDF or PNG

Do not upload sensitive shipping labels unless you have redacted them.
