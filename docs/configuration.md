# Configuration

The bridge reads `config.json` at startup. The installer creates it from
`config.example.json`.

Restart the bridge after changing configuration.

## Example

```json
{
  "printer_name": "DYMO LabelWriter 4XL",
  "advertised_name": "DYMO LabelWriter 4XL",
  "listen_host": "0.0.0.0",
  "port": 8631,
  "label_width_in": 6.28,
  "label_height_in": 4.11,
  "dpi": 300,
  "media_name": "custom_6.28x4.11in",
  "spool_dir": "spool",
  "log_dir": "logs",
  "mdns": true,
  "print_rotation": "auto",
  "scale_mode": "fit",
  "supported_formats": [
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/urf",
    "application/octet-stream"
  ]
}
```

## Fields

### `printer_name`

The exact Windows printer name. Check with:

```powershell
Get-Printer | Select-Object Name
```

### `advertised_name`

The name shown to clients through Bonjour/AirPrint.

### `listen_host`

Network interface to bind.

Common values:

```text
0.0.0.0       Listen on all IPv4 interfaces
127.0.0.1     Local machine only
```

Use `0.0.0.0` for LAN or VPN clients.

### `port`

The HTTP/IPP port. Default:

```text
8631
```

The traditional IPP port is `631`, but that may require administrator rights or
conflict with other services. `8631` avoids most conflicts.

### `label_width_in` and `label_height_in`

The expected label size in inches.

These values help the bridge render incoming jobs to the correct page area, but
the Windows DYMO driver still controls the final physical output. Keep this
configuration and the DYMO printer preferences in sync.

### `dpi`

Rendering DPI. The DYMO LabelWriter 4XL commonly uses `300`.

### `media_name`

IPP media keyword advertised to clients.

For custom label sizes, a descriptive custom value is fine:

```text
custom_6.28x4.11in
```

### `spool_dir`

Directory where incoming print jobs are saved for troubleshooting.

### `log_dir`

Directory where `bridge.log` is written.

### `mdns`

Enable or disable Bonjour/mDNS advertisement.

Set to `false` if you want to add the printer manually by IPP URL only.

### `print_rotation`

Controls rotation before printing.

Values:

```text
auto
90
270
none
```

`auto` compares the incoming document orientation to the configured label shape
and rotates when it is likely to fit better.

### `scale_mode`

Controls how the rendered document is placed on the label.

Values:

```text
fit       Preserve aspect ratio and add white margins when needed
fill      Preserve aspect ratio and crop overflow
stretch   Fill the entire label even if aspect ratio changes
```

For shipping labels, `fit` is usually safest.

### `supported_formats`

MIME types advertised through IPP.

Current supported formats:

```text
application/pdf
image/png
image/jpeg
image/urf
application/octet-stream
```

`image/urf` is Apple Raster, used by some AirPrint clients.

## Restart After Changes

Stop the process listening on the bridge port:

```powershell
$conns = Get-NetTCPConnection -LocalPort 8631 -State Listen -ErrorAction SilentlyContinue
foreach ($c in $conns) { Stop-Process -Id $c.OwningProcess -Force }
```

Start it again:

```powershell
.\.venv\Scripts\dymo-airprint.exe serve --config .\config.json
```

