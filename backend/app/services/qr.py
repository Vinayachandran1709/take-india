"""Local QR generation: no external QR provider, image SDK or customer-data upload."""

import base64
import struct
import zlib

import qrcode


def qr_png(value: str) -> bytes:
    if len(value.encode("utf-8")) > 2048:
        raise ValueError("QR content exceeds the supported size")
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4)
    qr.add_data(value)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    scale = 6
    size = len(matrix) * scale
    raw = bytearray()
    for row in matrix:
        pixels = b"".join(bytes([0 if dark else 255]) * scale for dark in row)
        raw.extend((b"\x00" + pixels) * scale)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


def qr_data_uri(value: str) -> str:
    return "data:image/png;base64," + base64.b64encode(qr_png(value)).decode("ascii")
