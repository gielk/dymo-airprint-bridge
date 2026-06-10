from __future__ import annotations

import dataclasses
import struct
from typing import Any, Iterable

GROUP_OPERATION = 0x01
GROUP_JOB = 0x02
GROUP_END = 0x03
GROUP_PRINTER = 0x04
GROUP_UNSUPPORTED = 0x05

TAG_INTEGER = 0x21
TAG_BOOLEAN = 0x22
TAG_ENUM = 0x23
TAG_OCTET_STRING = 0x30
TAG_DATETIME = 0x31
TAG_RESOLUTION = 0x32
TAG_RANGE = 0x33
TAG_TEXT_WITH_LANGUAGE = 0x35
TAG_NAME_WITH_LANGUAGE = 0x36
TAG_TEXT = 0x41
TAG_NAME = 0x42
TAG_KEYWORD = 0x44
TAG_URI = 0x45
TAG_CHARSET = 0x47
TAG_NATURAL_LANGUAGE = 0x48
TAG_MIME = 0x49

OP_PRINT_JOB = 0x0002
OP_VALIDATE_JOB = 0x0004
OP_CREATE_JOB = 0x0005
OP_SEND_DOCUMENT = 0x0006
OP_CANCEL_JOB = 0x0008
OP_GET_JOB_ATTRIBUTES = 0x0009
OP_GET_JOBS = 0x000A
OP_GET_PRINTER_ATTRIBUTES = 0x000B

STATUS_OK = 0x0000
STATUS_OK_IGNORED_OR_SUBSTITUTED = 0x0001
STATUS_CLIENT_BAD_REQUEST = 0x0400
STATUS_CLIENT_NOT_FOUND = 0x0406
STATUS_CLIENT_FORMAT_NOT_SUPPORTED = 0x040A
STATUS_SERVER_INTERNAL_ERROR = 0x0500
STATUS_SERVER_OPERATION_NOT_SUPPORTED = 0x0501

JOB_PENDING = 3
JOB_PROCESSING = 5
JOB_CANCELED = 7
JOB_ABORTED = 8
JOB_COMPLETED = 9

PRINTER_IDLE = 3
PRINTER_PROCESSING = 4
PRINTER_STOPPED = 5

GROUP_TAGS = {
    GROUP_OPERATION,
    GROUP_JOB,
    GROUP_END,
    GROUP_PRINTER,
    GROUP_UNSUPPORTED,
}


@dataclasses.dataclass(slots=True)
class ParsedAttribute:
    name: str
    tag: int
    values: list[Any]
    group: int


@dataclasses.dataclass(slots=True)
class IppRequest:
    version: tuple[int, int]
    operation_id: int
    request_id: int
    attributes: dict[str, ParsedAttribute]
    document: bytes

    def values(self, name: str) -> list[Any]:
        attr = self.attributes.get(name)
        return [] if attr is None else attr.values

    def first(self, name: str, default: Any = None) -> Any:
        values = self.values(name)
        return values[0] if values else default


@dataclasses.dataclass(slots=True)
class ResponseAttribute:
    tag: int
    name: str
    values: list[Any]


def operation_name(operation_id: int) -> str:
    names = {
        OP_PRINT_JOB: "Print-Job",
        OP_VALIDATE_JOB: "Validate-Job",
        OP_CREATE_JOB: "Create-Job",
        OP_SEND_DOCUMENT: "Send-Document",
        OP_CANCEL_JOB: "Cancel-Job",
        OP_GET_JOB_ATTRIBUTES: "Get-Job-Attributes",
        OP_GET_JOBS: "Get-Jobs",
        OP_GET_PRINTER_ATTRIBUTES: "Get-Printer-Attributes",
    }
    return names.get(operation_id, f"0x{operation_id:04x}")


def parse_request(data: bytes) -> IppRequest:
    if len(data) < 8:
        raise ValueError("IPP payload is shorter than the fixed header")

    major, minor = data[0], data[1]
    operation_id, request_id = struct.unpack_from(">HI", data, 2)
    pos = 8
    current_group = GROUP_OPERATION
    last_name: str | None = None
    attributes: dict[str, ParsedAttribute] = {}

    while pos < len(data):
        tag = data[pos]
        pos += 1

        if tag == GROUP_END:
            break

        if tag in GROUP_TAGS:
            current_group = tag
            last_name = None
            continue

        if pos + 2 > len(data):
            raise ValueError("IPP attribute name length is truncated")
        name_len = struct.unpack_from(">H", data, pos)[0]
        pos += 2

        if pos + name_len > len(data):
            raise ValueError("IPP attribute name is truncated")
        if name_len:
            name = data[pos : pos + name_len].decode("utf-8", errors="replace")
            last_name = name
        elif last_name is not None:
            name = last_name
        else:
            name = ""
        pos += name_len

        if pos + 2 > len(data):
            raise ValueError("IPP attribute value length is truncated")
        value_len = struct.unpack_from(">H", data, pos)[0]
        pos += 2

        if pos + value_len > len(data):
            raise ValueError(f"IPP attribute {name!r} value is truncated")
        raw_value = data[pos : pos + value_len]
        pos += value_len

        value = decode_value(tag, raw_value)
        if name not in attributes:
            attributes[name] = ParsedAttribute(name=name, tag=tag, values=[], group=current_group)
        attributes[name].values.append(value)

    return IppRequest(
        version=(major, minor),
        operation_id=operation_id,
        request_id=request_id,
        attributes=attributes,
        document=data[pos:],
    )


