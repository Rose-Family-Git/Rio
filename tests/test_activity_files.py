# test_activity_files.py — untrusted activity files stay in memory.

"""Synthetic bytes only. No athlete file, no network, and no temp file.

T9 refuses a zip bomb. Gzip bombs, oversize files, bad FIT, GPX, and TCX,
XXE, and traversal names are refused too. A parsed row matches to_row and
does not count.
"""

from __future__ import annotations

import ast
import gzip
import hashlib
import io
import math
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.intervals_import import to_row
from engines.activity_source import counts_toward_number
from ui.activity_files import (
    MAX_COMPRESSION_RATIO,
    MAX_UNCOMPRESSED_BYTES,
    MAX_UPLOAD_BYTES,
    MAX_ZIP_ENTRIES,
    ActivityFileError,
    parse_activity_file,
)
from ui.intervals_store import REASON_HUB, SOURCE, activity_counts

START = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
STAMP = "2026-06-01T12:00:00+00:00"
FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)
RAW_START = int((START - FIT_EPOCH).total_seconds())
LAT_SENTINEL = "12.345678"
LON_SENTINEL = "98.765432"
HR_SENTINEL = 177
MODULE = ROOT / "ui" / "activity_files.py"

_SESSION = (
    (2, 4, 0x86),
    (5, 1, 0x00),
    (7, 4, 0x86),
    (8, 4, 0x86),
    (9, 4, 0x86),
    (25, 2, 0x84),
    (26, 2, 0x84),
)
_LAP = ((7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86))
_RECORD = ((3, 1, 0x02),)
_BANNED = {
    "latitude",
    "longitude",
    "lat",
    "lon",
    "heart_rate",
    "heartrate",
    "position",
    "gps",
    "score",
    "probability",
    "readiness",
    "readiness_score",
    "filename",
    "path",
}


def test_t9_zip_bomb_is_refused() -> None:
    raw = b"\0" * 200_000
    blob = _zip({"run.fit": raw})
    info = _one(blob)
    if info.file_size <= info.compress_size * MAX_COMPRESSION_RATIO:
        raise AssertionError((info.file_size, info.compress_size))
    _refused(blob, "pack.zip", "bomb")
    _refused(_zip({"._cache": raw}), "pack.zip", "bomb")


def test_gz_bomb_is_refused() -> None:
    raw = b"\0" * 200_000
    blob = gzip.compress(raw)
    if len(raw) <= len(blob) * MAX_COMPRESSION_RATIO:
        raise AssertionError((len(raw), len(blob)))
    _refused(blob, "run.fit.gz", "bomb")


def test_oversize_file_is_refused() -> None:
    blob = b"x" * (MAX_UPLOAD_BYTES + 1)
    _refused(blob, "run.fit", "oversize")


