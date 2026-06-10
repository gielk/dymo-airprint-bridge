from __future__ import annotations

import logging
import socket
import threading
import time
import uuid
from contextlib import suppress

from .config import BridgeConfig

LOG = logging.getLogger(__name__)


class MdnsAdvertiser:
    def __init__(self, config: BridgeConfig):
        self.config = config
        self._zeroconf = None
        self._infos = []
        self._stop_event = threading.Event()
        self._ptr_thread: threading.Thread | None = None
        self._base_instance = ""

    def start(self) -> None:
        try:
            from zeroconf import ServiceInfo, Zeroconf
        except Exception as exc:
            LOG.warning("Bonjour/mDNS disabled because zeroconf is unavailable: %s", exc)
            return

        addresses = [socket.inet_aton(ip) for ip in local_ipv4_addresses()]
        service_type = "_ipp._tcp.local."
        instance_name = _sanitize_instance(self.config.advertised_name)
        instance = f"{instance_name}.{service_type}"
        self._base_instance = instance
        server_name = f"{socket.gethostname().replace(' ', '-')}.local."
        properties = txt_records(self.config)

        kwargs = {
            "type_": service_type,
            "name": instance,
            "addresses": addresses,
            "port": self.config.port,
            "properties": properties,
            "server": server_name,
        }

        self._zeroconf = Zeroconf()
        self._infos = [ServiceInfo(**kwargs)]
        for info in self._infos:
            self._zeroconf.register_service(info)
        self._stop_event.clear()
        self._ptr_thread = threading.Thread(target=self._broadcast_subtype_ptr_loop, name="airprint-mdns-ptr", daemon=True)
        self._ptr_thread.start()
        LOG.info("Advertised %s on port %s with addresses %s", instance, self.config.port, addresses)

    def stop(self) -> None:
        if not self._zeroconf:
            return
        self._stop_event.set()
        self._broadcast_subtype_ptr(ttl=0)
        if self._ptr_thread is not None:
            self._ptr_thread.join(timeout=2)
        for info in self._infos:
            with suppress(Exception):
                self._zeroconf.unregister_service(info)
        with suppress(Exception):
            self._zeroconf.close()
        self._zeroconf = None
        self._infos = []
        self._ptr_thread = None

    def _broadcast_subtype_ptr_loop(self) -> None:
        self._broadcast_subtype_ptr()
        for _ in range(2):
            if self._stop_event.wait(1):
                return
            self._broadcast_subtype_ptr()
        while not self._stop_event.wait(5):
            self._broadcast_subtype_ptr()

    def _broadcast_subtype_ptr(self, ttl: int = 4500) -> None:
        if self._zeroconf is None or not self._infos:
            return
        try:
            from zeroconf._dns import DNSPointer
            from zeroconf._protocol.outgoing import DNSOutgoing
            from zeroconf.const import _CLASS_IN, _FLAGS_AA, _FLAGS_QR_RESPONSE, _TYPE_PTR
        except Exception:
            return

        universal_type = "_universal._sub._ipp._tcp.local."
        out = DNSOutgoing(_FLAGS_QR_RESPONSE | _FLAGS_AA)
        out.add_answer_at_time(DNSPointer(universal_type, _TYPE_PTR, _CLASS_IN, ttl, self._base_instance, 0.0), 0)
        base_info = self._infos[0]
        if ttl:
            with suppress(Exception):
                out.add_additional_answer(base_info._dns_service(None))
                out.add_additional_answer(base_info._dns_text(None))
                for record in base_info._get_address_and_nsec_records(None):
                    out.add_additional_answer(record)
        with suppress(Exception):
            self._zeroconf.send(out)


def txt_records(config: BridgeConfig) -> dict[str, str]:
    stable_uuid = uuid.uuid5(uuid.NAMESPACE_DNS, f"{socket.gethostname()}:{config.printer_name}")
    pdl = ",".join(fmt for fmt in config.supported_formats if fmt != "application/octet-stream")
    return {
        "txtvers": "1",
        "qtotal": "1",
        "rp": config.ipp_path.lstrip("/"),
        "ty": config.advertised_name,
        "note": "Windows DYMO AirPrint Bridge",
        "product": "(DYMO LabelWriter 4XL)",
        "pdl": pdl,
        "URF": f"CP1,IS1,MT1-2-3-4-5-6,RS{config.dpi},W8,SRGB24,DM1",
        "UUID": str(stable_uuid).upper(),
        "Color": "F",
        "Duplex": "F",
        "Scan": "F",
        "Fax": "F",
        "Binary": "T",
        "Transparent": "T",
        "TLS": "0",
        "adminurl": f"http://{best_local_ip()}:{config.port}/",
        "printer-state": "3",
        "printer-type": "0x801046",
    }


def local_ipv4_addresses() -> list[str]:
    addresses: list[str] = []

    with suppress(Exception):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            addresses.append(sock.getsockname()[0])
        finally:
            sock.close()

    with suppress(Exception):
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            addresses.append(ip)

    unique: list[str] = []
    for ip in addresses:
        if ip.startswith("127.") or ip == "0.0.0.0":
            continue
        if ip not in unique:
            unique.append(ip)
    return unique


def best_local_ip() -> str:
    addresses = local_ipv4_addresses()
    return addresses[0] if addresses else "127.0.0.1"


def _sanitize_instance(name: str) -> str:
    return name.replace(".", "-").strip() or "DYMO LabelWriter 4XL"