def decode_value(tag: int, raw: bytes) -> Any:
    if tag in {
        TAG_TEXT,
        TAG_NAME,
        TAG_KEYWORD,
        TAG_URI,
        TAG_CHARSET,
        TAG_NATURAL_LANGUAGE,
        TAG_MIME,
    }:
        return raw.decode("utf-8", errors="replace")
    if tag in {TAG_INTEGER, TAG_ENUM} and len(raw) == 4:
        return struct.unpack(">i", raw)[0]
    if tag == TAG_BOOLEAN and len(raw) == 1:
        return raw != b"\x00"
    if tag == TAG_RANGE and len(raw) == 8:
        return struct.unpack(">ii", raw)
    if tag == TAG_RESOLUTION and len(raw) == 9:
        xres, yres, units = struct.unpack(">iiB", raw)
        return (xres, yres, units)
    return raw


class IppResponseBuilder:
    def __init__(self, request_id: int, status_code: int = STATUS_OK, version: tuple[int, int] = (2, 0)):
        self.request_id = request_id
        self.status_code = status_code
        self.version = version
        self._groups: list[tuple[int, list[ResponseAttribute]]] = []
        self.add_group(
            GROUP_OPERATION,
            [
                attr(TAG_CHARSET, "attributes-charset", "utf-8"),
                attr(TAG_NATURAL_LANGUAGE, "attributes-natural-language", "en"),
            ],
        )

    def add_group(self, group: int, attributes: Iterable[ResponseAttribute]) -> None:
        attrs = list(attributes)
        if attrs:
            self._groups.append((group, attrs))

    def bytes(self) -> bytes:
        out = bytearray()
        out.extend(bytes([self.version[0], self.version[1]]))
        out.extend(struct.pack(">HI", self.status_code, self.request_id))
        for group, attributes in self._groups:
            out.append(group)
            for attribute in attributes:
                out.extend(encode_attribute(attribute))
        out.append(GROUP_END)
        return bytes(out)


def attr(tag: int, name: str, values: Any) -> ResponseAttribute:
    if isinstance(values, (list, tuple)) and tag != TAG_RANGE and not _is_resolution_tuple(tag, values):
        vals = list(values)
    else:
        vals = [values]
    return ResponseAttribute(tag=tag, name=name, values=vals)


def encode_attribute(attribute: ResponseAttribute) -> bytes:
    out = bytearray()
    for index, value in enumerate(attribute.values):
        name_bytes = attribute.name.encode("utf-8") if index == 0 else b""
        value_bytes = encode_value(attribute.tag, value)
        out.append(attribute.tag)
        out.extend(struct.pack(">H", len(name_bytes)))
        out.extend(name_bytes)
        out.extend(struct.pack(">H", len(value_bytes)))
        out.extend(value_bytes)
    return bytes(out)


def encode_value(tag: int, value: Any) -> bytes:
    if tag in {
        TAG_TEXT,
        TAG_NAME,
        TAG_KEYWORD,
        TAG_URI,
        TAG_CHARSET,
        TAG_NATURAL_LANGUAGE,
        TAG_MIME,
    }:
        return str(value).encode("utf-8")
    if tag in {TAG_INTEGER, TAG_ENUM}:
        return struct.pack(">i", int(value))
    if tag == TAG_BOOLEAN:
        return b"\x01" if bool(value) else b"\x00"
    if tag == TAG_RANGE:
        low, high = value
        return struct.pack(">ii", int(low), int(high))
    if tag == TAG_RESOLUTION:
        xres, yres, units = value
        return struct.pack(">iiB", int(xres), int(yres), int(units))
    if isinstance(value, bytes):
        return value
    return str(value).encode("utf-8")


def _is_resolution_tuple(tag: int, value: Any) -> bool:
    return tag == TAG_RESOLUTION and isinstance(value, tuple) and len(value) == 3

