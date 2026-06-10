# Architecture

DYMO AirPrint Bridge is a small Windows-hosted print bridge.

```mermaid
flowchart LR
    Client["Mac / iPhone / iPad / Windows client"]
    Bonjour["Bonjour/mDNS advertisement"]
    IPP["HTTP + IPP server"]
    Spool["spool/jobs"]
    Render["PDF / image / URF renderer"]
    WinPrint["Windows print backend"]
    Driver["DYMO Windows driver"]
    Printer["DYMO LabelWriter 4XL"]

    Bonjour --> Client
    Client --> IPP
    IPP --> Spool
    IPP --> Render
    Render --> WinPrint
    WinPrint --> Driver
    Driver --> Printer
```

## Components

### `airprint_dymo.server`

Runs a threaded HTTP server and handles IPP operations.

Supported operations include:

- `Get-Printer-Attributes`
- `Validate-Job`
- `Create-Job`
- `Send-Document`
- `Print-Job`
- `Get-Job-Attributes`
- `Get-Jobs`
- `Cancel-Job`

The server accepts both normal `Content-Length` requests and chunked HTTP
requests.

### `airprint_dymo.ipp`

Minimal IPP parser and response encoder.

The project implements the small IPP subset needed for AirPrint-style print
submission and printer discovery rather than depending on a large print stack.

### `airprint_dymo.mdns`

Advertises the printer over Bonjour/mDNS.

The bridge publishes:

```text
_ipp._tcp.local.
_universal._sub._ipp._tcp.local.
```

The `_universal` subtype is important for Apple AirPrint discovery.

### `airprint_dymo.print_backend`

Renders incoming documents to images and sends them to the Windows printer using
`pywin32`.

Supported input types:

- PDF through PyMuPDF
- PNG/JPEG through Pillow
- Apple Raster (`image/urf`) through the built-in URF decoder

### `airprint_dymo.urf`

Decodes Apple Raster data.

Some Apple clients choose `image/urf` for AirPrint jobs. Supporting it improves
compatibility with iOS and macOS print workflows.

### `airprint_dymo.profile`

Generates `.mobileconfig` files for iOS/iPadOS/macOS AirPrint configuration.

This is mainly useful for VPN/Tailscale setups where mDNS discovery is not
available.

## Job Flow

Typical macOS flow:

1. Client discovers the printer through Bonjour.
2. Client asks for printer attributes.
3. Client validates a job.
4. Client creates a job.
5. Client sends the document.
6. Bridge saves the document in `spool/jobs`.
7. Bridge renders the document to the configured label area.
8. Bridge sends the rendered pages to the Windows DYMO printer.
9. Client polls job status until completed.

Some clients skip `Create-Job` and use `Print-Job`, which includes the document
in a single request.

## Why Not Use Port 631?

IPP traditionally uses TCP `631`.

This project defaults to `8631` because:

- binding low/common service ports can require administrator rights
- another print service may already use `631`
- using a project-specific port makes troubleshooting easier

Clients can still use the bridge normally with:

```text
ipp://<host>:8631/ipp/print
```

## Security Model

The bridge assumes a trusted private network.

It does not currently implement:

- user authentication
- authorization
- HTTPS/TLS
- per-client access control

Use a private VPN for remote access.

## Design Goals

- small codebase
- easy Windows install
- no external print server required
- clear logs and saved job files
- Apple client compatibility
- conservative rendering defaults for labels

## Known Limitations

- Primarily tested with DYMO LabelWriter 4XL.
- Label size handling depends on both bridge config and Windows driver settings.
- Bonjour/mDNS discovery may fail on segmented networks.
- The Windows print backend requires a logged-in user session in some setups.
- This is not a full IPP Everywhere implementation.

