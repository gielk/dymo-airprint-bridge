# Security Policy

## Supported Versions

This project is currently pre-1.0 community software. Security fixes are made on
the default branch.

## Security Model

DYMO AirPrint Bridge is designed for trusted private networks.

It currently does not provide:

- authentication
- authorization
- TLS/HTTPS
- per-client access control

Do not expose the bridge directly to the public internet. Use a private VPN such
as Tailscale or WireGuard for remote access.

## Sensitive Data

Incoming jobs are saved under:

```text
spool/jobs
```

Logs are saved under:

```text
logs/bridge.log
```

These may contain filenames, usernames, IP addresses, or label contents. They
are ignored by Git, but you should review them before sharing diagnostics.

## Reporting a Security Issue

If you find a security issue, please avoid posting exploit details in a public
issue. Open a minimal GitHub issue asking for a private contact path, or use
GitHub private vulnerability reporting if it is enabled for the repository.

Please include:

- affected version or commit
- impact
- reproduction steps
- suggested mitigation, if known

