# counting.py — the activity-number rule for the screens.

"""Display modules read the rule from here.

The rule itself lives in engines.activity_source. A rio record counts.
A Strava-derived number does not.
"""

from engines.activity_source import (
    REASON_STRAVA_EXCLUDED,
    counting_rows,
    counts_toward_number,
    stamp_reason,
    strava_derived,
    strava_left_out,
    unconfirmed_strava_result,
)

__all__ = [
    "REASON_STRAVA_EXCLUDED",
    "counting_rows",
    "counts_toward_number",
    "stamp_reason",
    "strava_derived",
    "strava_left_out",
    "unconfirmed_strava_result",
]
