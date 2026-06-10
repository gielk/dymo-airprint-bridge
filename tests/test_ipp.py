from __future__ import annotations

import struct

from airprint_dymo.config import BridgeConfig
from airprint_dymo.ipp import (
    GROUP_END,
    GROUP_OPERATION,
    OP_GET_PRINTER_ATTRIBUTES,
    STATUS_OK,
    TAG_CHARSET,
    TAG_NATURAL_LANGUAGE,
    TAG_URI,
    attr,
    encode_attribute,
    parse_request,
)
from airprint_dymo.server import AirPrintBridge


def test_parse_get_printer_attributes_request() -> None:
    payload = bytearray(b"\x02\x00")
    payload.extend(struct.pack(">HI", OP_GET_PRINTER_ATTRIBUTES, 42))
    payload.append(GROUP_OPERATION)
    payload.extend(encode_attribute(attr(TAG_CHARSET, "attributes-charset", "utf-8")))
    payload.extend(encode_attribute(attr(TAG_NATURAL_LANGUAGE, "attributes-natural-language", "en")))
    payload.extend(encode_attribute(attr(TAG_URI, "printer-uri", "ipp://printer.local/ipp/print")))
    payload.append(GROUP_END)

    request = parse_request(bytes(payload))

    assert request.version == (2, 0)
    assert request.operation_id == OP_GET_PRINTER_ATTRIBUTES
    assert request.request_id == 42
    assert request.first("printer-uri") == "ipp://printer.local/ipp/print"
    assert request.document == b""


def test_get_printer_attributes_response(tmp_path) -> None:
    config = BridgeConfig(
        printer_name="DYMO LabelWriter 4XL",
        advertised_name="DYMO Test",
        listen_host="127.0.0.1",
        port=8631,
        label_width_in=6.28,
        label_height_in=4.11,
        dpi=300,
        media_name="custom_6.28x4.11in",
        spool_dir=tmp_path / "spool",
        log_dir=tmp_path / "logs",
        mdns=False,
        print_rotation="auto",
        scale_mode="fit",
        supported_formats=["application/pdf", "image/png", "image/jpeg", "image/urf"],
        config_path=tmp_path / "config.json",
    )
    bridge = AirPrintBridge(config)

    payload = bytearray(b"\x02\x00")
    payload.extend(struct.pack(">HI", OP_GET_PRINTER_ATTRIBUTES, 7))
    payload.append(GROUP_OPERATION)
    payload.extend(encode_attribute(attr(TAG_CHARSET, "attributes-charset", "utf-8")))
    payload.extend(encode_attribute(attr(TAG_NATURAL_LANGUAGE, "attributes-natural-language", "en")))
    payload.append(GROUP_END)
    request = parse_request(bytes(payload))

    response = bridge.handle_ipp(request, host_header="127.0.0.1:8631")

    assert struct.unpack_from(">H", response, 2)[0] == STATUS_OK
    parsed = parse_request(response)
    assert parsed.first("printer-name") == "DYMO Test"
    assert "application/pdf" in parsed.values("document-format-supported")
    assert "image/urf" in parsed.values("document-format-supported")
