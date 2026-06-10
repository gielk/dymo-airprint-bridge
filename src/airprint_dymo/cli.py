from __future__ import annotations

import argparse
import logging
import platform
import sys
from pathlib import Path

from .config import BridgeConfig, load_config
from .mdns import best_local_ip, local_ipv4_addresses
from .print_backend import WindowsPrintBackend, list_windows_printers, make_test_label, printer_exists
from .profile import generate_mobileconfig
from .server import AirPrintBridge


def main(argv: list[str] | None = None) -> int:
    config_parent = argparse.ArgumentParser(add_help=False)
    config_parent.add_argument("--config", default="config.json", help="Path to config.json")
    subcommand_config_parent = argparse.ArgumentParser(add_help=False)
    subcommand_config_parent.add_argument("--config", default=argparse.SUPPRESS, help="Path to config.json")
    parser = argparse.ArgumentParser(prog="dymo-airprint", parents=[config_parent])
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("serve", parents=[subcommand_config_parent], help="Run the IPP/AirPrint bridge")
    subparsers.add_parser("doctor", parents=[subcommand_config_parent], help="Check local setup")
    subparsers.add_parser("print-test", parents=[subcommand_config_parent], help="Print a configured-size test label")

    profile_parser = subparsers.add_parser(
        "profile",
        parents=[subcommand_config_parent],
        help="Generate an iOS/macOS AirPrint .mobileconfig",
    )
    profile_parser.add_argument("--host", required=True, help="Printer host/IP reachable from the Apple device")
    profile_parser.add_argument("--output", required=True, help="Output .mobileconfig path")
    profile_parser.add_argument("--force-tls", action="store_true", help="Set ForceTLS in the AirPrint profile")

    args = parser.parse_args(argv)
    config = load_config(args.config)

    if args.command == "serve":
        configure_logging(config, console=True)
        AirPrintBridge(config).run()
        return 0
    if args.command == "doctor":
        configure_logging(config, console=False)
        return doctor(config)
    if args.command == "print-test":
        configure_logging(config, console=True)
        return print_test(config)
    if args.command == "profile":
        path = generate_mobileconfig(config, host=args.host, output=args.output, force_tls=args.force_tls)
        print(f"Created {path}")
        print(f"AirPrint host: {args.host}")
        print(f"Resource path: {config.ipp_path}")
        print(f"Port: {config.port}")
        return 0
    return 2


def configure_logging(config: BridgeConfig, console: bool) -> None:
    config.log_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.FileHandler(config.log_dir / "bridge.log", encoding="utf-8"),
    ]
    if console:
        handlers.append(logging.StreamHandler())

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def doctor(config: BridgeConfig) -> int:
    print("DYMO AirPrint Bridge doctor")
    print(f"Config: {config.config_path}")
    print(f"OS: {platform.platform()}")
    print(f"Printer: {config.printer_name}")
    print(f"Advertised name: {config.advertised_name}")
    print(f"IPP URL: http://{best_local_ip()}:{config.port}{config.ipp_path}")
    print(f"Local IPv4 addresses: {', '.join(local_ipv4_addresses()) or 'none'}")
    print(f"Spool: {config.job_dir}")
    print(f"Logs: {config.log_dir / 'bridge.log'}")
    print(f"Supported formats: {', '.join(config.supported_formats)}")

    problems = 0
    printers = list_windows_printers()
    if printers:
        print("Installed Windows printers:")
        for printer in printers:
            marker = "*" if printer == config.printer_name else " "
            print(f" {marker} {printer}")
    else:
        print("Installed Windows printers: not available through pywin32")

    if not printer_exists(config.printer_name):
        print(f"ERROR: Printer {config.printer_name!r} was not found.")
        problems += 1

    try:
        import fitz  # noqa: F401
        from PIL import Image  # noqa: F401
        import zeroconf  # noqa: F401
    except Exception as exc:
        print(f"ERROR: Missing dependency: {exc}")
        problems += 1

    if platform.system() == "Windows":
        try:
            import win32print  # noqa: F401
            import win32ui  # noqa: F401
        except Exception as exc:
            print(f"ERROR: pywin32 printing module missing: {exc}")
            problems += 1

    if problems:
        print(f"Doctor found {problems} problem(s).")
        return 1
    print("Doctor looks good.")
    return 0


def print_test(config: BridgeConfig) -> int:
    config.job_dir.mkdir(parents=True, exist_ok=True)
    image = make_test_label(config)
    output = config.job_dir / "test-label.png"
    image.save(output)
    backend = WindowsPrintBackend(config)
    backend.print_images([image], job_name="DYMO AirPrint test label", copies=1)
    print(f"Printed test label via {config.printer_name}.")
    print(f"Saved copy: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
