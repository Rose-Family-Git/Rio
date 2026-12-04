# garmin_attribution.py — the visible Garmin label on a run.

"""A Garmin run is shown as Garmin, plus the device model when we have one.

The label sits next to the run. It is not a mark and it does not make the
run count. Reason code garmin_attributed is stored on the display row.
"""

from __future__ import annotations

from html import escape

GARMIN_ATTRIBUTED = "garmin_attributed"
_DEVICE_LIMIT = 80
_GARMIN_SOURCES = frozenset({"garmin", "garmin_connect", "garminconnect"})


def device_name(value: object) -> str | None:
    """A device name safe to store and show. Blank and control characters are dropped."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or any(ord(char) < 32 for char in text):
        return None
    if len(text) > _DEVICE_LIMIT:
        text = text[:_DEVICE_LIMIT].rstrip()
    return text or None


def _token(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return "_".join(value.split()).lower().replace("-", "_")


def _garmin_source(token: str) -> bool:
    return token in _GARMIN_SOURCES or token.startswith("garmin_")


def _device_from(row: dict) -> str:
    for key in ("device_name", "device", "device_model"):
        found = device_name(row.get(key))
        if found:
            return found
    return ""


def _garmin_word(text: str) -> bool:
    folded = text.lower()
    start = 0
    while True:
        at = folded.find("garmin", start)
        if at < 0:
            return False
        before = at == 0 or not folded[at - 1].isalpha()
        after_at = at + len("garmin")
        after = after_at == len(folded) or not folded[after_at].isalpha()
        if before and after:
            return True
        start = at + 1


def is_garmin(row: object) -> bool:
    """True when the source flag or the device name says Garmin. The activity name does not."""
    if not isinstance(row, dict):
        return False
    for key in ("origin", "source", "activity_source", "external_source"):
        if _garmin_source(_token(row.get(key))):
            return True
    device = _device_from(row)
    return bool(device) and _garmin_word(device)


def garmin_attribution(row: object) -> str | None:
    """Garmin, or Garmin and the model. None when the run is not from Garmin."""
    if not isinstance(row, dict) or not is_garmin(row):
        return None
    device = _device_from(row)
    if not device:
        return "Garmin"
    if not _garmin_word(device):
        return f"Garmin {device}"
    rest = device
    while rest.lower().startswith("garmin") and (len(rest) == len("garmin") or not rest[len("garmin")].isalpha()):
        rest = rest[len("garmin") :].strip(" -")
    rest = " ".join(rest.split())
    if rest and device.lower().startswith("garmin"):
        return f"Garmin {rest}"
    if not rest:
        return "Garmin"
    at = device.lower().find("garmin")
    tail = " ".join(device[at + len("garmin") :].split()).strip(" -")
    if tail:
        return f"Garmin {tail}"
    return "Garmin"


def label_fields(row: object) -> dict:
    """Device name and origin kept on the season record. Other fields stay out."""
    if not isinstance(row, dict):
        return {}
    extra: dict = {}
    device = device_name(row.get("device_name") or row.get("device") or row.get("device_model"))
    if device:
        extra["device_name"] = device
    probe = dict(row)
    probe.update(extra)
    if is_garmin(probe):
        extra["origin"] = "garmin"
    return extra


def keep_garmin_fields(previous: object, incoming: dict) -> dict:
    """A stored Garmin label survives a row that no longer carries the device name."""
    merged = dict(incoming)
    if isinstance(previous, dict) and not device_name(merged.get("device_name")):
        device = device_name(previous.get("device_name"))
        if device:
            merged["device_name"] = device
    if is_garmin(merged):
        merged["origin"] = "garmin"
    elif merged.get("origin") == "garmin":
        merged.pop("origin", None)
    return merged


def _amount(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return value > 0


def chart_attribution(cards: object, *, kind: str = "any") -> str:
    """One line for a chart built from these cards. Several models collapse to Garmin.

    A card that does not count, or that did not supply the plotted value, is left out.
    """
    if not isinstance(cards, list):
        return ""
    labels: list[str] = []
    seen: set[str] = set()
    for card in cards:
        if not isinstance(card, dict) or card.get("counts") is False:
            continue
        if kind == "meters" and not _amount(card.get("meters")):
            continue
        if kind == "heart" and not _amount(card.get("heart_rate")):
            continue
        label = card.get("attribution")
        if not isinstance(label, str):
            continue
        text = " ".join(label.split())
        if not text or text in seen:
            continue
        seen.add(text)
        labels.append(text)
    if not labels:
        return ""
    if len(labels) == 1:
        return labels[0]
    return "Garmin"


def attribution_for_rows(rows: object, kind: str) -> str:
    """The chart line for stored activities. A Strava-derived row does not feed the chart."""
    from engines.activity_source import counts_toward_number

    if not isinstance(rows, list):
        return ""
    cards = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        label = garmin_attribution(row)
        if not label or not counts_toward_number(row):
            continue
        meters = None
        for key in ("meters", "work_m", "distance", "distance_m"):
            if _amount(row.get(key)):
                meters = row.get(key)
                break
        heart = row.get("heart_rate") if _amount(row.get("heart_rate")) else row.get("average_hr")
        cards.append(
            {
                "attribution": label,
                "counts": True,
                "meters": meters if _amount(meters) else 0,
                "heart_rate": heart if _amount(heart) else 0,
            }
        )
    return chart_attribution(cards, kind=kind)


def present_activities(rows: object) -> object:
    """The same list, with a Garmin label on each Garmin run. Stored rows are not edited."""
    if not isinstance(rows, list):
        return rows
    shown = []
    for row in rows:
        if not isinstance(row, dict):
            shown.append(row)
            continue
        label = garmin_attribution(row)
        if not label:
            shown.append(row)
            continue
        copy = dict(row)
        copy["attribution"] = label
        copy["attribution_reason"] = GARMIN_ATTRIBUTED
        shown.append(copy)
    return shown


def attribution_html(label: object) -> str:
    """The visible line. Empty when there is nothing to show."""
    if not isinstance(label, str):
        return ""
    text = " ".join(label.split())
    if not text:
        return ""
    return f'<p class="rio-run-attribution">{escape(text)}</p>'
