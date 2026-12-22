"""Read JPEG width and height from the SOF0/SOF2 marker. Stdlib only."""

from __future__ import annotations

from pathlib import Path


def jpeg_size(path: Path | str) -> tuple[int, int]:
    data = Path(path).read_bytes()
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise AssertionError(path)
    i = 2
    end = len(data)
    while i + 3 < end:
        if data[i] != 0xFF:
            i += 1
            continue
        while i < end and data[i] == 0xFF:
            i += 1
        if i >= end:
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 1 >= end:
            break
        seglen = int.from_bytes(data[i : i + 2], "big")
        if seglen < 2 or i + seglen > end:
            break
        if marker in (0xC0, 0xC2):
            if seglen < 7:
                break
            height = int.from_bytes(data[i + 3 : i + 5], "big")
            width = int.from_bytes(data[i + 5 : i + 7], "big")
            return width, height
        if marker == 0xDA:
            break
        i += seglen
    raise AssertionError(path)
