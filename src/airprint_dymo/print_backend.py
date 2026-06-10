from __future__ import annotations

import platform
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont, ImageSequence

from .config import BridgeConfig
from .urf import decode_urf


class PrintBackendError(RuntimeError):
    pass


class WindowsPrintBackend:
    def __init__(self, config: BridgeConfig):
        self.config = config

    def print_document(self, path: Path, document_format: str, job_name: str, copies: int = 1) -> None:
        pages = self.render_document(path, document_format)
        if not pages:
            raise PrintBackendError("No printable pages were produced")
        self.print_images(pages, job_name=job_name, copies=max(1, copies))

    def render_document(self, path: Path, document_format: str) -> list[Image.Image]:
        fmt = document_format.lower()
        if fmt == "application/pdf":
            return self._render_pdf(path)
        if fmt in {"image/png", "image/jpeg", "image/jpg"}:
            return self._render_pillow_image(path)
        if fmt == "image/urf":
            pages = decode_urf(path.read_bytes())
            return [page.image for page in pages]
        if fmt == "application/octet-stream":
            return self._render_autodetected(path)
        raise PrintBackendError(f"Unsupported document format: {document_format}")

    def print_images(self, images: Iterable[Image.Image], job_name: str, copies: int = 1) -> None:
        if platform.system() != "Windows":
            raise PrintBackendError("Windows printing backend can only run on Windows")

        try:
            import win32con
            import win32ui
            from PIL import ImageWin
        except Exception as exc:  # pragma: no cover - depends on Windows pywin32
            raise PrintBackendError(f"Windows printing dependencies are missing: {exc}") from exc

        dc = win32ui.CreateDC()
        try:
            dc.CreatePrinterDC(self.config.printer_name)
        except Exception as exc:
            raise PrintBackendError(f"Could not open printer {self.config.printer_name!r}: {exc}") from exc

        try:
            printable_width = int(dc.GetDeviceCaps(win32con.HORZRES))
            printable_height = int(dc.GetDeviceCaps(win32con.VERTRES))
            offset_x = int(dc.GetDeviceCaps(win32con.PHYSICALOFFSETX))
            offset_y = int(dc.GetDeviceCaps(win32con.PHYSICALOFFSETY))
            if printable_width <= 0 or printable_height <= 0:
                printable_width, printable_height = self.config.label_pixels
                offset_x = 0
                offset_y = 0

            pages = list(images)
            dc.StartDoc(job_name[:255] or "DYMO label")
            try:
                for _ in range(max(1, copies)):
                    for image in pages:
                        prepared = prepare_for_print(
                            image,
                            printable_width,
                            printable_height,
                            rotation=self.config.print_rotation,
                            scale_mode=self.config.scale_mode,
                        )
                        dc.StartPage()
                        dib = ImageWin.Dib(prepared)
                        dib.draw(
                            dc.GetHandleOutput(),
                            (
                                offset_x,
                                offset_y,
                                offset_x + printable_width,
                                offset_y + printable_height,
                            ),
                        )
                        dc.EndPage()
            except Exception:
                dc.AbortDoc()
                raise
            else:
                dc.EndDoc()
        finally:
            dc.DeleteDC()

    def _render_pdf(self, path: Path) -> list[Image.Image]:
        try:
            import fitz
        except Exception as exc:  # pragma: no cover - depends on optional package
            raise PrintBackendError(f"PyMuPDF is missing: {exc}") from exc

        pages: list[Image.Image] = []
        zoom = self.config.dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        with fitz.open(path) as doc:
            for page in doc:
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                pages.append(image)
        return pages

    def _render_pillow_image(self, path: Path) -> list[Image.Image]:
        pages: list[Image.Image] = []
        with Image.open(path) as image:
            for frame in ImageSequence.Iterator(image):
                pages.append(flatten_to_rgb(frame.copy()))
        return pages

    def _render_autodetected(self, path: Path) -> list[Image.Image]:
        data = path.read_bytes()
        if data.startswith(b"%PDF"):
            return self._render_pdf(path)
        if data.startswith(b"UNIRAST") or data.startswith(b"\x1f\x8b"):
            return [page.image for page in decode_urf(data)]
        try:
            return self._render_pillow_image(path)
        except Exception as exc:
            raise PrintBackendError("Could not autodetect printable document format") from exc


