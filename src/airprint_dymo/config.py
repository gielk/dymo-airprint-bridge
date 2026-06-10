from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class BridgeConfig:
    printer_name: str
    advertised_name: str
    listen_host: str
    port: int
    label_width_in: float
    label_height_in: float
    dpi: int
    media_name: str
    spool_dir: Path
    log_dir: Path
    mdns: bool
    print_rotation: str
    scale_mode: str
    supported_formats: list[str]
    config_path: Path

    @property
    def job_dir(self) -> Path:
        return self.spool_dir / "jobs"

    @property
    def ipp_path(self) -> str:
        return "/ipp/print"

    @property
    def label_pixels(self) -> tuple[int, int]:
        return (
            int(round(self.label_width_in * self.dpi)),
            int(round(self.label_height_in * self.dpi)),
        )


def load_config(path: str | Path) -> BridgeConfig:
    config_path = Path(path).expanduser().resolve()
    data = json.loads(config_path.read_text(encoding="utf-8-sig"))
    base = config_path.parent

    def get(name: str, default: Any = None) -> Any:
        return data[name] if name in data else default

    spool_dir = Path(get("spool_dir", "spool"))
    log_dir = Path(get("log_dir", "logs"))
    if not spool_dir.is_absolute():
        spool_dir = base / spool_dir
    if not log_dir.is_absolute():
        log_dir = base / log_dir

    supported_formats = list(
        get(
            "supported_formats",
            ["application/pdf", "image/png", "image/jpeg", "image/urf"],
        )
    )

    return BridgeConfig(
        printer_name=str(get("printer_name", "DYMO LabelWriter 4XL")),
        advertised_name=str(get("advertised_name", get("printer_name", "DYMO LabelWriter 4XL"))),
        listen_host=str(get("listen_host", "0.0.0.0")),
        port=int(get("port", 8631)),
        label_width_in=float(get("label_width_in", 6.28)),
        label_height_in=float(get("label_height_in", 4.11)),
        dpi=int(get("dpi", 300)),
        media_name=str(get("media_name", "custom_6.28x4.11in")),
        spool_dir=spool_dir,
        log_dir=log_dir,
        mdns=bool(get("mdns", True)),
        print_rotation=str(get("print_rotation", "auto")).lower(),
        scale_mode=str(get("scale_mode", "fit")).lower(),
        supported_formats=supported_formats,
        config_path=config_path,
    )
