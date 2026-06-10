# Publishing This Project on GitHub

This checklist helps turn a local working project into a public GitHub
repository other people can understand and use.

## 1. Review Private Data

Before publishing, check that these files are not committed:

```text
config.json
logs/
spool/
.venv/
*.mobileconfig
```

These are ignored by `.gitignore`.

Run:

```powershell
git status --short
```

Only source code, scripts, tests, docs, and project metadata should appear.

## 2. Choose a Repository Name

Suggested names:

```text
dymo-airprint-bridge
windows-dymo-airprint
labelwriter-airprint-bridge
```

Suggested GitHub description:

```text
Share a USB DYMO LabelWriter 4XL from Windows as an AirPrint/IPP printer for Mac, iPhone, and iPad.
```

Suggested topics:

```text
dymo
airprint
ipp
windows
labelwriter
bonjour
printer
python
tailscale
```

## 3. Create the Repository

On GitHub:

1. Create a new public repository.
2. Do not add a README, license, or `.gitignore` from the GitHub UI if they
   already exist locally.
3. Copy the remote URL.

Local commands:

```powershell
git init
git add .
git commit -m "Initial public release"
git branch -M main
git remote add origin https://github.com/<your-user>/<your-repo>.git
git push -u origin main
```

If the repository already has Git initialized, skip `git init`.

## 4. Verify GitHub Actions

This project includes a test workflow under:

```text
.github/workflows/tests.yml
```

After pushing, open the Actions tab and confirm the workflow passes.

## 5. Create a First Release

Suggested release tag:

```text
v0.1.0
```

Suggested release title:

```text
DYMO AirPrint Bridge v0.1.0
```

Suggested release notes:

```markdown
Initial public release.

- Windows-hosted IPP/AirPrint-style bridge for DYMO LabelWriter 4XL
- Bonjour/mDNS discovery for Apple clients
- PDF, PNG, JPEG, and Apple Raster input support
- Startup installer and troubleshooting docs
- Tailscale/VPN profile generation for iPhone and iPad
```

## 6. Make Expectations Clear

Keep the README honest:

- say this is community software
- say it is not affiliated with DYMO or Apple
- say it should not be exposed to the public internet
- say it has mostly been tested with DYMO LabelWriter 4XL

## 7. Handle Issues Safely

Ask users not to upload real shipping labels unless redacted.

Useful issue information:

- Windows version
- Python version
- printer model
- label size
- client device and OS
- LAN or VPN setup
- `doctor` output
- relevant log lines

