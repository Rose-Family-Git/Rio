# hr_stream.py — normalize, pack, and unpack native heart-rate samples.

"""One record shape from Intervals streams, FIT records, and TCX trackpoints.

t_s is seconds from the first sample, taken from timestamps. Cadence is
steps per minute when the source unit is known. Packed storage is gzip of
packed-v1 bytes. Samples are not downsampled and carry no quality flags.
"""

from __future__ import annotations

import gzip
import math
import struct
from datetime import datetime, timezone

from engines.hr_config import HR_BOUND_HIGH, HR_BOUND_LOW

ENCODING = "packed-v1-gzip"
VERSION = 1
FLAG_ALT = 1
HEADER = struct.Struct("<4sBBI")  # magic, version, flags, count
SAMPLE = struct.Struct("<IBBH")  # t_s, hr, cadence, speed_cms
SAMPLE_ALT = struct.Struct("<IBBHh")  # plus alt_m
MAGIC = b"RHS1"
MAX_SAMPLES = 20_000
HR_MIN = HR_BOUND_LOW
HR_MAX = HR_BOUND_HIGH
CADENCE_KEEP_LOW = 120
CADENCE_KEEP_HIGH = 230
CADENCE_MIN = 60
CADENCE_MAX = 230


def normalize_record(
    *,
    source: str,
    activity_id: str,
    start_time: object,
    times: list,
    hr: list,
    cadence: list | None = None,
    speed: list | None = None,
    altitude: list | None = None,
    cadence_kind: str = "auto",
    avg_hr: object = None,
    max_hr: object = None,
) -> dict | None:
    """Align streams to time, drop missing HR zeros, and normalize cadence."""
    if source not in ("intervals", "fit", "tcx"):
        return None
    if not isinstance(activity_id, str) or not activity_id.strip():
        return None
    if not isinstance(times, list) or not times:
        return None
    count = min(
        len(times),
        len(hr) if isinstance(hr, list) else 0,
        MAX_SAMPLES,
    )
    if count < 1:
        return None
    origin = _origin(times[0], start_time)
    samples = []
    raw_cadence = []
    for index in range(count):
        t_s = _t_s(times[index], origin, index)
        if t_s is None:
            continue
        bpm = _hr(hr[index] if isinstance(hr, list) and index < len(hr) else None)
        cad = None
        if isinstance(cadence, list) and index < len(cadence):
            cad = _number(cadence[index])
        spd = None
        if isinstance(speed, list) and index < len(speed):
            spd = _number(speed[index])
        alt = None
        if isinstance(altitude, list) and index < len(altitude):
            alt = _number(altitude[index])
        samples.append(
            {
                "t_s": t_s,
                "hr": bpm,
                "speed_mps": spd,
                "cadence_spm": cad,
                "alt_m": alt,
            }
        )
        if cad is not None:
            raw_cadence.append(cad)
    if not samples:
        return None
    unit, scaled = _cadence_unit(raw_cadence, cadence_kind)
    if unit == "none":
        for sample in samples:
            sample["cadence_spm"] = None
    elif scaled:
        for sample in samples:
            value = sample.get("cadence_spm")
            sample["cadence_spm"] = None if value is None else value * 2
    kept = []
    for sample in samples:
        cad = sample.get("cadence_spm")
        if cad is not None and (cad < CADENCE_MIN or cad > CADENCE_MAX):
            sample["cadence_spm"] = None
        kept.append(sample)
    summary_avg = _summary(avg_hr)
    summary_max = _summary(max_hr)
    if summary_avg is None or summary_max is None:
        rates = [sample["hr"] for sample in kept if isinstance(sample.get("hr"), int)]
        if rates:
            if summary_avg is None:
                summary_avg = int(round(sum(rates) / len(rates)))
            if summary_max is None:
                summary_max = max(rates)
    return {
        "source": source,
        "activity_id": activity_id.strip(),
        "start_time": _stamp(start_time),
        "samples": kept,
        "summary": {"avg_hr": summary_avg, "max_hr": summary_max},
        "cadence_unit": unit,
    }