def flatten_to_rgb(image: Image.Image) -> Image.Image:
    if image.mode == "RGB":
        return image
    if image.mode in {"RGBA", "LA"} or ("transparency" in image.info):
        background = Image.new("RGB", image.size, "white")
        rgba = image.convert("RGBA")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def prepare_for_print(
    image: Image.Image,
    target_width: int,
    target_height: int,
    rotation: str = "auto",
    scale_mode: str = "fit",
) -> Image.Image:
    image = flatten_to_rgb(image)

    if rotation == "90":
        image = image.rotate(90, expand=True)
    elif rotation == "270":
        image = image.rotate(270, expand=True)
    elif rotation == "auto":
        target_ratio = target_width / target_height
        current_delta = abs((image.width / image.height) - target_ratio)
        rotated_delta = abs((image.height / image.width) - target_ratio)
        if rotated_delta + 0.05 < current_delta:
            image = image.rotate(90, expand=True)

    if scale_mode == "stretch":
        return image.resize((target_width, target_height), Image.Resampling.LANCZOS)

    image_ratio = image.width / image.height
    target_ratio = target_width / target_height
    if scale_mode == "fill":
        scale = target_height / image.height if image_ratio > target_ratio else target_width / image.width
    else:
        scale = target_width / image.width if image_ratio > target_ratio else target_height / image.height

    new_width = max(1, int(round(image.width * scale)))
    new_height = max(1, int(round(image.height * scale)))
    resized = image.resize((new_width, new_height), Image.Resampling.LANCZOS)

    if scale_mode == "fill":
        left = max(0, (new_width - target_width) // 2)
        top = max(0, (new_height - target_height) // 2)
        return resized.crop((left, top, left + target_width, top + target_height))

    canvas = Image.new("RGB", (target_width, target_height), "white")
    canvas.paste(resized, ((target_width - new_width) // 2, (target_height - new_height) // 2))
    return canvas


def list_windows_printers() -> list[str]:
    if platform.system() != "Windows":
        return []
    try:
        import win32print
    except Exception:
        return []

    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    printers = win32print.EnumPrinters(flags, None, 2)
    names: list[str] = []
    for printer in printers:
        if isinstance(printer, dict):
            name = printer.get("pPrinterName")
        else:
            name = printer[2] if len(printer) > 2 else None
        if name:
            names.append(str(name))
    return sorted(names, key=str.lower)


def printer_exists(name: str) -> bool:
    return name in list_windows_printers()


def make_test_label(config: BridgeConfig) -> Image.Image:
    width, height = config.label_pixels
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    border = max(6, config.dpi // 25)
    draw.rectangle((border, border, width - border, height - border), outline="black", width=border)

    title_font = _font(config.dpi // 4)
    body_font = _font(config.dpi // 8)
    draw.text((width * 0.08, height * 0.12), "DYMO AirPrint", fill="black", font=title_font)
    draw.text((width * 0.08, height * 0.25), "Test label", fill="black", font=body_font)
    draw.text((width * 0.08, height * 0.34), config.printer_name, fill="black", font=body_font)
    draw.line((width * 0.08, height * 0.48, width * 0.92, height * 0.48), fill="black", width=border)
    label_size = f"{config.label_width_in:g} x {config.label_height_in:g} inch"
    draw.text((width * 0.08, height * 0.55), label_size, fill="black", font=body_font)
    draw.text((width * 0.08, height * 0.64), f"{config.dpi} DPI", fill="black", font=body_font)
    return image


def _font(size: int) -> ImageFont.ImageFont:
    for font in ("arial.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(font, size=size)
        except OSError:
            pass
    return ImageFont.load_default()
