# DYMO AirPrint Bridge

Expose a USB-connected **DYMO LabelWriter 4XL** on Windows as an
AirPrint/IPP-style printer for macOS, iPhone, iPad, and other computers on your
private network.

This project is useful when the label printer is physically attached to a
Windows PC, but you want to print labels directly from a Mac, iPhone, iPad, or
another machine without opening a remote desktop session.

> Status: working prototype. It has been tested with a DYMO LabelWriter 4XL on
> Windows and macOS printing over the local network. Please treat it as community
> software, not as an official DYMO, Apple, or Microsoft product.

## What It Does

- Runs a small IPP server on the Windows PC that owns the USB DYMO printer.
- Advertises the printer through Bonjour/mDNS so Apple devices can discover it.
- Accepts PDF, PNG, JPEG, and Apple Raster (`image/urf`) print jobs.
- Renders incoming jobs and forwards them to the installed Windows DYMO driver.
- Starts automatically when the Windows user logs in.
- Keeps logs and saved incoming jobs for troubleshooting.
- Can generate an AirPrint configuration profile for VPN/Tailscale use.

## What It Does Not Do

- It does not make a printer safely available on the public internet.
- It does not replace the DYMO Windows driver.
- It does not provide authentication or TLS by default.
- It does not guarantee compatibility with every DYMO label size or every Apple
  print workflow.

Use this on a trusted LAN or through a private VPN such as Tailscale or
WireGuard. Do not port-forward the IPP port from your router to the internet.

## Requirements

- Windows 10 or Windows 11
- A locally installed and working DYMO LabelWriter 4XL
- Python 3.11 or newer
- PowerShell
- For Apple discovery on the LAN: UDP 5353/mDNS must be allowed
- For IPP printing: TCP port `8631` must be reachable from the client device

The default label size is `6.28 x 4.11 in`. Change `config.json` if your label
roll uses a different size, and make sure the Windows DYMO printer preferences
use the same size.

## Quick Start

Clone or download the repository on the Windows PC that has the DYMO attached.
Open PowerShell in the project folder:

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force
.\scripts\install.ps1
```

The installer will:

- create a local Python virtual environment in `.venv`
- install the bridge and dependencies
- create `config.json` from `config.example.json`
- try to enable Windows printer sharing
- try to add firewall rules for TCP `8631` and UDP `5353`
- register startup behavior
- start the bridge

Some steps require administrator rights. If the installer cannot create firewall
rules or a scheduled task, it will continue and explain the fallback it used.

Run a health check:

```powershell
.\.venv\Scripts\dymo-airprint.exe doctor --config .\config.json
```

The local IPP endpoint will look like this:

```text
ipp://<windows-pc-ip>:8631/ipp/print
```

## Printing From macOS

On the same LAN, macOS should discover the printer automatically as:

```text
DYMO LabelWriter 4XL (Windows DYMO AirPrint Bridge)
```

If discovery does not work, add it manually:

```text
Protocol: IPP
Address: <windows-pc-ip>
Queue: /ipp/print
Name: DYMO LabelWriter 4XL
Use: AirPrint or IPP Everywhere if offered
```

Avoid `Generic PostScript Printer`; the bridge does not accept PostScript jobs.

For remote use, connect the Mac and Windows print PC to the same VPN and use the
Windows VPN/Tailscale IP instead of the LAN IP.

## Printing From iPhone or iPad

On the same LAN, the printer should appear in the iOS/iPadOS print picker if
mDNS is allowed by the network and firewall.

For remote use over Tailscale or another VPN, generate a configuration profile:

```powershell
.\.venv\Scripts\dymo-airprint.exe profile --config .\config.json --host 100.x.y.z --output .\dymo-airprint.mobileconfig
```

Replace `100.x.y.z` with the Windows PC's Tailscale IP. Install the generated
`.mobileconfig` on the iPhone or iPad, then print while connected to the VPN.

## Printing From Windows

The simplest path for other Windows computers is normal Windows printer sharing:

```text
\\<windows-pc-name>\DYMO LabelWriter 4XL
```

If SMB sharing is blocked, try adding the IPP endpoint manually:

```text
http://<windows-pc-ip>:8631/ipp/print
```

## Logs

Follow the bridge log live:

```powershell
Get-Content .\logs\bridge.log -Wait -Tail 80
```

Useful signs:

```text
IPP Create-Job
IPP Send-Document
IPP Print-Job
Job 1 printed successfully
```

If the Mac or iPhone shows a stuck job but the log only shows
`Get-Printer-Attributes`, the client is discovering the printer but has not sent
the document yet. If the log shows `Send-Document` or `Print-Job` followed by an
error, check the saved file in `spool\jobs` and the Windows print queue.

## Common Commands

```powershell
.\.venv\Scripts\dymo-airprint.exe serve --config .\config.json
.\.venv\Scripts\dymo-airprint.exe doctor --config .\config.json
.\.venv\Scripts\dymo-airprint.exe print-test --config .\config.json
.\.venv\Scripts\dymo-airprint.exe profile --config .\config.json --host 100.x.y.z --output .\dymo-airprint.mobileconfig
.\scripts\uninstall.ps1
```

`print-test` prints a physical label, so use it only when a label roll is loaded.

## Documentation

- [Installation Guide](docs/installation.md)
- [Configuration](docs/configuration.md)
- [Remote Printing](docs/remote-printing.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Architecture](docs/architecture.md)
- [Publishing on GitHub](docs/publishing.md)
- [Contributing](CONTRIBUTING.md)
- [Security Policy](SECURITY.md)
- [Changelog](CHANGELOG.md)

## Development

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

The code is intentionally small and dependency-light. The core pieces are:

- `airprint_dymo.server`: HTTP/IPP server and job handling
- `airprint_dymo.mdns`: Bonjour/mDNS advertisement
- `airprint_dymo.print_backend`: Windows print backend and rendering
- `airprint_dymo.ipp`: minimal IPP parser/encoder
- `airprint_dymo.urf`: Apple Raster decoder

## Safety Notes

This bridge currently exposes an unauthenticated IPP endpoint. That is normal
for many LAN printer workflows, but it is not safe for the public internet.

Recommended:

- bind and expose it only on trusted networks
- use Tailscale/WireGuard for remote access
- avoid router port-forwarding
- review `logs\bridge.log` and `spool\jobs` if you print sensitive labels

## Disclaimer

DYMO, LabelWriter, AirPrint, Apple, macOS, iOS, iPadOS, Windows, and Microsoft
are trademarks of their respective owners. This project is independent and is
not affiliated with, endorsed by, or supported by those companies.

## License

MIT. See [LICENSE](LICENSE).
