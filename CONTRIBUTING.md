# Contributing

Thanks for your interest in improving DYMO AirPrint Bridge.

This project is intentionally small and practical. Contributions that improve
real printer compatibility, diagnostics, documentation, or safe installation
are very welcome.

## Good First Contributions

- improve setup instructions for specific Windows versions
- add troubleshooting notes for specific macOS/iOS behavior
- test another DYMO model and document results
- improve IPP attribute compatibility
- add focused tests for protocol parsing or rendering behavior
- improve installer behavior without requiring admin rights

## Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

## Before Opening a Pull Request

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q src tests
```

For printer-facing changes, please also test one real print job if possible and
describe:

- printer model
- label size
- client OS
- document type
- LAN or VPN setup

## Code Style

- Keep changes focused.
- Prefer clear, boring code over clever abstractions.
- Avoid adding heavy dependencies unless they solve a real compatibility issue.
- Keep Windows compatibility in mind.
- Do not commit local logs, spool files, generated profiles, or real labels.

## Bug Reports

Please include:

- Windows version
- Python version
- DYMO printer model
- label size
- client type and OS version
- whether printing is local LAN or VPN
- output of `dymo-airprint doctor`
- relevant `logs\bridge.log` lines

Do not upload sensitive shipping labels unless redacted.

