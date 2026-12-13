# activity_source.py — which activity rows may supply a number.

"""A rio record counts. A row the runner confirmed counts.

A number still derived from Strava does not. That covers a total, a count,
an average, a trend, a zone breakdown, and a learned pace. The run itself
can stay on the owner's list. Reason code activity_strava_excluded names
each response that left one of those numbers out.
"""

from __future__ import annotations

REASON_STRAVA_EXCLUDED = "activity_strava_excluded"

_RIO_SOURCES = frozenset({"rio", "confirmed"})
_RIO_CODES = frozenset({"activity_manual_run", "activity_runner_confirmed"})


def rio_record(row: object) -> bool:
    """A value rio stored because the runner entered it, or confirmed it."""
    if not isinstance(row, dict):
        return False
    if row.get("source") in _RIO_SOURCES or row.get("confirmed") is True:
        return True
    codes = row.get("reason_codes")
    if not isinstance(codes, list):
        return False
    return any(code in _RIO_CODES for code in codes)


def strava_activity(row: object) -> bool:
    """An imported run. The id still marks it after a season drops source."""
    if not isinstance(row, dict):
        return False
    if row.get("source") == "strava":
        return True
    ident = row.get("id")
    return isinstance(ident, str) and ident.startswith("strava-")


def unconfirmed_strava_result(row: object) -> bool:
    """A session result filled from Strava laps that the athlete has not confirmed.

    The row is stored so the athlete can tap Confirm. Until then it sets no
    mark, completion, count, recap line, chart point, or pace target.
    Confirming writes a rio result, the same shape as a typed one.
    """
    if not isinstance(row, dict) or row.get("confirmed") is True:
        return False
    if row.get("source") in ("rio", "confirmed", "runner_confirmed"):
        return False
    return row.get("source") == "strava"


def strava_derived(row: object) -> bool:
    """Distance, time, pace, heart rate, laps, streams, or zone seconds from Strava.

    A rio record is not derived, even when it remembers a Strava id.
    The same exclusion holds for a value Intervals forwarded that is still
    a Strava derivation.
    """
    if not isinstance(row, dict) or rio_record(row):
        return False
    if strava_activity(row) or row.get("derived_from") == "strava":
        return True
    ident = row.get("strava_id")
    if isinstance(ident, bool):
        return False
    if isinstance(ident, int):
        return ident > 0
    return isinstance(ident, str) and bool(ident.strip())


def counts_toward_number(row: object) -> bool:
    """True when this row may feed a total, count, average, trend, zone, or learned pace."""
    if not isinstance(row, dict):
        return False
    if rio_record(row):
        return True
    return not strava_derived(row)


def counting_rows(rows: object) -> list:
    """The rows that may supply a number, in the same order."""
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and counts_toward_number(row)]


def strava_left_out(rows: object) -> bool:
    """True when a Strava-derived row is present and so was left out of a number."""
    if not isinstance(rows, list):
        return False
    return any(strava_derived(row) for row in rows)


def stamp_reason(body: dict, excluded: bool) -> dict:
    """Record activity_strava_excluded once when a surface left a Strava number out."""
    if not excluded or not isinstance(body, dict):
        return body
    found = body.get("reason_codes")
    codes = [code for code in found if isinstance(code, str)] if isinstance(found, list) else []
    if REASON_STRAVA_EXCLUDED not in codes:
        codes.append(REASON_STRAVA_EXCLUDED)
    body["reason_codes"] = codes
    return body
