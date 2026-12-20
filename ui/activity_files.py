# activity_files.py — read one uploaded activity file into unconfirmed rows.

"""Parse .fit, .gpx, .tcx, .zip, and .gz from memory.

Nothing is written to disk. XML is read with a parser that rejects every
DTD and every entity. A zip or gzip bomb is refused before it can expand.
Rows come from to_row: unconfirmed, not counting, and never a pace anchor.
GPS and the upload name are not copied onto the row. Summary average and
max heart rate are kept when they fall in 30–230 bpm.
"""

from __future__ import annotations

import hashlib
import io
import math
import posixpath
import xml.parsers.expat as expat
import zipfile
import zlib
from datetime import datetime, timezone

from api.intervals_import import summary_bpm, to_row

# Caps for an untrusted upload. The tests lock these numbers.
MAX_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 16 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
MAX_ZIP_ENTRIES = 32
MAX_ARCHIVE_DEPTH = 1
MAX_NAME_LENGTH = 240
MAX_FIT_MESSAGES = 200_000
MAX_FIT_LAPS = 200
MAX_SESSIONS = 20
MAX_LAPS = 40
MAX_TRACK_POINTS = 50_000
MAX_ELEMENTS = 200_000
MAX_ATTRS = 32
MAX_ATTR_LENGTH = 80
MAX_TEXT = 80
MAX_SECONDS = 604_800
MAX_DISTANCE_M = 1_000_000
_READ = 65_536
_FIT_EPOCH = 631_065_600
_RUN_SPORT = 1

_ERRORS = {
    "empty": "activity file was empty",
    "oversize": "activity file was too large",
    "bomb": "activity file compression was refused",
    "entries": "activity file had too many entries",
    "nested": "activity file nesting was refused",
    "traversal": "activity file name was refused",
    "xml": "activity file xml was refused",
    "malformed": "activity file could not be read",
    "type": "activity file type was refused",
}

_SESSION_FIELDS = {
    2: "u32",
    5: "u8",
    7: "u32",
    8: "u32",
    9: "u32",
    16: "u8",
    17: "u8",
    25: "u16",
    26: "u16",
}
_LAP_FIELDS = {7: "u32", 8: "u32", 9: "u32", 15: "u8", 16: "u8", 23: "u8", 24: "u8", 71: "u16"}
_RECORD_FIELDS = {2: "u16", 3: "u8", 4: "u8", 5: "u32", 53: "u8", 73: "u32", 253: "u32"}
_INTENSITY_ROLE = {1: "recovery", 2: "warmup", 3: "cooldown", 4: "recovery"}
_KEEP_ATTRS = ("lat", "lon", "Sport", "StartTime")
_ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")


class ActivityFileError(Exception):
    """Fixed sentences. The message never includes the upload or a path."""

    def __init__(self, code: str) -> None:
        super().__init__(_ERRORS[code])
        self.code = code


def parse_activity_file(payload: bytes, filename: str) -> list[dict]:
    """Read one upload into rows. The bytes stay in memory."""
    payload = _as_bytes(payload)
    if not payload:
        raise ActivityFileError("empty")
    if len(payload) > MAX_UPLOAD_BYTES:
        raise ActivityFileError("oversize")
    _check_name(filename)
    kind, inner = _kind(filename)
    if kind is None:
        raise ActivityFileError("type")
    return _parse(payload, kind, inner, 0)


def parse_activity_records(payload: bytes, filename: str) -> dict:
    """Native HR samples keyed by the same activity id as parse_activity_file.

    The public row stays free of samples. A parse miss returns {}.
    """
    try:
        payload = _as_bytes(payload)
        if not payload or len(payload) > MAX_UPLOAD_BYTES:
            return {}
        _check_name(filename)
        kind, inner = _kind(filename)
        if kind is None:
            return {}
        return _records(payload, kind, inner, 0)
    except ActivityFileError:
        return {}


def _as_bytes(payload: object) -> bytes:
    if isinstance(payload, bytearray):
        return bytes(payload)
    if isinstance(payload, bytes):
        return payload
    raise ActivityFileError("malformed")


def _parse(payload: bytes, kind: str, inner: str | None, depth: int) -> list[dict]:
    if kind == "zip":
        return _read_zip(payload, depth)
    if kind == "gz":
        if depth >= MAX_ARCHIVE_DEPTH:
            raise ActivityFileError("nested")
        raw = _gunzip(payload)
        if inner in ("zip", "gz") or _archive_magic(raw):
            raise ActivityFileError("nested")
        if inner not in ("fit", "gpx", "tcx"):
            raise ActivityFileError("type")
        return _parse(raw, inner, None, depth + 1)
    if depth > MAX_ARCHIVE_DEPTH:
        raise ActivityFileError("nested")
    if kind == "fit":
        return _fit_rows(payload)
    if kind == "gpx":
        return _gpx_rows(payload)
    if kind == "tcx":
        return _tcx_rows(payload)
    raise ActivityFileError("type")


