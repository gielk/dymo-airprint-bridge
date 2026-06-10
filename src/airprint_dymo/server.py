from __future__ import annotations

import gzip
import logging
import mimetypes
import threading
import time
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .config import BridgeConfig
from .ipp import (
    GROUP_JOB,
    GROUP_PRINTER,
    JOB_ABORTED,
    JOB_CANCELED,
    JOB_COMPLETED,
    JOB_PENDING,
    JOB_PROCESSING,
    OP_CANCEL_JOB,
    OP_CREATE_JOB,
    OP_GET_JOB_ATTRIBUTES,
    OP_GET_JOBS,
    OP_GET_PRINTER_ATTRIBUTES,
    OP_PRINT_JOB,
    OP_SEND_DOCUMENT,
    OP_VALIDATE_JOB,
    PRINTER_IDLE,
    PRINTER_PROCESSING,
    STATUS_CLIENT_BAD_REQUEST,
    STATUS_CLIENT_FORMAT_NOT_SUPPORTED,
    STATUS_CLIENT_NOT_FOUND,
    STATUS_OK,
    STATUS_SERVER_INTERNAL_ERROR,
    STATUS_SERVER_OPERATION_NOT_SUPPORTED,
    TAG_BOOLEAN,
    TAG_CHARSET,
    TAG_ENUM,
    TAG_INTEGER,
    TAG_KEYWORD,
    TAG_MIME,
    TAG_NAME,
    TAG_NATURAL_LANGUAGE,
    TAG_RANGE,
    TAG_RESOLUTION,
    TAG_TEXT,
    TAG_URI,
    IppRequest,
    IppResponseBuilder,
    attr,
    operation_name,
    parse_request,
)
from .mdns import MdnsAdvertiser, best_local_ip
from .print_backend import PrintBackendError, WindowsPrintBackend

LOG = logging.getLogger(__name__)


@dataclass(slots=True)
class Job:
    id: int
    name: str
    owner: str
    document_format: str
    path: Path | None = None
    state: int = JOB_PENDING
    state_reasons: str = "none"
    created_at: float = field(default_factory=time.time)
    completed_at: float | None = None
    error: str | None = None

    @property
    def uri(self) -> str:
        return f"ipp://localhost/jobs/{self.id}"


