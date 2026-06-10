# Remote Printing

AirPrint discovery is designed for local networks. Bonjour/mDNS normally does
not cross routers, hotel Wi-Fi isolation, mobile networks, or the public
internet.

For remote use, run the bridge on a private VPN and point clients at the VPN IP.

## Recommended: Tailscale

1. Install Tailscale on the Windows print PC.
2. Install Tailscale on the Mac, iPhone, or iPad.
3. Sign both devices into the same tailnet.
4. Find the Windows PC's Tailscale IP, usually `100.x.y.z`.
5. Confirm the bridge is reachable:

```powershell
Invoke-WebRequest -UseBasicParsing http://100.x.y.z:8631/
```

## macOS over Tailscale

Add a printer manually:

```text
Protocol: IPP
Address: 100.x.y.z
Queue: /ipp/print
Name: DYMO LabelWriter 4XL
Use: AirPrint or IPP Everywhere if offered
```

Use the Windows PC's Tailscale IP as the address.

## iPhone or iPad over Tailscale

iOS generally expects AirPrint printers to be discovered locally. Over VPN, use
a static AirPrint configuration profile.

Generate the profile on Windows:

```powershell
.\.venv\Scripts\dymo-airprint.exe profile --config .\config.json --host 100.x.y.z --output .\dymo-airprint.mobileconfig
```

Copy or send `dymo-airprint.mobileconfig` to the iPhone or iPad and install it.
Then connect Tailscale and print normally.

## WireGuard or Other VPNs

Any VPN can work if the client can reach:

```text
http://<windows-vpn-ip>:8631/ipp/print
```

For iOS/iPadOS, generate the `.mobileconfig` with the VPN IP:

```powershell
.\.venv\Scripts\dymo-airprint.exe profile --config .\config.json --host <windows-vpn-ip> --output .\dymo-airprint.mobileconfig
```

## What Not To Do

Do not expose the bridge directly to the internet with router port forwarding.

Reasons:

- the bridge does not authenticate clients
- traffic is not encrypted by default
- spool files may contain sensitive labels
- printers are easy targets for nuisance jobs

Use a private VPN instead.