def _check_growth(uncompressed: int, compressed: int) -> None:
    if uncompressed > MAX_UNCOMPRESSED_BYTES:
        raise ActivityFileError("oversize")
    if compressed <= 0 or uncompressed > compressed * MAX_COMPRESSION_RATIO:
        raise ActivityFileError("bomb")


def _archive_magic(payload: bytes) -> bool:
    if payload.startswith(b"\x1f\x8b"):
        return True
    return payload.startswith(_ZIP_MAGIC)


def _gunzip(payload: bytes) -> bytes:
    if len(payload) < 10 or not payload.startswith(b"\x1f\x8b"):
        raise ActivityFileError("malformed")
    decomp = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = bytearray()
    pending = payload
    try:
        while True:
            chunk = decomp.decompress(pending, max_length=_READ)
            pending = decomp.unconsumed_tail
            if chunk:
                out.extend(chunk)
                _check_growth(len(out), len(payload))
            if decomp.eof:
                break
            if not chunk and not pending:
                raise ActivityFileError("malformed")
    except ActivityFileError:
        raise
    except zlib.error:
        raise ActivityFileError("malformed") from None
    unused = decomp.unused_data
    if unused.strip(b"\x00"):
        if unused.startswith(b"\x1f\x8b"):
            raise ActivityFileError("nested")
        raise ActivityFileError("malformed")
    if not out:
        raise ActivityFileError("empty")
    return bytes(out)


def _read_zip(payload: bytes, depth: int) -> list[dict]:
    if depth >= MAX_ARCHIVE_DEPTH:
        raise ActivityFileError("nested")
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except (zipfile.BadZipFile, RuntimeError, ValueError, OSError):
        raise ActivityFileError("malformed") from None
    rows: list[dict] = []
    try:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ActivityFileError("entries")
        chosen = _zip_members(infos)
        for info, kind in chosen:
            blob = _read_member(archive, info)
            if _archive_magic(blob):
                raise ActivityFileError("nested")
            rows.extend(_parse(blob, kind, None, depth + 1))
    finally:
        archive.close()
    return rows


def _zip_members(infos: list) -> list[tuple[object, str]]:
    total = 0
    chosen: list[tuple[object, str]] = []
    for info in infos:
        name = _zip_name(info)
        directory = name.endswith("/")
        file_size = _zip_size(info.file_size)
        compress_size = _zip_size(info.compress_size)
        if info.flag_bits & 0x1:
            raise ActivityFileError("malformed")
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ActivityFileError("malformed")
        if file_size == 0 and compress_size == 0:
            continue
        total += file_size
        if file_size > MAX_UNCOMPRESSED_BYTES or total > MAX_UNCOMPRESSED_BYTES:
            raise ActivityFileError("oversize")
        if compress_size == 0 or file_size > compress_size * MAX_COMPRESSION_RATIO:
            raise ActivityFileError("bomb")
        if file_size == 0 or directory or _junk_member(name):
            continue
        kind, _inner = _kind(name)
        if kind in ("zip", "gz"):
            raise ActivityFileError("nested")
        if kind not in ("fit", "gpx", "tcx"):
            continue
        chosen.append((info, kind))
    return chosen