class AirPrintBridge:
    def __init__(self, config: BridgeConfig):
        self.config = config
        self.backend = WindowsPrintBackend(config)
        self.mdns = MdnsAdvertiser(config)
        self._lock = threading.Lock()
        self._next_job_id = 1
        self._jobs: dict[int, Job] = {}

    def run(self) -> None:
        self.config.job_dir.mkdir(parents=True, exist_ok=True)
        self.config.log_dir.mkdir(parents=True, exist_ok=True)

        server = BridgeHTTPServer((self.config.listen_host, self.config.port), BridgeRequestHandler, self)
        if self.config.mdns:
            self.mdns.start()

        LOG.info("Serving IPP on http://%s:%s%s", self.config.listen_host, self.config.port, self.config.ipp_path)
        try:
            server.serve_forever(poll_interval=0.5)
        finally:
            self.mdns.stop()
            server.server_close()

    def handle_ipp(self, request: IppRequest, host_header: str | None = None) -> bytes:
        LOG.info("IPP %s request_id=%s", operation_name(request.operation_id), request.request_id)
        try:
            if request.operation_id == OP_GET_PRINTER_ATTRIBUTES:
                return self._printer_attributes_response(request, host_header=host_header)
            if request.operation_id == OP_VALIDATE_JOB:
                return self._validate_job_response(request)
            if request.operation_id == OP_PRINT_JOB:
                return self._print_job_response(request)
            if request.operation_id == OP_CREATE_JOB:
                return self._create_job_response(request)
            if request.operation_id == OP_SEND_DOCUMENT:
                return self._send_document_response(request)
            if request.operation_id == OP_GET_JOB_ATTRIBUTES:
                return self._job_attributes_response(request)
            if request.operation_id == OP_GET_JOBS:
                return self._jobs_response(request)
            if request.operation_id == OP_CANCEL_JOB:
                return self._cancel_job_response(request)
            return self._status_only(request, STATUS_SERVER_OPERATION_NOT_SUPPORTED)
        except Exception as exc:
            LOG.exception("IPP request failed: %s", exc)
            return self._status_only(request, STATUS_SERVER_INTERNAL_ERROR)

    def _printer_attributes_response(self, request: IppRequest, host_header: str | None = None) -> bytes:
        response = IppResponseBuilder(request.request_id, STATUS_OK, version=request.version)
        response.add_group(GROUP_PRINTER, self._printer_attributes(host_header=host_header))
        return response.bytes()

    def _validate_job_response(self, request: IppRequest) -> bytes:
        document = decompress_document_if_needed(request)
        document_format = detect_document_format(request.first("document-format"), document)
        if document_format not in self.config.supported_formats:
            return self._status_only(request, STATUS_CLIENT_FORMAT_NOT_SUPPORTED)
        return self._status_only(request, STATUS_OK)

    def _print_job_response(self, request: IppRequest) -> bytes:
        document = decompress_document_if_needed(request)
        if not document:
            return self._status_only(request, STATUS_CLIENT_BAD_REQUEST)
        document_format = detect_document_format(request.first("document-format"), document)
        if document_format not in self.config.supported_formats:
            return self._status_only(request, STATUS_CLIENT_FORMAT_NOT_SUPPORTED)
        job = self._new_job_from_request(request, document_format=document_format)
        self._store_and_print(job, document, copies=_copies(request))
        return self._single_job_response(request, job)

    def _create_job_response(self, request: IppRequest) -> bytes:
        job = self._new_job_from_request(request, document_format="application/octet-stream")
        return self._single_job_response(request, job)

    def _send_document_response(self, request: IppRequest) -> bytes:
        job_id = int(request.first("job-id", 0) or 0)
        job = self._jobs.get(job_id)
        if job is None:
            return self._status_only(request, STATUS_CLIENT_NOT_FOUND)
        document = decompress_document_if_needed(request)
        if not document:
            return self._status_only(request, STATUS_CLIENT_BAD_REQUEST)
        job.document_format = detect_document_format(request.first("document-format"), document)
        if job.document_format not in self.config.supported_formats:
            return self._status_only(request, STATUS_CLIENT_FORMAT_NOT_SUPPORTED)
        self._store_and_print(job, document, copies=_copies(request))
        return self._single_job_response(request, job)

    def _job_attributes_response(self, request: IppRequest) -> bytes:
        job = self._lookup_job(request)
        if job is None:
            return self._status_only(request, STATUS_CLIENT_NOT_FOUND)
        return self._single_job_response(request, job)

    def _jobs_response(self, request: IppRequest) -> bytes:
        response = IppResponseBuilder(request.request_id, STATUS_OK, version=request.version)
        with self._lock:
            jobs = list(self._jobs.values())[-20:]
        for job in jobs:
            response.add_group(GROUP_JOB, self._job_attributes(job))
        return response.bytes()

    def _cancel_job_response(self, request: IppRequest) -> bytes:
        job = self._lookup_job(request)
        if job is None:
            return self._status_only(request, STATUS_CLIENT_NOT_FOUND)
        if job.state in {JOB_PENDING, JOB_PROCESSING}:
            job.state = JOB_CANCELED
            job.state_reasons = "job-canceled-by-user"
        return self._single_job_response(request, job)

    def _new_job_from_request(self, request: IppRequest, document_format: str | None = None) -> Job:
        with self._lock:
            job_id = self._next_job_id
            self._next_job_id += 1

        fmt = document_format or detect_document_format(request.first("document-format"), request.document)
        job = Job(
            id=job_id,
            name=str(request.first("job-name", f"DYMO job {job_id}")),
            owner=str(request.first("requesting-user-name", "unknown")),
            document_format=fmt,
        )
        with self._lock:
            self._jobs[job_id] = job
        return job

    def _store_and_print(self, job: Job, document: bytes, copies: int = 1) -> None:
        if job.document_format not in self.config.supported_formats:
            job.state = JOB_ABORTED
            job.state_reasons = "document-format-error"
            job.error = f"Unsupported document format: {job.document_format}"
            return

        suffix = suffix_for_format(job.document_format, document)
        safe_name = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in job.name)[:80]
        path = self.config.job_dir / f"{job.id:06d}-{safe_name}{suffix}"
        path.write_bytes(document)
        job.path = path
        job.state = JOB_PROCESSING
        job.state_reasons = "job-printing"

        try:
            self.backend.print_document(path, job.document_format, job.name, copies=copies)
        except PrintBackendError as exc:
            job.state = JOB_ABORTED
            job.state_reasons = "aborted-by-system"
            job.error = str(exc)
            LOG.error("Job %s failed: %s", job.id, exc)
        else:
            job.state = JOB_COMPLETED
            job.state_reasons = "none"
            job.completed_at = time.time()
            LOG.info("Job %s printed successfully", job.id)

    def _single_job_response(self, request: IppRequest, job: Job) -> bytes:
        response = IppResponseBuilder(request.request_id, STATUS_OK, version=request.version)
        response.add_group(GROUP_JOB, self._job_attributes(job))
        return response.bytes()

    def _status_only(self, request: IppRequest, status: int) -> bytes:
        return IppResponseBuilder(request.request_id, status, version=request.version).bytes()

    def _lookup_job(self, request: IppRequest) -> Job | None:
        job_id = request.first("job-id")
        if job_id is None:
            uri = str(request.first("job-uri", ""))
            try:
                job_id = int(uri.rstrip("/").split("/")[-1])
            except ValueError:
                return None
        return self._jobs.get(int(job_id))

    def _printer_attributes(self, host_header: str | None = None) -> list[Any]:
        host = host_header or f"{best_local_ip()}:{self.config.port}"
        http_uri = f"http://{host}{self.config.ipp_path}"
        ipp_uri = f"ipp://{host}{self.config.ipp_path}"
        queued = sum(1 for job in self._jobs.values() if job.state in {JOB_PENDING, JOB_PROCESSING})
        printer_state = PRINTER_PROCESSING if queued else PRINTER_IDLE
        return [
            attr(TAG_URI, "printer-uri-supported", [ipp_uri, http_uri]),
            attr(TAG_KEYWORD, "uri-authentication-supported", "none"),
            attr(TAG_KEYWORD, "uri-security-supported", "none"),
            attr(TAG_NAME, "printer-name", self.config.advertised_name),
            attr(TAG_TEXT, "printer-info", "DYMO LabelWriter 4XL via Windows AirPrint Bridge"),
            attr(TAG_TEXT, "printer-make-and-model", "DYMO LabelWriter 4XL"),
            attr(TAG_TEXT, "printer-device-id", "MFG:DYMO;MDL:LabelWriter 4XL;CMD:PDF,URF,JPEG,PNG;"),
            attr(TAG_ENUM, "printer-state", printer_state),
            attr(TAG_KEYWORD, "printer-state-reasons", "none"),
            attr(TAG_BOOLEAN, "printer-is-accepting-jobs", True),
            attr(TAG_INTEGER, "queued-job-count", queued),
            attr(
                TAG_ENUM,
                "operations-supported",
                [
                    OP_PRINT_JOB,
                    OP_VALIDATE_JOB,
                    OP_CREATE_JOB,
                    OP_SEND_DOCUMENT,
                    OP_CANCEL_JOB,
                    OP_GET_JOB_ATTRIBUTES,
                    OP_GET_JOBS,
                    OP_GET_PRINTER_ATTRIBUTES,
                ],
            ),
            attr(TAG_KEYWORD, "ipp-versions-supported", ["1.1", "2.0"]),
            attr(TAG_CHARSET, "charset-supported", "utf-8"),
            attr(TAG_NATURAL_LANGUAGE, "natural-language-configured", "en"),
            attr(TAG_NATURAL_LANGUAGE, "generated-natural-language-supported", "en"),
            attr(TAG_MIME, "document-format-default", "application/pdf"),
            attr(TAG_MIME, "document-format-supported", self.config.supported_formats),
            attr(TAG_KEYWORD, "compression-default", "none"),
            attr(TAG_KEYWORD, "compression-supported", ["none", "gzip"]),
            attr(TAG_KEYWORD, "pdl-override-supported", "not-attempted"),
            attr(TAG_BOOLEAN, "multiple-document-jobs-supported", False),
            attr(TAG_BOOLEAN, "color-supported", False),
            attr(TAG_INTEGER, "copies-default", 1),
            attr(TAG_RANGE, "copies-supported", (1, 99)),
            attr(TAG_KEYWORD, "media-default", self.config.media_name),
            attr(
                TAG_KEYWORD,
                "media-supported",
                unique_keywords([self.config.media_name, "custom_6.28x4.11in", "na_index-4x6_4x6in"]),
            ),
            attr(TAG_KEYWORD, "media-ready", self.config.media_name),
            attr(TAG_ENUM, "orientation-requested-default", 3),
            attr(TAG_ENUM, "orientation-requested-supported", [3, 4, 5, 6]),
            attr(TAG_KEYWORD, "sides-default", "one-sided"),
            attr(TAG_KEYWORD, "sides-supported", "one-sided"),
            attr(TAG_ENUM, "finishings-supported", 3),
            attr(TAG_ENUM, "print-quality-default", 4),
            attr(TAG_ENUM, "print-quality-supported", [3, 4, 5]),
            attr(TAG_RESOLUTION, "printer-resolution-default", (self.config.dpi, self.config.dpi, 3)),
            attr(TAG_RESOLUTION, "printer-resolution-supported", [(self.config.dpi, self.config.dpi, 3)]),
            attr(TAG_KEYWORD, "urf-supported", ["CP1", "IS1", "MT1", f"RS{self.config.dpi}", "W8", "SRGB24", "DM1"]),
            attr(TAG_KEYWORD, "print-color-mode-default", "monochrome"),
            attr(TAG_KEYWORD, "print-color-mode-supported", ["monochrome", "bi-level"]),
            attr(TAG_KEYWORD, "print-scaling-default", self.config.scale_mode),
            attr(TAG_KEYWORD, "print-scaling-supported", ["auto", "auto-fit", "fill", "fit", "none"]),
            attr(TAG_KEYWORD, "job-creation-attributes-supported", ["copies", "media", "orientation-requested", "print-quality"]),
        ]

    def _job_attributes(self, job: Job) -> list[Any]:
        return [
            attr(TAG_URI, "job-uri", f"ipp://localhost:{self.config.port}/jobs/{job.id}"),
            attr(TAG_INTEGER, "job-id", job.id),
            attr(TAG_NAME, "job-name", job.name),
            attr(TAG_NAME, "job-originating-user-name", job.owner),
            attr(TAG_MIME, "document-format", job.document_format),
            attr(TAG_ENUM, "job-state", job.state),
            attr(TAG_KEYWORD, "job-state-reasons", job.state_reasons),
        ]


class BridgeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address, request_handler, bridge: AirPrintBridge):
        super().__init__(server_address, request_handler)
        self.bridge = bridge


class BridgeRequestHandler(BaseHTTPRequestHandler):
    server: BridgeHTTPServer
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        body = (
            f"{self.server.bridge.config.advertised_name}\n"
            f"IPP endpoint: {self.server.bridge.config.ipp_path}\n"
            "Status: running\n"
        ).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/ipp")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:
        if self.path not in {"/ipp", "/ipp/print", "/printers/dymo"}:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        try:
            payload = self._read_request_body()
        except ValueError as exc:
            LOG.warning("Could not read HTTP request body: %s", exc)
            self.send_error(HTTPStatus.BAD_REQUEST, str(exc))
            return
        if self.headers.get("Content-Encoding", "").lower() == "gzip":
            payload = gzip.decompress(payload)

        try:
            request = parse_request(payload)
        except ValueError as exc:
            LOG.warning(
                "Bad IPP request: %s; transfer-encoding=%r content-length=%r bytes=%s",
                exc,
                self.headers.get("Transfer-Encoding"),
                self.headers.get("Content-Length"),
                len(payload),
            )
            self.send_error(HTTPStatus.BAD_REQUEST, str(exc))
            return

        response = self.server.bridge.handle_ipp(request, host_header=self.headers.get("Host"))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/ipp")
        self.send_header("Content-Length", str(len(response)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, format: str, *args) -> None:
        LOG.info("%s - %s", self.address_string(), format % args)

    def handle_expect_100(self) -> bool:
        self.send_response_only(HTTPStatus.CONTINUE)
        self.end_headers()
        return True

    def _read_request_body(self) -> bytes:
        transfer_encoding = self.headers.get("Transfer-Encoding", "").lower()
        if "chunked" in transfer_encoding:
            return self._read_chunked_body()

        content_length = self.headers.get("Content-Length")
        if content_length is None:
            return b""
        try:
            length = int(content_length)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length") from exc
        if length < 0:
            raise ValueError("Invalid negative Content-Length")
        return self.rfile.read(length)

    def _read_chunked_body(self) -> bytes:
        body = bytearray()
        while True:
            line = self.rfile.readline(65536)
            if not line:
                raise ValueError("Unexpected end of chunked request")
            try:
                size_text = line.split(b";", 1)[0].strip()
                size = int(size_text, 16)
            except ValueError as exc:
                raise ValueError(f"Invalid chunk size line: {line!r}") from exc
            if size == 0:
                while True:
                    trailer = self.rfile.readline(65536)
                    if trailer in {b"\r\n", b"\n", b""}:
                        break
                break
            body.extend(self.rfile.read(size))
            crlf = self.rfile.read(2)
            if crlf not in {b"\r\n", b"\n"}:
                raise ValueError("Malformed chunk terminator")
        return bytes(body)


def detect_document_format(declared: Any, document: bytes) -> str:
    if isinstance(declared, str) and declared and declared != "application/octet-stream":
        return declared.lower()
    if document.startswith(b"%PDF"):
        return "application/pdf"
    if document.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if document.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if document.startswith(b"UNIRAST") or document.startswith(b"\x1f\x8b"):
        return "image/urf"
    guessed, _ = mimetypes.guess_type("job.bin")
    return guessed or "application/octet-stream"


def decompress_document_if_needed(request: IppRequest) -> bytes:
    compression = str(request.first("compression", "none") or "none").lower()
    if compression == "gzip" and request.document:
        return gzip.decompress(request.document)
    return request.document


def suffix_for_format(document_format: str, document: bytes) -> str:
    if document_format == "application/pdf":
        return ".pdf"
    if document_format == "image/png":
        return ".png"
    if document_format in {"image/jpeg", "image/jpg"}:
        return ".jpg"
    if document_format == "image/urf":
        return ".urf.gz" if document.startswith(b"\x1f\x8b") else ".urf"
    return ".bin"


def unique_keywords(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _copies(request: IppRequest) -> int:
    try:
        return max(1, min(99, int(request.first("copies", 1))))
    except (TypeError, ValueError):
        return 1