def pack_samples(record: dict) -> bytes:
    """Pack native samples and gzip them. Raises ValueError on a bad record."""
    samples = record.get("samples") if isinstance(record, dict) else None
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples")
    if len(samples) > MAX_SAMPLES:
        samples = samples[:MAX_SAMPLES]
    has_alt = any(_alt(sample.get("alt_m")) is not None for sample in samples if isinstance(sample, dict))
    flags = FLAG_ALT if has_alt else 0
    blob = bytearray(HEADER.pack(MAGIC, VERSION, flags, len(samples)))
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("sample")
        t_s = _uint(sample.get("t_s"), 0, 0xFFFFFFFF)
        hr = _byte_or_zero(sample.get("hr"))
        cad = _byte_or_zero(sample.get("cadence_spm"))
        speed = _speed_cms(sample.get("speed_mps"))
        if has_alt:
            alt = _alt(sample.get("alt_m"))
            blob.extend(SAMPLE_ALT.pack(t_s, hr, cad, speed, 0 if alt is None else alt))
        else:
            blob.extend(SAMPLE.pack(t_s, hr, cad, speed))
    return gzip.compress(bytes(blob), compresslevel=9, mtime=0)


def unpack_samples(blob: object) -> dict | None:
    """The packed record, or None when the bytes are missing or malformed."""
    raw = _as_bytes(blob)
    if raw is None:
        return None
    try:
        data = gzip.decompress(raw)
    except (OSError, EOFError, gzip.BadGzipFile):
        return None
    if len(data) < HEADER.size:
        return None
    magic, version, flags, count = HEADER.unpack_from(data, 0)
    if magic != MAGIC or version != VERSION or count > MAX_SAMPLES:
        return None
    has_alt = bool(flags & FLAG_ALT)
    width = SAMPLE_ALT.size if has_alt else SAMPLE.size
    need = HEADER.size + count * width
    if len(data) < need:
        return None
    samples = []
    offset = HEADER.size
    for _ in range(count):
        if has_alt:
            t_s, hr, cad, speed, alt = SAMPLE_ALT.unpack_from(data, offset)
            alt_m = None if alt == 0 and hr == 0 and cad == 0 and speed == 0 else int(alt)
        else:
            t_s, hr, cad, speed = SAMPLE.unpack_from(data, offset)
            alt_m = None
        samples.append(
            {
                "t_s": int(t_s),
                "hr": None if hr == 0 else int(hr),
                "cadence_spm": None if cad == 0 else int(cad),
                "speed_mps": None if speed == 0 else speed / 100.0,
                "alt_m": alt_m,
            }
        )
        offset += width
    return {"samples": samples, "sample_count": count, "encoding": ENCODING}


def zone_payload(record: dict) -> dict | None:
    """Shape parse_hr_stream expects, plus cadence and speed for later reads."""
    samples = record.get("samples") if isinstance(record, dict) else None
    if not isinstance(samples, list) or len(samples) < 2:
        return None
    times = []
    rates = []
    cadence = []
    speed = []
    altitude = []
    saw_alt = False
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        t_s = sample.get("t_s")
        if isinstance(t_s, bool) or not isinstance(t_s, (int, float)):
            continue
        times.append(int(t_s))
        hr = sample.get("hr")
        rates.append(int(hr) if isinstance(hr, int) and not isinstance(hr, bool) else 0)
        cad = sample.get("cadence_spm")
        cadence.append(int(cad) if isinstance(cad, (int, float)) and not isinstance(cad, bool) else 0)
        spd = sample.get("speed_mps")
        speed.append(float(spd) if isinstance(spd, (int, float)) and not isinstance(spd, bool) else 0.0)
        alt = sample.get("alt_m")
        if isinstance(alt, (int, float)) and not isinstance(alt, bool) and alt != 0:
            altitude.append(float(alt))
            saw_alt = True
        else:
            altitude.append(None)
    if len(times) < 2:
        return None
    payload = {
        "time": {"data": times},
        "heartrate": {"data": rates},
        "cadence": {"data": cadence},
        "speed": {"data": speed},
        "cadence_unit": record.get("cadence_unit") or "none",
    }
    if saw_alt:
        payload["altitude"] = {"data": altitude}
    return payload


