from __future__ import annotations

import gzip
import struct

from airprint_dymo.urf import decode_urf


def make_tiny_urf() -> bytes:
    data = bytearray()
    data.extend(b"UNIRAST\0")
    data.extend(struct.pack(">I", 1))
    data.extend(bytes([8, 0, 0, 0]))
    data.extend(struct.pack(">IIIIIII", 0, 0, 2, 2, 300, 0, 0))
    data.extend(b"\x00\xff\x00\xff")
    data.extend(b"\x00\xff\x80\x40")
    return bytes(data)


def test_decode_tiny_urf() -> None:
    pages = decode_urf(make_tiny_urf())

    assert len(pages) == 1
    image = pages[0].image
    assert image.size == (2, 2)
    assert image.getpixel((0, 0)) == (0, 0, 0)
    assert image.getpixel((1, 0)) == (255, 255, 255)
    assert image.getpixel((0, 1)) == (128, 128, 128)
    assert image.getpixel((1, 1)) == (64, 64, 64)


def test_decode_gzipped_urf() -> None:
    pages = decode_urf(gzip.compress(make_tiny_urf()))
    assert pages[0].image.size == (2, 2)

