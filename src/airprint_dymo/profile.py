from __future__ import annotations

import plistlib
import uuid
from pathlib import Path

from .config import BridgeConfig


def generate_mobileconfig(config: BridgeConfig, host: str, output: str | Path, force_tls: bool = False) -> Path:
    output_path = Path(output).expanduser().resolve()
    root_uuid = str(uuid.uuid4()).upper()
    payload_uuid = str(uuid.uuid4()).upper()
    identifier_root = "local.dymo-airprint-bridge"

    profile = {
        "PayloadContent": [
            {
                "AirPrint": [
                    {
                        "IPAddress": host,
                        "ResourcePath": config.ipp_path,
                        "Port": int(config.port),
                        "ForceTLS": bool(force_tls),
                    }
                ],
                "PayloadDisplayName": config.advertised_name,
                "PayloadIdentifier": f"{identifier_root}.airprint.{payload_uuid}",
                "PayloadType": "com.apple.airprint",
                "PayloadUUID": payload_uuid,
                "PayloadVersion": 1,
            }
        ],
        "PayloadDisplayName": f"{config.advertised_name} AirPrint",
        "PayloadIdentifier": f"{identifier_root}.{root_uuid}",
        "PayloadOrganization": "DYMO AirPrint Bridge",
        "PayloadRemovalDisallowed": False,
        "PayloadType": "Configuration",
        "PayloadUUID": root_uuid,
        "PayloadVersion": 1,
    }

    output_path.write_bytes(plistlib.dumps(profile, sort_keys=False))
    return output_path