def test_declared_uncompressed_oversize_is_refused() -> None:
    blob = _zip({"run.fit": b"1234"})
    patched = _declare_sizes(blob, MAX_UNCOMPRESSED_BYTES + 1, (MAX_UNCOMPRESSED_BYTES + 1) // 50)
    _refused(patched, "pack.zip", "oversize")


def test_too_many_zip_entries_are_refused() -> None:
    members = {f"note-{index}.txt": b"x" for index in range(MAX_ZIP_ENTRIES + 1)}
    _refused(_zip(members), "pack.zip", "entries")


def test_nested_archive_is_refused() -> None:
    inner = _zip({"run.fit": _fit()})
    _refused(_zip({"inner.zip": inner}), "outer.zip", "nested")
    nested_gz = gzip.compress(gzip.compress(_fit()))
    _refused(nested_gz, "run.fit.gz", "nested")


def test_malformed_fit_is_refused() -> None:
    short = _wrap(b"\x00\x01")
    claims = bytearray(_wrap(b"\x00"))
    claims[4:8] = (50).to_bytes(4, "little")
    for blob in (b"not-a-fit", b".FIT" + b"\x00" * 20, bytes(short), bytes(claims), _wrap(b"\x00")):
        _refused(blob, "run.fit", "malformed")
    trailing = _fit() + b"\x00"
    _refused(trailing, "run.fit", "malformed")


def test_malformed_gpx_is_refused() -> None:
    for blob in (b"not-xml", b"<gpx>", b"<gpx></trk>", b"\x00<gpx></gpx>"):
        _refused(blob, "run.gpx", "malformed")


def test_malformed_tcx_is_refused() -> None:
    for blob in (b"not-xml", b"<TrainingCenterDatabase>", b"<gpx></gpx>"):
        _refused(blob, "run.tcx", "malformed")


def test_xxe_payload_is_refused() -> None:
    import os
    import tempfile
    from unittest.mock import patch

    folder = tempfile.mkdtemp(prefix="rio-activity-xxe-")
    marker = folder + "/marker.txt"
    Path(marker).write_text("SENTINEL-SECRET", encoding="utf-8")
    file_uri = Path(marker).resolve().as_uri()
    xxe = (
        f'<?xml version="1.0"?><!DOCTYPE gpx [<!ENTITY xxe SYSTEM "{file_uri}">]>'
        f"<gpx><trk><name>&xxe;</name></trk></gpx>"
    ).encode()
    laughs = (
        b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
        b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]>'
        b"<gpx>&lol2;</gpx>"
    )
    remote = b'<?xml version="1.0"?><!DOCTYPE gpx SYSTEM "http://127.0.0.1:9/nope.dtd"><gpx/>'
    tcx = (
        b'<?xml version="1.0"?><!DOCTYPE TrainingCenterDatabase '
        b'[<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        b"<TrainingCenterDatabase>&xxe;</TrainingCenterDatabase>"
    )

    def network(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network")

    try:
        with patch("urllib.request.urlopen", network):
            for blob, name in ((xxe, "run.gpx"), (laughs, "run.gpx"), (remote, "run.gpx"), (tcx, "run.tcx")):
                try:
                    parse_activity_file(blob, name)
                except ActivityFileError as exc:
                    if exc.code != "xml" or "SENTINEL-SECRET" in str(exc) or "root:" in str(exc):
                        raise AssertionError((exc.code, str(exc))) from None
                else:
                    raise AssertionError(name)
        if Path(marker).read_text(encoding="utf-8") != "SENTINEL-SECRET":
            raise AssertionError("marker changed")
    finally:
        os.remove(marker)
        os.rmdir(folder)


def test_traversal_names_are_refused() -> None:
    fit = _fit()
    _refused(fit, "../run.fit", "traversal")
    _refused(fit, "/tmp/run.fit", "traversal")
    _refused(fit, "foo/../../run.fit", "traversal")
    _refused(fit, "C:/run.fit", "traversal")
    _refused(fit, "a/\x00run.fit", "traversal")
    for name in ("../run.fit", "/tmp/run.gpx", "foo/../../run.tcx", "..\\run.fit"):
        _refused(_zip({name: fit}), "pack.zip", "traversal")
    _refused(_null_name_zip(), "pack.zip", "traversal")


def test_no_file_is_written() -> None:
    import builtins
    import os
    import tempfile
    from unittest.mock import patch

    source = MODULE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        for name in names:
            if name in ("tempfile", "urllib", "urllib.request", "pathlib"):
                raise AssertionError(name)
    if "extractall" in source or "NamedTemporaryFile" in source or "mkstemp" in source:
        raise AssertionError("temp file helper")
    folder = tempfile.mkdtemp(prefix="rio-activity-files-")
    previous = os.getcwd()
    real_open = builtins.open

    def guard(file: object, mode: str = "r", *args: object, **kwargs: object) -> object:
        text = mode if isinstance(mode, str) else ""
        if any(flag in text for flag in ("w", "a", "x", "+")):
            raise AssertionError(("write", file, mode))
        return real_open(file, mode, *args, **kwargs)

    try:
        os.chdir(folder)
        before = set(os.listdir(folder))
        with patch("builtins.open", guard), patch("tempfile.NamedTemporaryFile", guard), patch("tempfile.mkstemp", guard):
            rows = parse_activity_file(_fit(), "secret-name.fit")
            parse_activity_file(_gpx(), "run.gpx")
            parse_activity_file(_tcx(), "run.tcx")
            parse_activity_file(_zip({"day/run.fit": _fit()}), "pack.zip")
            parse_activity_file(gzip.compress(_gpx()), "run.gpx.gz")
        if not rows:
            raise AssertionError("row")
        if set(os.listdir(folder)) != before:
            raise AssertionError(os.listdir(folder))
    finally:
        os.chdir(previous)
        os.rmdir(folder)


def test_fit_gpx_and_tcx_match_to_row() -> None:
    fit = _fit()
    fit_row = _one_row(fit, "day/secret-name.fit")
    _same(fit_row, _hub(fit, distance=5000, moving=1500, elapsed=1600, laps=_work_laps()))
    _private(fit_row)
    if "secret-name" in _dump(fit_row) or HR_SENTINEL in _numbers(fit_row):
        raise AssertionError(fit_row)

    gpx = _gpx()
    gpx_row = _one_row(gpx, "run.gpx")
    _same(gpx_row, _hub(gpx, distance=1000, moving=600, elapsed=600, laps=None))
    _private(gpx_row)
    if "0.00899" in _dump(gpx_row):
        raise AssertionError(gpx_row)

    tcx = _tcx()
    tcx_row = _one_row(tcx, "run.tcx")
    laps = [
        {"type": "work", "distance": 2000, "elapsed_time": 400},
        {"type": "recovery", "distance": 2500, "elapsed_time": 500},
    ]
    _same(tcx_row, _hub(tcx, distance=4500, moving=900, elapsed=900, laps=laps))
    _private(tcx_row)
    dumped = _dump(tcx_row)
    if LAT_SENTINEL in dumped or LON_SENTINEL in dumped or "177" in dumped:
        raise AssertionError(dumped)
    if tcx_row["splits"][1]["role"] != "rest" or tcx_row["splits"][0]["role"] != "work":
        raise AssertionError(tcx_row["splits"])
    resting = _one_row(_tcx_intensity("Resting"), "run.tcx")
    if [step["role"] for step in resting["splits"]] != ["work", "rest"]:
        raise AssertionError(resting["splits"])
    legacy = _one_row(_tcx_intensity("Rest"), "run.tcx")
    if [step["role"] for step in legacy["splits"]] != ["work", "rest"]:
        raise AssertionError(legacy["splits"])


def test_fit_probe_keeps_watch_lap_roles_trigger_and_step() -> None:
    row = _one_row(_fit_probe(), "probe.fit")
    roles = [step.get("role") for step in row["splits"]]
    if roles != ["work", "rest", "work", "rest", "work"]:
        raise AssertionError(row["splits"])
    triggers = [step.get("trigger") for step in row["splits"]]
    steps = [step.get("wkt_step") for step in row["splits"]]
    if triggers != [0, 0, 0, 0, 2] or steps != [0, 1, 2, 3, 4]:
        raise AssertionError(row["splits"])
    _private(row)
    dumped = _dump(row)
    if LAT_SENTINEL in dumped or str(HR_SENTINEL) in dumped:
        raise AssertionError(dumped)


def test_zip_and_gz_match_the_inner_file() -> None:
    fit = _fit()
    direct = _one_row(fit, "run.fit")
    packed = _one_row(_zip({"day/run.fit": fit}), "pack.zip")
    if packed != direct:
        raise AssertionError((packed, direct))
    gpx = _gpx()
    plain = _one_row(gpx, "run.gpx")
    zipped = _one_row(gzip.compress(gpx), "exports/run.gpx.gz")
    if zipped != plain:
        raise AssertionError((zipped, plain))


def test_rows_do_not_count_or_anchor() -> None:
    row = _one_row(_fit(), "run.fit")
    if row["confirmed"] is not False or row["unconfirmed"] is not True:
        raise AssertionError(row)
    if row["counts"] is not False or row["pace_anchor"] is not False:
        raise AssertionError(row)
    if row["reason_code"] != REASON_HUB or row["source"] != SOURCE:
        raise AssertionError(row)
    if activity_counts(row) or counts_toward_number(row):
        raise AssertionError(row)
    if parse_activity_file(_fit(sport=2), "ride.fit") != []:
        raise AssertionError("ride")
    if parse_activity_file(_fit(sport=None), "run.fit")[0]["sport_type"] != "Run":
        raise AssertionError("missing sport")
    big = _one_row(_fit(big=True, record=False, dev=False, laps=False, header=14), "run.fit")
    _same(big, _hub(_fit(big=True, record=False, dev=False, laps=False, header=14), distance=1000, moving=300, elapsed=300, laps=None))


def test_encrypted_zip_is_refused() -> None:
    blob = bytearray(_zip({"run.fit": _fit()}))
    start = blob.find(b"PK\x01\x02")
    flags = int.from_bytes(blob[start + 8 : start + 10], "little") | 0x1
    blob[start + 8 : start + 10] = flags.to_bytes(2, "little")
    _refused(bytes(blob), "pack.zip", "malformed")


def test_unsupported_type_is_refused() -> None:
    _refused(b"hello", "notes.txt", "type")
    _refused(b"", "run.fit", "empty")


def _refused(payload: bytes, name: str, code: str) -> None:
    try:
        parse_activity_file(payload, name)
    except ActivityFileError as exc:
        if exc.code != code:
            raise AssertionError((code, exc.code, str(exc))) from None
        return
    raise AssertionError(code)


def _one_row(payload: bytes, name: str) -> dict:
    rows = parse_activity_file(payload, name)
    if len(rows) != 1:
        raise AssertionError(rows)
    return rows[0]


def _hub(payload: bytes, *, distance: int, moving: int, elapsed: int, laps: list | None) -> dict:
    body = {
        "id": "f" + hashlib.sha256(payload).hexdigest()[:16],
        "type": "Run",
        "name": "Run",
        "start_date_local": STAMP,
        "distance": distance,
        "moving_time": moving,
        "elapsed_time": elapsed,
    }
    if laps:
        body["icu_intervals"] = laps
    return body


def _private(row: dict) -> None:
    if _banned(row):
        raise AssertionError(row)


def _banned(value: object) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _BANNED or _banned(item):
                return True
        return False
    if isinstance(value, list):
        return any(_banned(item) for item in value)
    return False


def _dump(row: dict) -> str:
    return str(row)


def _numbers(value: object) -> list:
    found = []
    if isinstance(value, dict):
        for item in value.values():
            found.extend(_numbers(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_numbers(item))
    else:
        found.append(value)
    return found


def _work_laps() -> list[dict]:
    return [
        {"type": "work", "distance": 2000, "elapsed_time": 400},
        {"type": "work", "distance": 3000, "elapsed_time": 1100},
    ]


def _fit(
    *,
    sport: int | None = 1,
    big: bool = False,
    record: bool = True,
    dev: bool = True,
    laps: bool = True,
    header: int = 12,
) -> bytes:
    if big:
        data = _definition(0, 18, _SESSION, big=True) + _session_payload(0, sport=1, elapsed=300, moving=300, distance=1000, big=True)
        return _wrap(data, header_size=header, crc=True)
    parts = b""
    if record:
        parts += _definition(0, 20, _RECORD) + bytes([0x80, HR_SENTINEL])
    lap_local = 1
    session_local = 2
    if laps:
        parts += _definition(lap_local, 19, _LAP)
        parts += _lap_payload(lap_local, 400, 2000)
        parts += _lap_payload(lap_local, 1100, 3000)
    parts += _definition(session_local, 18, _session_fields(sport), dev_size=2 if dev else 0)
    parts += _session_payload(
        session_local,
        sport=sport,
        elapsed=1600,
        moving=1500,
        distance=5000,
        dev=b"\xab\xcd" if dev else b"",
    )
    return _wrap(parts, header_size=header, crc=True)


def _session_fields(sport: int | None) -> tuple:
    if sport is None:
        return tuple(field for field in _SESSION if field[0] != 5)
    return _SESSION


def _definition(local: int, global_num: int, fields: tuple, *, big: bool = False, dev_size: int = 0) -> bytes:
    head = 0x40 | local
    if dev_size:
        head |= 0x20
    endian = "big" if big else "little"
    body = bytes([0, 1 if big else 0]) + global_num.to_bytes(2, endian) + bytes([len(fields)])
    for number, size, base in fields:
        body += bytes([number, size, base])
    if dev_size:
        body += bytes([1, 0, dev_size, 0])
    return bytes([head]) + body


def _session_payload(local: int, *, sport: int | None, elapsed: int, moving: int, distance: int, big: bool = False, dev: bytes = b"") -> bytes:
    endian = "big" if big else "little"
    payload = RAW_START.to_bytes(4, endian)
    if sport is not None:
        payload += bytes([sport])
    payload += (elapsed * 1000).to_bytes(4, endian)
    payload += (moving * 1000).to_bytes(4, endian)
    payload += (distance * 100).to_bytes(4, endian)
    payload += (0).to_bytes(2, endian)
    payload += (2 if not big else 0).to_bytes(2, endian)
    payload += dev
    return bytes([local]) + payload


def _lap_payload(local: int, seconds: int, distance: int) -> bytes:
    ms = (seconds * 1000).to_bytes(4, "little")
    dist = (distance * 100).to_bytes(4, "little")
    return bytes([local]) + ms + ms + dist


_LAP_PROBE = ((7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86), (23, 1, 0x00), (24, 1, 0x00), (71, 2, 0x84))


def _fit_probe() -> bytes:
    laps = (
        (90, 400, 0, 0, 0),
        (60, 200, 1, 0, 1),
        (88, 400, 0, 0, 2),
        (70, 200, 4, 0, 3),
        (300, 1000, 0, 2, 4),
    )
    parts = _definition(1, 19, _LAP_PROBE)
    for seconds, distance, intensity, trigger, step in laps:
        parts += _lap_probe_payload(1, seconds, distance, intensity, trigger, step)
    parts += _definition(2, 18, _SESSION)
    parts += _session_payload_laps(2, sport=1, elapsed=608, moving=608, distance=2200, laps=5)
    return _wrap(parts)


def _session_payload_laps(
    local: int,
    *,
    sport: int,
    elapsed: int,
    moving: int,
    distance: int,
    laps: int,
) -> bytes:
    payload = RAW_START.to_bytes(4, "little")
    payload += bytes([sport])
    payload += (elapsed * 1000).to_bytes(4, "little")
    payload += (moving * 1000).to_bytes(4, "little")
    payload += (distance * 100).to_bytes(4, "little")
    payload += (0).to_bytes(2, "little")
    payload += laps.to_bytes(2, "little")
    return bytes([local]) + payload


def _lap_probe_payload(local: int, seconds: int, distance: int, intensity: int, trigger: int, step: int) -> bytes:
    ms = (seconds * 1000).to_bytes(4, "little")
    dist = (distance * 100).to_bytes(4, "little")
    return bytes([local]) + ms + ms + dist + bytes([intensity, trigger]) + step.to_bytes(2, "little")


def _wrap(data: bytes, *, header_size: int = 12, crc: bool = False) -> bytes:
    head = bytes([header_size, 0x20]) + (2132).to_bytes(2, "little") + len(data).to_bytes(4, "little") + b".FIT"
    if header_size == 14:
        head += b"\x12\x34"
    blob = head + data
    if crc:
        blob += b"\x00\x00"
    return blob


def _gpx() -> bytes:
    lat = 1000 / 6_371_000 * 180 / math.pi
    return (
        '<?xml version="1.0"?>'
        '<gpx xmlns="http://www.topografix.com/GPX/1/1">'
        "<trk><trkseg>"
        '<trkpt lat="0" lon="0"><time>2026-06-01T12:00:00Z</time></trkpt>'
        f'<trkpt lat="{lat:.8f}" lon="0"><time>2026-06-01T12:10:00Z</time></trkpt>'
        "</trkseg></trk></gpx>"
    ).encode()


def _tcx() -> bytes:
    return _tcx_intensity("Resting")


def _tcx_intensity(intensity: str) -> bytes:
    return (
        '<?xml version="1.0"?>'
        '<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'xsi:schemaLocation="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2 '
        'http://www.garmin.com/xmlschemas/TrainingCenterDatabasev2.xsd">'
        "<Activities><Activity Sport=\"Running\">"
        "<Id>2026-06-01T12:00:00Z</Id>"
        '<Lap StartTime="2026-06-01T12:00:00Z">'
        "<TotalTimeSeconds>400</TotalTimeSeconds>"
        "<DistanceMeters>2000</DistanceMeters>"
        "<Intensity>Active</Intensity>"
        f"<HeartRateBpm><Value>{HR_SENTINEL}</Value></HeartRateBpm>"
        "<Track><Trackpoint><Position>"
        f"<LatitudeDegrees>{LAT_SENTINEL}</LatitudeDegrees>"
        f"<LongitudeDegrees>{LON_SENTINEL}</LongitudeDegrees>"
        "</Position></Trackpoint></Track></Lap>"
        '<Lap StartTime="2026-06-01T12:06:40Z">'
        "<TotalTimeSeconds>500.0</TotalTimeSeconds>"
        "<DistanceMeters>2500</DistanceMeters>"
        f"<Intensity>{intensity}</Intensity></Lap>"
        "</Activity></Activities></TrainingCenterDatabase>"
    ).encode()


def _null_name_zip() -> bytes:
    """A stored zip whose filename keeps a null that ZipInfo.filename drops."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("zz.fit", _fit())
    blob = buffer.getvalue()
    if blob.count(b"zz.fit") != 2:
        raise AssertionError(blob.count(b"zz.fit"))
    return blob.replace(b"zz.fit", b"z\x00.fit")


def _zip(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)
    return buffer.getvalue()


def _one(blob: bytes) -> zipfile.ZipInfo:
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        return archive.infolist()[0]


def _declare_sizes(blob: bytes, file_size: int, compress_size: int) -> bytes:
    patched = bytearray(blob)
    start = patched.find(b"PK\x01\x02")
    if start < 0:
        raise AssertionError("central directory")
    patched[start + 20 : start + 24] = compress_size.to_bytes(4, "little")
    patched[start + 24 : start + 28] = file_size.to_bytes(4, "little")
    return bytes(patched)


def _same(row: dict, body: dict) -> None:
    expect = to_row(body)
    if row != expect:
        raise AssertionError((row, expect))
