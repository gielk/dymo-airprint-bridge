from __future__ import annotations

import gzip
import struct
from dataclasses import dataclass

from PIL import Image


@dataclass(slots=True)
class UrfPage:
    image: Image.Image
    bpp: int
    colorspace: int
    duplex: int
    quality: int
    dpi: int


class UrfDecodeError(ValueError):
    pass


def decode_urf(data: bytes) -> list[UrfPage]:
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)

    if len(data) < 12 or not data.startswith(b"UNIRAST"):
        raise UrfDecodeError("Apple Raster data does not start with UNIRAST")

    page_count = struct.unpack_from(">I", data, 8)[0]
    pos = 12
    pages: list[UrfPage] = []

    while pos < len(data):
        if len(data) - pos < 32:
            raise UrfDecodeError("Truncated Apple Raster page header")

        bpp, colorspace, duplex, quality = data[pos : pos + 4]
        unknown0, unknown1, width, height, dpi, unknown2, unknown3 = struct.unpack_from(
            ">IIIIIII", data, pos + 4
        )
        pos += 32

        if width <= 0 or height <= 0:
            raise UrfDecodeError("Apple Raster page has invalid dimensions")
        if bpp not in {8, 24, 32}:
            raise UrfDecodeError(f"Unsupported Apple Raster bit depth: {bpp}")

        pixel_size = bpp // 8
        rows: list[bytes] = []
        line = 0
        while line < height:
            if pos >= len(data):
                raise UrfDecodeError("Truncated Apple Raster line repeat")

            repeat = data[pos] + 1
            pos += 1
            row = bytearray([0xFF] * (width * pixel_size))
            x = 0

            while x < width:
                if pos >= len(data):
                    raise UrfDecodeError("Truncated Apple Raster PackBits code")

                code = struct.unpack("b", data[pos : pos + 1])[0]
                pos += 1

                if code == -128:
                    x = width
                    break

                if code >= 0:
                    count = code + 1
                    if pos + pixel_size > len(data):
                        raise UrfDecodeError("Truncated Apple Raster repeated pixel")
                    pixel = data[pos : pos + pixel_size]
                    pos += pixel_size
                    for _ in range(count):
                        if x >= width:
                            break
                        start = x * pixel_size
                        row[start : start + pixel_size] = pixel
                        x += 1
                    continue

                count = -code + 1
                needed = count * pixel_size
                if pos + needed > len(data):
                    raise UrfDecodeError("Truncated Apple Raster literal run")
                literal = data[pos : pos + needed]
                pos += needed
                pixels_to_copy = min(count, width - x)
                row[x * pixel_size : (x + pixels_to_copy) * pixel_size] = literal[
                    : pixels_to_copy * pixel_size
                ]
                x += pixels_to_copy

            for _ in range(repeat):
                if line >= height:
                    break
                rows.append(bytes(row))
                line += 1

        raw = b"".join(rows)
        if bpp == 8:
            image = Image.frombytes("L", (width, height), raw).convert("RGB")
        elif bpp == 24:
            image = Image.frombytes("RGB", (width, height), raw)
        else:
            image = Image.frombytes("RGBA", (width, height), raw).convert("RGB")

        pages.append(
            UrfPage(
                image=image,
                bpp=bpp,
                colorspace=colorspace,
                duplex=duplex,
                quality=quality,
                dpi=dpi,
            )
        )

        if page_count and len(pages) >= page_count:
            break

    return pages

