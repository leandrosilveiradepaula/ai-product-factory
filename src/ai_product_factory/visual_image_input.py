"""Bounded byte-backed image inputs for the independent visual-review lane.

No remote image URL, file path, secret, or encoded image enters model logs.
The caller must first verify authorization and provenance of the source bytes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
import struct

MAX_IMAGES = 8
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_TOTAL_IMAGE_BYTES = 16 * 1024 * 1024
MAX_VISUAL_OUTPUT_TOKENS = 4096
MAX_VISUAL_PROMPT_BYTES = 40_000
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
IMAGE_MEDIA_TYPES = {"image/png", "image/jpeg", "image/webp"}


def _matches_media_type(data: bytes, media_type: str) -> bool:
    if media_type == "image/png":
        return len(data) >= 33 and data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR"
    if media_type == "image/jpeg":
        return len(data) > 4 and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
    if media_type == "image/webp":
        return (len(data) >= 20 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
                and int.from_bytes(data[4:8], "little") + 8 == len(data))
    return False


@dataclass(frozen=True)
class VisualImageInput:
    media_type: str
    sha256: str
    data: bytes = field(repr=False)

    def __post_init__(self):
        if (self.media_type not in IMAGE_MEDIA_TYPES
                or not isinstance(self.data, bytes)
                or not 0 < len(self.data) <= MAX_IMAGE_BYTES
                or not isinstance(self.sha256, str) or not SHA256.fullmatch(self.sha256)
                or not _matches_media_type(self.data, self.media_type)
                or hashlib.sha256(self.data).hexdigest() != self.sha256):
            raise ValueError("visual_image_bytes_or_digest_invalid")

    def assert_png_viewport(self, viewport: tuple[int, int]) -> None:
        if self.media_type != "image/png" or struct.unpack(">II", self.data[16:24]) != viewport:
            raise ValueError("visual_capture_viewport_mismatch")


def require_image_batch(images: tuple[VisualImageInput, ...]) -> None:
    if (not isinstance(images, tuple) or not 1 <= len(images) <= MAX_IMAGES
            or not all(isinstance(i, VisualImageInput) for i in images)
            or sum(len(i.data) for i in images) > MAX_TOTAL_IMAGE_BYTES):
        raise ValueError("visual_image_batch_out_of_bounds")