def _zip_size(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ActivityFileError("malformed")
    return value


def _read_member(archive: zipfile.ZipFile, info: object) -> bytes:
    compressed = info.compress_size if info.compress_size > 0 else 1
    try:
        handle = archive.open(info, "r")
    except (RuntimeError, zipfile.BadZipFile, ValueError, OSError):
        raise ActivityFileError("malformed") from None
    out = bytearray()
    try:
        while True:
            try:
                chunk = handle.read(_READ)
            except ActivityFileError:
                raise
            except (RuntimeError, zipfile.BadZipFile, ValueError, OSError, EOFError, zlib.error):
                raise ActivityFileError("malformed") from None
            if not chunk:
                break
            out.extend(chunk)
            _check_growth(len(out), compressed)
    finally:
        handle.close()
    return bytes(out)


def _zip_name(info: object) -> str:
    """The member name, including bytes ZipFile hides after a null."""
    raw = getattr(info, "orig_filename", None)
    if isinstance(raw, bytes):
        if b"\x00" in raw:
            raise ActivityFileError("traversal")
        text = raw.decode("utf-8", "surrogateescape")
    elif isinstance(raw, str):
        text = raw
    else:
        text = ""
    shown = getattr(info, "filename", "")
    if not isinstance(shown, str):
        raise ActivityFileError("traversal")
    for candidate in (text, shown):
        if not candidate:
            continue
        directory = candidate.endswith("/")
        _check_name(candidate[:-1] if directory and len(candidate) > 1 else candidate)
    if not shown and not text:
        raise ActivityFileError("traversal")
    return shown or text


def _junk_member(name: str) -> bool:
    parts = [part for part in name.split("/") if part]
    if any(part == "__MACOSX" or part.startswith("._") for part in parts):
        return True
    base = parts[-1] if parts else name
    return base.startswith(".")


def _check_name(name: str) -> None:
    if not isinstance(name, str) or not name or len(name) > MAX_NAME_LENGTH:
        raise ActivityFileError("traversal")
    if "\x00" in name or "\\" in name or name.startswith("/") or name.startswith("~/"):
        raise ActivityFileError("traversal")
    if len(name) >= 2 and name[1] == ":" and name[0].isalpha():
        raise ActivityFileError("traversal")
    if any(part in ("", ".", "..") for part in name.split("/")):
        raise ActivityFileError("traversal")
    norm = posixpath.normpath(name)
    if norm.startswith("/") or norm == ".." or norm.startswith("../"):
        raise ActivityFileError("traversal")


def _kind(name: str) -> tuple[str | None, str | None]:
    if not isinstance(name, str):
        return None, None
    base = name.split("/")[-1].lower()
    if base.endswith(".gz"):
        stem = base[:-3]
        for inner in ("fit", "gpx", "tcx"):
            if stem.endswith("." + inner):
                return "gz", inner
        return None, None
    for kind in ("zip", "fit", "gpx", "tcx"):
        if base.endswith("." + kind):
            return kind, None
    return None, None


def _fit_rows(payload: bytes) -> list[dict]:
    data = _fit_slice(payload)
    reader = _Fit(data)
    laps: list[dict] = []
    sessions: list[tuple[dict, int]] = []
    while reader.i < reader.end:
        reader.message()
        if reader.global_num == 19 and reader.values is not None and len(laps) < MAX_FIT_LAPS:
            laps.append(reader.values)
        elif reader.global_num == 18 and reader.values is not None and len(sessions) < MAX_SESSIONS:
            sessions.append((reader.values, len(laps)))
        if reader.messages > MAX_FIT_MESSAGES:
            raise ActivityFileError("oversize")
    if reader.i != reader.end:
        raise ActivityFileError("malformed")
    runs = _run_sessions(laps, sessions)
    return _emit_all(payload, runs)


def _records(payload: bytes, kind: str, inner: str | None, depth: int) -> dict:
    if kind == "zip":
        return _records_zip(payload, depth)
    if kind == "gz":
        if depth >= MAX_ARCHIVE_DEPTH:
            raise ActivityFileError("nested")
        raw = _gunzip(payload)
        if inner in ("zip", "gz") or _archive_magic(raw):
            raise ActivityFileError("nested")
        if inner not in ("fit", "gpx", "tcx"):
            raise ActivityFileError("type")
        return _records(raw, inner, None, depth + 1)
    if kind == "fit":
        return _fit_records(payload)
    if kind == "tcx":
        return _tcx_records(payload)
    return {}


def _records_zip(payload: bytes, depth: int) -> dict:
    if depth >= MAX_ARCHIVE_DEPTH:
        raise ActivityFileError("nested")
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except (zipfile.BadZipFile, RuntimeError, ValueError, OSError):
        raise ActivityFileError("malformed") from None
    found: dict = {}
    try:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ActivityFileError("entries")
        chosen = _zip_members(infos)
        many = False
        blobs = []
        for info, kind in chosen:
            blob = _read_member(archive, info)
            if _archive_magic(blob):
                raise ActivityFileError("nested")
            blobs.append((blob, kind))
        rows_count = 0
        parsed_rows = []
        for blob, kind in blobs:
            rows = _parse(blob, kind, None, depth + 1)
            parsed_rows.append((blob, kind, rows))
            rows_count += len(rows)
        many = rows_count > 1
        index = 0
        for blob, kind, rows in parsed_rows:
            records = _records(blob, kind, None, depth + 1)
            for row in rows:
                ident = row.get("activity_id") or row.get("id")
                source_id = _ident(blob, 0, False)
                record = records.get(source_id) or next(iter(records.values()), None)
                if isinstance(ident, str) and isinstance(record, dict):
                    copied = dict(record)
                    copied["activity_id"] = ident
                    found[ident] = copied
                index += 1
        del many
    finally:
        archive.close()
    return found


def _fit_records(payload: bytes) -> dict:
    from engines.hr_stream import fit_cadence_spm, normalize_record

    data = _fit_slice(payload)
    reader = _Fit(data)
    samples = []
    start = None
    last_stamp = None
    while reader.i < reader.end:
        reader.message()
        if reader.global_num == 20 and isinstance(reader.values, dict):
            stamp = reader.values.get(253)
            if stamp is None and last_stamp is not None and reader.time_offset is not None:
                stamp = (last_stamp & ~0x1F) + reader.time_offset
                if stamp < last_stamp:
                    stamp += 0x20
            if isinstance(stamp, int):
                last_stamp = stamp
                clock = _fit_clock(stamp)
                if start is None:
                    start = clock
            hr = reader.values.get(3)
            cad = fit_cadence_spm(reader.values.get(4), reader.values.get(53))
            speed = reader.values.get(73)
            speed_mps = None if speed is None else speed / 1000.0
            alt = reader.values.get(2)
            alt_m = None if alt is None else (alt / 5.0) - 500.0
            samples.append(
                {
                    "time": clock.isoformat() if clock is not None else (len(samples)),
                    "hr": hr,
                    "cadence": cad,
                    "speed": speed_mps,
                    "alt": alt_m,
                }
            )
        if reader.messages > MAX_FIT_MESSAGES:
            raise ActivityFileError("oversize")
    rows = _fit_rows(payload)
    if not rows or not samples:
        return {}
    ident = str(rows[0].get("activity_id") or "")
    record = normalize_record(
        source="fit",
        activity_id=ident,
        start_time=start or rows[0].get("started_at"),
        times=[item["time"] for item in samples],
        hr=[item["hr"] for item in samples],
        cadence=[item["cadence"] for item in samples],
        speed=[item["speed"] for item in samples],
        altitude=[item["alt"] for item in samples],
        cadence_kind="spm",
        avg_hr=rows[0].get("average_hr"),
        max_hr=rows[0].get("max_hr"),
    )
    return {ident: record} if record is not None and ident else {}


def _tcx_records(payload: bytes) -> dict:
    from engines.hr_stream import normalize_record

    root = _xml(payload)
    if root.tag != "TrainingCenterDatabase":
        raise ActivityFileError("malformed")
    rows = _tcx_rows(payload)
    if not rows:
        return {}
    samples = []
    points = 0
    for activity in _children(_first(root, "Activities"), "Activity"):
        sport = _attr(activity, "Sport")
        if isinstance(sport, str) and sport.strip().lower() not in ("", "running"):
            continue
        for lap in _children(activity, "Lap"):
            for track in _children(lap, "Track"):
                for point in _children(track, "Trackpoint"):
                    points += 1
                    if points > MAX_TRACK_POINTS:
                        raise ActivityFileError("oversize")
                    when = _clock(_child_text(point, "Time"))
                    hr_node = _first(point, "HeartRateBpm")
                    hr = None
                    if hr_node is not None:
                        hr = _number(_child_text(hr_node, "Value") or hr_node.text.strip())
                    cad = _number(_child_text(point, "Cadence"))
                    dist = _number(_child_text(point, "DistanceMeters"))
                    speed = None
                    run_cad = None
                    ext = _first(point, "Extensions")
                    tpx = _first(ext, "TPX") if ext is not None else None
                    if tpx is not None:
                        speed = _number(_child_text(tpx, "Speed"))
                        run_cad = _number(_child_text(tpx, "RunCadence"))
                    samples.append(
                        {
                            "time": when.isoformat() if when is not None else len(samples),
                            "hr": hr,
                            "cadence": run_cad if run_cad is not None else cad,
                            "speed": speed,
                            "distance": dist,
                        }
                    )
        break
    if len(samples) >= 2:
        for index in range(1, len(samples)):
            if samples[index]["speed"] is not None:
                continue
            prev = samples[index - 1]
            if prev.get("distance") is None or samples[index].get("distance") is None:
                continue
            t0 = _clock(prev["time"]) if isinstance(prev["time"], str) else None
            t1 = _clock(samples[index]["time"]) if isinstance(samples[index]["time"], str) else None
            if t0 is None or t1 is None:
                continue
            dt = (t1 - t0).total_seconds()
            if dt > 0:
                samples[index]["speed"] = (samples[index]["distance"] - prev["distance"]) / dt
    ident = str(rows[0].get("activity_id") or "")
    record = normalize_record(
        source="tcx",
        activity_id=ident,
        start_time=rows[0].get("started_at"),
        times=[item["time"] for item in samples],
        hr=[item["hr"] for item in samples],
        cadence=[item["cadence"] for item in samples],
        speed=[item["speed"] for item in samples],
        cadence_kind="unknown",
        avg_hr=rows[0].get("average_hr"),
        max_hr=rows[0].get("max_hr"),
    )
    return {ident: record} if record is not None and ident else {}


def _fit_slice(payload: bytes) -> bytes:
    if len(payload) < 12:
        raise ActivityFileError("malformed")
    header = payload[0]
    if header not in (12, 14) or len(payload) < header:
        raise ActivityFileError("malformed")
    if payload[8:12] != b".FIT":
        raise ActivityFileError("malformed")
    data_size = int.from_bytes(payload[4:8], "little")
    if data_size <= 0 or data_size > MAX_UNCOMPRESSED_BYTES:
        raise ActivityFileError("malformed")
    end = header + data_size
    if len(payload) < end or len(payload) > end + 2:
        raise ActivityFileError("malformed")
    return payload[header:end]


class _Fit:
    """Cursor over one FIT data section. Unknown messages are skipped."""

    def __init__(self, data: bytes) -> None:
        self.buf = data
        self.end = len(data)
        self.i = 0
        self.messages = 0
        self.defs: dict[int, tuple[str, int, list[tuple[int, int, int]], list[int]]] = {}
        self.global_num = -1
        self.values: dict | None = None
        self.time_offset = None
        self.last_stamp = None

    def message(self) -> None:
        self.messages += 1
        if self.messages > MAX_FIT_MESSAGES:
            raise ActivityFileError("oversize")
        header = self._byte()
        if header & 0x80:
            self.time_offset = header & 0x1F
            self._data((header >> 5) & 0x03)
            return
        self.time_offset = None
        local = header & 0x0F
        if header & 0x40:
            self._definition(local, bool(header & 0x20))
            return
        self._data(local)

    def _definition(self, local: int, developer: bool) -> None:
        self._byte()
        arch = self._byte()
        if arch not in (0, 1):
            raise ActivityFileError("malformed")
        endian = "little" if arch == 0 else "big"
        global_num = self._int(2, endian)
        count = self._byte()
        fields = []
        for _ in range(count):
            number = self._byte()
            size = self._byte()
            base = self._byte()
            if size == 0:
                raise ActivityFileError("malformed")
            fields.append((number, size, base))
        dev: list[int] = []
        if developer:
            dev_count = self._byte()
            for _ in range(dev_count):
                self._byte()
                size = self._byte()
                self._byte()
                if size == 0:
                    raise ActivityFileError("malformed")
                dev.append(size)
        self.defs[local] = (endian, global_num, fields, dev)
        self.global_num = -1
        self.values = None
        self.time_offset = None
        self.last_stamp = None

    def _data(self, local: int) -> None:
        found = self.defs.get(local)
        if found is None:
            raise ActivityFileError("malformed")
        endian, global_num, fields, dev = found
        wanted = (
            _SESSION_FIELDS
            if global_num == 18
            else _LAP_FIELDS
            if global_num == 19
            else _RECORD_FIELDS
            if global_num == 20
            else {}
        )
        values: dict[int, int] = {}
        for number, size, base in fields:
            raw = self._take(size)
            decoded = _decode(raw, base, endian, wanted.get(number))
            if decoded is not None and number not in values:
                values[number] = decoded
        for size in dev:
            self._skip(size)
        self.global_num = global_num
        self.values = values

    def _byte(self) -> int:
        if self.i >= self.end:
            raise ActivityFileError("malformed")
        value = self.buf[self.i]
        self.i += 1
        return value

    def _take(self, size: int) -> bytes:
        if size < 0 or self.i + size > self.end:
            raise ActivityFileError("malformed")
        raw = self.buf[self.i : self.i + size]
        self.i += size
        return raw

    def _skip(self, size: int) -> None:
        self._take(size)

    def _int(self, size: int, endian: str) -> int:
        return int.from_bytes(self._take(size), endian)


def _decode(raw: bytes, base: int, endian: str, kind: str | None) -> int | None:
    if kind == "u8" and len(raw) == 1 and base in (0x00, 0x02, 0x0A):
        value = raw[0]
        if value == 0xFF:
            return None
        return value
    if kind == "u16" and len(raw) == 2 and base in (0x84, 0x8B):
        value = int.from_bytes(raw, endian)
        if value == 0xFFFF:
            return None
        return value
    if kind == "u32" and len(raw) == 4 and base in (0x86, 0x8C):
        value = int.from_bytes(raw, endian)
        if value == 0xFFFFFFFF:
            return None
        return value
    return None


def _run_sessions(laps: list[dict], sessions: list[tuple[dict, int]]) -> list[tuple]:
    prev = 0
    runs = []
    for values, end in sessions:
        first = values.get(25)
        count = values.get(26)
        if count is None:
            chosen = laps[prev:end]
            prev = end
        else:
            start = prev if first is None else first
            chosen = laps[start : start + count]
            prev = start + count
        sport = values.get(5)
        if sport is not None and sport != _RUN_SPORT:
            continue
        start_at = _fit_clock(values.get(2))
        if start_at is None:
            continue
        moving = _scaled_seconds(values.get(8))
        if moving is None:
            moving = _scaled_seconds(values.get(7))
        elapsed = _scaled_seconds(values.get(7))
        distance = _scaled_meters(values.get(9))
        steps = []
        for lap in chosen:
            step = _lap_step(lap)
            if step is not None and len(steps) < MAX_LAPS:
                steps.append(step)
        if distance is None:
            distance = _sum_numbers(step.get("distance") for step in steps)
        average_hr, max_hr = _fit_summary_hr(values, chosen)
        runs.append((start_at, distance, moving, elapsed, steps, average_hr, max_hr))
        if len(runs) >= MAX_SESSIONS:
            break
    return runs


def _lap_step(lap: dict) -> dict | None:
    seconds = _scaled_seconds(lap.get(8))
    if seconds is None:
        seconds = _scaled_seconds(lap.get(7))
    meters = _scaled_meters(lap.get(9))
    if seconds is None and meters is None:
        return None
    intensity = lap.get(23)
    role = _INTENSITY_ROLE.get(intensity, "work") if isinstance(intensity, int) else "work"
    step: dict = {"type": role}
    if meters is not None:
        step["distance"] = meters
    if seconds is not None:
        step["elapsed_time"] = seconds
    trigger = lap.get(24)
    if isinstance(trigger, int) and not isinstance(trigger, bool):
        step["trigger"] = trigger
    wkt_step = lap.get(71)
    if isinstance(wkt_step, int) and not isinstance(wkt_step, bool):
        step["wkt_step"] = wkt_step
    return step


def _fit_clock(raw: object) -> datetime | None:
    if not isinstance(raw, int) or raw <= 0:
        return None
    stamp = _FIT_EPOCH + raw
    if stamp > 4_102_444_800:
        return None
    try:
        return datetime.fromtimestamp(stamp, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _gpx_rows(payload: bytes) -> list[dict]:
    root = _xml(payload)
    if root.tag != "gpx":
        raise ActivityFileError("malformed")
    runs = []
    for track in _children(root, "trk"):
        segments = []
        points = 0
        for seg in _children(track, "trkseg"):
            start = None
            end = None
            previous = None
            distance = 0.0
            for point in _children(seg, "trkpt"):
                points += 1
                if points > MAX_TRACK_POINTS:
                    raise ActivityFileError("oversize")
                when = _clock(_child_text(point, "time"))
                if when is not None:
                    if start is None:
                        start = when
                    end = when
                lat = _coord(_attr(point, "lat"), 90)
                lon = _coord(_attr(point, "lon"), 180)
                if lat is not None and lon is not None and previous is not None:
                    distance += _haversine(previous, (lat, lon))
                if lat is not None and lon is not None:
                    previous = (lat, lon)
            if start is not None:
                segments.append((start, end or start, distance))
        if not segments:
            continue
        start_at = segments[0][0]
        finish = segments[-1][1]
        span = _span_seconds(start_at, finish)
        moving = span
        steps = []
        if len(segments) > 1:
            moving_total = 0
            for seg_start, seg_end, seg_distance in segments:
                seg_seconds = _span_seconds(seg_start, seg_end)
                if seg_seconds is not None:
                    moving_total += seg_seconds
                step: dict = {"type": "work"}
                meters = _round_meters(seg_distance)
                if meters is not None:
                    step["distance"] = meters
                if seg_seconds is not None:
                    step["elapsed_time"] = seg_seconds
                if len(step) > 1 and len(steps) < MAX_LAPS:
                    steps.append(step)
            if moving_total > 0:
                moving = moving_total if moving_total <= MAX_SECONDS else None
        distance = _round_meters(sum(item[2] for item in segments))
        elapsed = span
        runs.append((start_at, distance, moving, elapsed, steps, None, None))
        if len(runs) >= MAX_SESSIONS:
            break
    return _emit_all(payload, runs)


def _tcx_rows(payload: bytes) -> list[dict]:
    root = _xml(payload)
    if root.tag != "TrainingCenterDatabase":
        raise ActivityFileError("malformed")
    runs = []
    points = 0
    for activity in _children(_first(root, "Activities"), "Activity"):
        sport = _attr(activity, "Sport")
        if isinstance(sport, str) and sport.strip().lower() not in ("", "running"):
            continue
        steps = []
        hr_laps = []
        for lap in _children(activity, "Lap"):
            for track in _children(lap, "Track"):
                for _point in _children(track, "Trackpoint"):
                    points += 1
                    if points > MAX_TRACK_POINTS:
                        raise ActivityFileError("oversize")
            step = _tcx_lap(lap)
            if step is not None and len(steps) < MAX_LAPS:
                steps.append(step)
            hr_laps.append(lap)
        start_at = _clock(_child_text(activity, "Id"))
        if start_at is None and steps:
            start_at = _clock(_attr(_first_child(activity, "Lap"), "StartTime"))
        if start_at is None:
            continue
        moving = _sum_numbers(step.get("elapsed_time") for step in steps)
        distance = _sum_numbers(step.get("distance") for step in steps)
        average_hr, max_hr = _tcx_summary_hr(hr_laps)
        runs.append((start_at, distance, moving, moving, steps, average_hr, max_hr))
        if len(runs) >= MAX_SESSIONS:
            break
    return _emit_all(payload, runs)


def _tcx_lap(lap: _XmlNode) -> dict | None:
    seconds = _whole_seconds(_number(_child_text(lap, "TotalTimeSeconds")))
    meters = _meters_text(_child_text(lap, "DistanceMeters"))
    if seconds is None and meters is None:
        return None
    intensity = _child_text(lap, "Intensity").strip().lower()
    step: dict = {"type": "recovery" if intensity in ("rest", "resting") else "work"}
    if meters is not None:
        step["distance"] = meters
    if seconds is not None:
        step["elapsed_time"] = seconds
    return step


class _XmlNode:
    def __init__(self, tag: str, attrs: dict) -> None:
        self.tag = tag
        self.attrs = attrs
        self.text = ""
        self.kids: list[_XmlNode] = []


def _xml(payload: bytes) -> _XmlNode:
    if len(payload) > MAX_UNCOMPRESSED_BYTES:
        raise ActivityFileError("oversize")
    parser = expat.ParserCreate(namespace_separator="}")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    builder = _XmlBuilder()

    def forbid(*_args: object) -> None:
        raise ActivityFileError("xml")

    parser.StartDoctypeDeclHandler = forbid
    parser.EndDoctypeDeclHandler = forbid
    parser.EntityDeclHandler = forbid
    parser.UnparsedEntityDeclHandler = forbid
    parser.NotationDeclHandler = forbid
    parser.ExternalEntityRefHandler = forbid
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.text
    try:
        parser.Parse(payload, True)
    except ActivityFileError:
        raise
    except expat.ExpatError:
        raise ActivityFileError("malformed") from None
    if builder.root is None:
        raise ActivityFileError("malformed")
    return builder.root


class _XmlBuilder:
    def __init__(self) -> None:
        self.root: _XmlNode | None = None
        self.stack: list[_XmlNode] = []
        self.elements = 0

    def start(self, name: str, attrs: dict) -> None:
        self.elements += 1
        if self.elements > MAX_ELEMENTS:
            raise ActivityFileError("oversize")
        if len(attrs) > MAX_ATTRS:
            raise ActivityFileError("malformed")
        kept = {}
        for key, value in attrs.items():
            local = _local(key)
            if local not in _KEEP_ATTRS:
                continue
            if not isinstance(value, str) or len(value) > MAX_ATTR_LENGTH:
                raise ActivityFileError("malformed")
            kept[local] = value
        node = _XmlNode(_local(name), kept)
        if self.stack:
            self.stack[-1].kids.append(node)
        else:
            self.root = node
        self.stack.append(node)

    def end(self, _name: str) -> None:
        if not self.stack:
            raise ActivityFileError("malformed")
        self.stack.pop()

    def text(self, value: str) -> None:
        if not self.stack or not value:
            return
        node = self.stack[-1]
        if len(node.text) >= MAX_TEXT:
            return
        node.text += value[: MAX_TEXT - len(node.text)]


def _local(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def _children(node: _XmlNode | None, tag: str) -> list[_XmlNode]:
    if node is None:
        return []
    return [kid for kid in node.kids if kid.tag == tag]


def _first(node: _XmlNode | None, tag: str) -> _XmlNode | None:
    found = _children(node, tag)
    if not found:
        return None
    return found[0]


def _first_child(node: _XmlNode | None, tag: str) -> _XmlNode | None:
    return _first(node, tag)


def _child_text(node: _XmlNode | None, tag: str) -> str:
    found = _first(node, tag)
    if found is None:
        return ""
    return found.text.strip()


def _attr(node: _XmlNode | None, name: str) -> str | None:
    if node is None:
        return None
    value = node.attrs.get(name)
    if not isinstance(value, str):
        return None
    return value


def _clock(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > 40:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    try:
        return parsed.astimezone(timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _number(value: str) -> float | None:
    if not value:
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _coord(value: object, bound: float) -> float | None:
    if not isinstance(value, str):
        return None
    number = _number(value)
    if number is None or number < -bound or number > bound:
        return None
    return number


def _whole_seconds(value: float | None) -> int | None:
    if value is None or value <= 0:
        return None
    seconds = int(round(value))
    if seconds <= 0 or seconds > MAX_SECONDS:
        return None
    return seconds


def _scaled_seconds(raw: object) -> int | None:
    if not isinstance(raw, int) or raw <= 0:
        return None
    return _whole_seconds(raw / 1000)


def _meters_text(value: str) -> int | float | None:
    number = _number(value)
    if number is None:
        return None
    return _round_meters(number)


def _scaled_meters(raw: object) -> int | float | None:
    if not isinstance(raw, int) or raw <= 0:
        return None
    return _round_meters(raw / 100)


def _round_meters(value: float) -> int | float | None:
    if value != value or value <= 0 or value > MAX_DISTANCE_M:
        return None
    cents = int(round(value * 100))
    if cents <= 0 or cents > MAX_DISTANCE_M * 100:
        return None
    if cents % 100 == 0:
        return cents // 100
    return cents / 100


def _sum_numbers(values: object) -> int | float | None:
    total = 0.0
    found = False
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if value != value or value <= 0:
            continue
        total += value
        found = True
    if not found:
        return None
    return _round_meters(total)


def _span_seconds(start: datetime, end: datetime) -> int | None:
    try:
        delta = (end - start).total_seconds()
    except (OverflowError, OSError, ValueError):
        return None
    return _whole_seconds(delta)


def _haversine(start: tuple[float, float], end: tuple[float, float]) -> float:
    radius = 6_371_000.0
    lat1 = math.radians(start[0])
    lat2 = math.radians(end[0])
    dlat = lat2 - lat1
    dlon = math.radians(end[1] - start[1])
    half = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(half)))


def _emit_all(payload: bytes, runs: list) -> list[dict]:
    many = len(runs) > 1
    rows = []
    for index, item in enumerate(runs):
        start, distance, moving, elapsed, steps = item[:5]
        average_hr = item[5] if len(item) > 5 else None
        max_hr = item[6] if len(item) > 6 else None
        row = _emit(payload, index, many, start, distance, moving, elapsed, steps, average_hr, max_hr)
        if row is not None:
            rows.append(row)
    return rows


def _emit(
    payload: bytes,
    index: int,
    many: bool,
    start: datetime,
    distance: object,
    moving: object,
    elapsed: object,
    steps: list,
    average_hr: object = None,
    max_hr: object = None,
) -> dict | None:
    body: dict = {
        "id": _ident(payload, index, many),
        "type": "Run",
        "name": "Run",
        "start_date_local": _stamp(start),
    }
    if isinstance(distance, (int, float)) and not isinstance(distance, bool):
        body["distance"] = distance
    if isinstance(moving, int) and not isinstance(moving, bool):
        body["moving_time"] = moving
    if isinstance(elapsed, int) and not isinstance(elapsed, bool):
        body["elapsed_time"] = elapsed
    if steps:
        body["icu_intervals"] = steps
    kept_avg = summary_bpm(average_hr)
    kept_max = summary_bpm(max_hr)
    if kept_avg is not None:
        body["average_hr"] = kept_avg
    if kept_max is not None:
        body["max_hr"] = kept_max
    return to_row(body)


def _fit_summary_hr(session: dict, laps: list[dict]) -> tuple[int | None, int | None]:
    """Session avg/max HR, else lap values weighted by lap time."""
    average = summary_bpm(session.get(16))
    maximum = summary_bpm(session.get(17))
    if average is not None and maximum is not None:
        return average, maximum
    lap_avg, lap_max = _weighted_lap_hr(
        (
            summary_bpm(lap.get(15)),
            summary_bpm(lap.get(16)),
            _lap_seconds(lap),
        )
        for lap in laps
        if isinstance(lap, dict)
    )
    if average is None:
        average = lap_avg
    if maximum is None:
        maximum = lap_max
    return average, maximum


def _lap_seconds(lap: dict) -> int | None:
    seconds = _scaled_seconds(lap.get(8))
    if seconds is None:
        seconds = _scaled_seconds(lap.get(7))
    return seconds


def _tcx_summary_hr(laps: list) -> tuple[int | None, int | None]:
    """Time-weighted lap average and the max of lap maxima."""
    return _weighted_lap_hr(
        (
            _tcx_bpm(lap, "AverageHeartRateBpm"),
            _tcx_bpm(lap, "MaximumHeartRateBpm"),
            _whole_seconds(_number(_child_text(lap, "TotalTimeSeconds"))),
        )
        for lap in laps
    )


def _tcx_bpm(lap: object, tag: str) -> int | None:
    if not isinstance(lap, _XmlNode):
        return None
    node = _first(lap, tag)
    if node is None:
        return None
    text = _child_text(node, "Value") or node.text.strip()
    return summary_bpm(_number(text) if text else None)


def _weighted_lap_hr(rows: object) -> tuple[int | None, int | None]:
    total = 0.0
    weight = 0.0
    maxima: list[int] = []
    for average, maximum, seconds in rows:
        if isinstance(maximum, int) and not isinstance(maximum, bool):
            maxima.append(maximum)
        if (
            isinstance(average, int)
            and not isinstance(average, bool)
            and isinstance(seconds, int)
            and not isinstance(seconds, bool)
            and seconds > 0
        ):
            total += average * seconds
            weight += seconds
    kept_avg = summary_bpm(total / weight) if weight else None
    kept_max = max(maxima) if maxima else None
    return kept_avg, kept_max


def _ident(payload: bytes, index: int, many: bool) -> str:
    digest = hashlib.sha256(payload).hexdigest()[:16]
    if many:
        return f"f{digest}_{index}"
    return f"f{digest}"


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