def fit_cadence_spm(cadence: object, fractional: object = None) -> float | None:
    """FIT running cadence is per leg. SPM = (cadence + fractional) * 2."""
    whole = _number(cadence)
    if whole is None:
        return None
    frac = _number(fractional) or 0.0
    if frac > 1:
        frac = frac / 128.0
    return (whole + frac) * 2.0


def intervals_streams(payload: object) -> dict | None:
    """Key an Intervals /streams.json array by type."""
    if not isinstance(payload, list):
        return None
    found = {}
    for item in payload:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        data = item.get("data")
        if isinstance(kind, str) and isinstance(data, list):
            found[kind] = data
    if "time" not in found or "heartrate" not in found:
        return None
    return found


def _cadence_unit(values: list, kind: str) -> tuple[str, bool]:
    if kind == "unknown":
        return "unknown", False
    if kind == "spm":
        return ("spm", False) if values else ("none", False)
    if not values:
        return "none", False
    ordered = sorted(values)
    mid = ordered[len(ordered) // 2]
    doubled = False
    if kind == "intervals" or mid < CADENCE_KEEP_LOW:
        mid = mid * 2
        doubled = True
    if mid < CADENCE_MIN or mid > CADENCE_MAX:
        return "none", False
    if kind != "intervals" and CADENCE_KEEP_LOW <= ordered[len(ordered) // 2] <= CADENCE_KEEP_HIGH:
        return "spm", False
    return "spm", doubled


def _origin(first: object, start_time: object) -> float | None:
    stamp = _epoch(first)
    if stamp is not None:
        return stamp
    number = _number(first)
    if number is not None:
        return number
    return _epoch(start_time)


def _t_s(value: object, origin: float | None, index: int) -> int | None:
    stamp = _epoch(value)
    if stamp is not None and origin is not None:
        delta = stamp - origin
        if delta < 0:
            return None
        return int(round(delta))
    number = _number(value)
    if number is not None:
        if origin is not None and origin > 10_000:
            delta = number - origin
            if delta < 0:
                return None
            return int(round(delta))
        if number >= 0:
            return int(round(number if origin is None else number - (origin or 0)))
    if origin is None:
        return index
    return None


def _hr(value: object) -> int | None:
    number = _number(value)
    if number is None or number <= 0:
        return None
    bpm = int(round(number))
    if bpm < 1 or bpm > 255:
        return None
    return bpm


def _summary(value: object) -> int | None:
    number = _number(value)
    if number is None:
        return None
    bpm = int(round(number))
    if bpm < HR_MIN or bpm > HR_MAX:
        return None
    return bpm


def _speed_cms(value: object) -> int:
    number = _number(value)
    if number is None or number <= 0:
        return 0
    cms = int(round(number * 100.0))
    if cms < 0:
        return 0
    if cms > 65535:
        return 65535
    return cms


def _alt(value: object) -> int | None:
    number = _number(value)
    if number is None:
        return None
    whole = int(round(number))
    if whole < -32768:
        return -32768
    if whole > 32767:
        return 32767
    return whole


def _byte_or_zero(value: object) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, (int, float)):
        whole = int(round(float(value)))
        if whole <= 0:
            return 0
        if whole > 255:
            return 255
        return whole
    return 0


def _uint(value: object, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return low
    whole = int(value)
    if whole < low:
        return low
    if whole > high:
        return high
    return whole


def _number(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        if value != value or math.isinf(value):
            return None
        return float(value)
    if isinstance(value, str) and value.strip():
        try:
            number = float(value.strip())
        except ValueError:
            return None
        if number != number or math.isinf(number):
            return None
        return number
    return None


def _epoch(value: object) -> float | None:
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.timestamp()
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            moment = datetime.fromisoformat(text)
        except ValueError:
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.timestamp()
    return None


def _stamp(value: object) -> str:
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()
    return ""


def _as_bytes(blob: object) -> bytes | None:
    if isinstance(blob, memoryview):
        return blob.tobytes()
    if isinstance(blob, bytearray):
        return bytes(blob)
    if isinstance(blob, bytes):
        return blob
    if isinstance(blob, str) and blob:
        text = blob.strip()
        if text.startswith("\\x"):
            try:
                return bytes.fromhex(text[2:])
            except ValueError:
                return None
        try:
            import base64

            return base64.b64decode(text, validate=False)
        except Exception:
            return None
    return None
