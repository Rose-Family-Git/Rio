# explain.py — prose for a stored classification, a prescription, and a decision. No scores.

"""Paragraphs only. This file is the only place a model is allowed.

A prescription paragraph copies the template id prescribe() already chose.
A decision paragraph copies the template id and the reason codes already
stored on a planned row. Neither decodes an id into reps, rest, or distances.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

WORD_LIMIT = 60

# Recorded spend stops here. $25, in microdollars.
SPEND_CAP_MICRO_USD = 25_000_000

# Used when price env vars are unset. High on purpose: recorded spend reaches
# $25 before a typical model's invoice does. Set the env vars if the real
# price is higher.
DEFAULT_INPUT_USD_PER_MILLION = 150.0
DEFAULT_OUTPUT_USD_PER_MILLION = 600.0

# The four fields in rio/v0.1/goal.yml. Unknown stays the word that is written.
GOAL_FIELDS = (
    "current_mark",
    "target_time",
    "target_date",
    "limiting_capacities",
)

# Plain words for reason codes. The paragraph may not add physiology past these.
REASON_TEXT = {
    "no_pattern": "no pattern matched",
    "rest_missing": "rest is missing",
    "conflicting_rules": "two rules fired",
    "work_60_150m": "most of the work steps are 60–150 m",
    "work_30_150m": "the work steps are 30–150 m",
    "rest_gt_2min": "rest is longer than 2 minutes",
    "rest_ge_90s": "rest is at least 90 seconds",
    "rest_ge_2min": "rest is at least 2 minutes",
    "pace_mv_ratio": "the pace is at or faster than the race-rep floor",
    "work_200_300m": "the work steps are 200–300 m",
    "work_150_300m": "the work steps are 150–300 m",
    "work_800m": "the work steps are 800 m",
    "continuous_long": "it is one continuous long run",
    "continuous_tempo": "it is one continuous tempo run",
    "work_300_500m": "the work steps are 300–500 m",
    "work_600_1000m": "the work steps are 600–1000 m",
    "work_500_600m": "the work steps are 500–600 m",
    "broken_800": "it is a broken 800",
    "pace_band_anaerobic": "the pace is on the hard band",
    "cruise_longer_than_800": "it is a cruise longer than 800 m",
    "pace_line_threshold": "the pace is the threshold line",
    "rest_60_120s": "rest is 60–120 seconds",
    "pace_near_reference_800": "the pace is near the reference 800",
    "pace_strong_slower_than_reference_800": "the pace is strong but slower than the reference 800",
    "pace_line_aerobic_power": "the line labeled the pace",
    "pace_easy_cutoff_1_55": "the pace is at the easy cutoff",
    "continuous_easy": "it is one continuous easy run",
    "continuous_pace": "it is one continuous run",
    "pace_band_steady": "the pace is the steady band",
    "talkable": "it could be done while talking",
    "single_800m": "it is a single 800 m",
    "race_effort": "it is a race effort",
}

FAMILY_TEXT = {
    "speed_endurance": "speed endurance",
    "anaerobic_capacity": "anaerobic capacity",
    "aerobic_power": "aerobic power",
    "race_readiness": "race readiness",
    "max_velocity": "max velocity",
    "threshold": "threshold",
    "steady": "steady",
    "aerobic": "aerobic",
    "tempo": "tempo",
    "long_run": "long run",
    "speed": "speed",
    "unsure": "unsure",
}

# Snippets a rephrase has to keep. Digits match on their own, not inside 200 or 120.
REASON_MARKS = {
    "no_pattern": ("pattern",),
    "rest_missing": ("rest", "missing"),
    "conflicting_rules": ("two", "rules"),
    "work_60_150m": ("60", "150"),
    "work_30_150m": ("30", "150"),
    "rest_gt_2min": ("2", "minute"),
    "rest_ge_90s": ("90",),
    "rest_ge_2min": ("2", "minute"),
    "pace_mv_ratio": ("floor",),
    "work_200_300m": ("200", "300"),
    "work_150_300m": ("150", "300"),
    "work_800m": ("800",),
    "continuous_long": ("continuous", "long"),
    "continuous_tempo": ("continuous", "tempo"),
    "work_300_500m": ("300", "500"),
    "work_600_1000m": ("600", "1000"),
    "work_500_600m": ("500", "600"),
    "broken_800": ("broken", "800"),
    "pace_band_anaerobic": ("hard", "band"),
    "cruise_longer_than_800": ("cruise", "800"),
    "pace_line_threshold": ("threshold", "line"),
    "rest_60_120s": ("60", "120"),
    "pace_near_reference_800": ("near", "800"),
    "pace_strong_slower_than_reference_800": ("strong", "slower", "800"),
    "pace_line_aerobic_power": ("line",),
    "pace_easy_cutoff_1_55": ("easy", "cutoff"),
    "continuous_easy": ("continuous", "easy"),
    "continuous_pace": ("continuous",),
    "pace_band_steady": ("steady", "band"),
    "talkable": ("talk",),
    "single_800m": ("800",),
    "race_effort": ("race",),
}

# A rephrase may not introduce these. They are not in the reason codes.
BANNED = (
    "you should",
    "try to",
    "recommend",
    "lactate",
    "vo2",
    "mitochondri",
    "glycogen",
    "heart rate",
    "neuromuscular",
)

PROMPT = """Rephrase the paragraph below in one paragraph under 60 words.
Keep the same family and every reason code.
Do not add training advice.
Do not add physiology that was not already in the paragraph.
Do not change or suggest a different family.
If the paragraph says the rules were unsure, keep that.
Cheesy is allowed. A wrong family is not.
Return the paragraph only.

"""

# Plain words for prescription reason codes. No reps, rest, or distances.
PRESCRIPTION_REASON_TEXT = {
    "no_quality_after_high_recovery": "no quality the day after a high recovery cost",
    "no_second_hard_day": "no second hard day",
    "no_back_to_back_speed_endurance": "no speed endurance on the next day",
    "closed_menu_only": "only a template already on the menu",
    "prefer_gap": "it trains a limiting capacity that is low or decaying",
    "prefer_variety": "it is a capacity not deposited in the last three days",
}

PRESCRIPTION_REASON_MARKS = {
    "no_quality_after_high_recovery": ("quality", "high", "recovery"),
    "no_second_hard_day": ("second", "hard"),
    "no_back_to_back_speed_endurance": ("speed endurance", "next day"),
    "closed_menu_only": ("template", "menu"),
    "prefer_gap": ("limiting", "low", "decaying"),
    "prefer_variety": ("capacity", "three"),
}

PRESCRIPTION_PROMPT = """Rephrase the paragraph below in one paragraph under 60 words.
Keep the same template id. Do not name a different template id.
Do not add reps, distances, rest, or any interval math.
Do not add numbers that are not already in the paragraph.
Keep every reason and every goal field already in the paragraph.
Do not add training advice.
Cheesy is allowed. A different template id is not.
Return the paragraph only.

"""

DECISION_PROMPT = """Rephrase the paragraph below in one paragraph under 60 words.
Keep the same template id. Do not name a different template id.
Do not add reps, distances, rest, or any interval math.
Do not add numbers that are not already in the paragraph.
Keep every reason already in the paragraph.
Do not add a goal, a date, parameters, or training advice.
Do not invent intervals, distances, or structure.
Cheesy is allowed. A different template id is not.
Return the paragraph only.

"""

# Workout words a prescription paragraph may not add. They are not in the inputs.
STRUCTURE_WORDS = (
    "rep",
    "reps",
    "repeat",
    "repeats",
    "interval",
    "intervals",
    "meter",
    "meters",
    "metre",
    "metres",
    "kilometer",
    "kilometers",
    "mile",
    "miles",
    "rest",
    "pace",
    "split",
    "splits",
    "jog",
    "stride",
    "strides",
    "lap",
    "laps",
    "seconds",
    "minute",
    "minutes",
)

_ID_TOKEN = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")
_INTERVAL_MATH = re.compile(r"\d\s*[x×]\s*\d")


def explain(classification: dict) -> str:
    """Return one paragraph naming the family and the reason codes."""
    family = str(classification["family"]).strip()
    reason_codes = [
        str(code).strip()
        for code in classification["reason_codes"]
        if str(code).strip()
    ]
    if "confidence" not in classification:
        raise ValueError("confidence is missing")
    if not family:
        raise ValueError("family is empty")

    paragraph = _restatement(family, reason_codes)
    if not _acceptable(paragraph, family, reason_codes):
        raise ValueError("explanation broke its own rules")

    rephrased = _rephrase(paragraph, family, reason_codes)
    if rephrased is None:
        return paragraph
    return rephrased


def explain_prescription(template_id: str, reason_codes: list[str], goal: dict) -> str:
    """Return one paragraph for a prescribe() row.

    The template id, the reason codes, and the goal are already chosen.
    A rephrase that names a different id is dropped. The chosen id stays.
    """
    if isinstance(reason_codes, (str, bytes)) or not isinstance(reason_codes, (list, tuple)):
        raise ValueError("reason_codes must be a list")
    chosen = str(template_id).strip()
    codes = [str(code).strip() for code in reason_codes if str(code).strip()]
    fields = _goal_fields(goal)
    if not chosen:
        raise ValueError("template_id is empty")

    paragraph = _prescription_restatement(chosen, codes, fields)
    allowed_families = _mentioned_families(paragraph)
    if not _prescription_acceptable(paragraph, chosen, codes, fields, allowed_families):
        raise ValueError("explanation broke its own rules")

    rephrased = _rephrase_prescription(
        paragraph, chosen, codes, fields, allowed_families
    )
    if rephrased is None:
        return paragraph
    return rephrased


def explain_decision(template_id: str, reason_codes: list[str]) -> str:
    """Return one paragraph for a planned row on the Decisions page.

    The template id and the reason codes are already stored. Nothing else
    is read. A rephrase that names a different id, or that adds intervals,
    distances, or structure, is dropped. The stored id stays.
    """
    if isinstance(reason_codes, (str, bytes)) or not isinstance(reason_codes, (list, tuple)):
        raise ValueError("reason_codes must be a list")
    chosen = str(template_id).strip()
    codes = [str(code).strip() for code in reason_codes if str(code).strip()]
    if not chosen:
        raise ValueError("template_id is empty")

    paragraph = _decision_restatement(chosen, codes)
    allowed_families = _mentioned_families(paragraph)
    if not _decision_acceptable(paragraph, chosen, codes, allowed_families):
        raise ValueError("explanation broke its own rules")

    rephrased = _rephrase_decision(paragraph, chosen, codes, allowed_families)
    if rephrased is None:
        return paragraph
    return rephrased


def _plain_family(family: str) -> str:
    return FAMILY_TEXT.get(family, family.replace("_", " "))


def _plain_code(code: str) -> str:
    return REASON_TEXT.get(code, code.replace("_", " "))


def _restatement(family: str, reason_codes: list[str]) -> str:
    reasons = _reasons_sentence(reason_codes)
    if family == "unsure":
        lead = "The rules were unsure."
    else:
        lead = f"The rules called this {_plain_family(family)}."
    if not reasons:
        return lead
    return f"{lead} {reasons}"


def _reasons_sentence(reason_codes: list[str]) -> str:
    parts = [_plain_code(code) for code in reason_codes]
    if not parts:
        return ""
    if len(parts) == 1:
        body = parts[0]
    elif len(parts) == 2:
        body = f"{parts[0]} and {parts[1]}"
    else:
        body = ", ".join(parts[:-1]) + ", and " + parts[-1]
    return body[0].upper() + body[1:] + "."


def _rephrase(paragraph: str, family: str, reason_codes: list[str]) -> str | None:
    try:
        text = _complete(paragraph)
    except (
        OSError,
        urllib.error.URLError,
        json.JSONDecodeError,
        KeyError,
        ValueError,
        TypeError,
    ):
        return None
    if text is None or not _acceptable(text, family, reason_codes):
        return None
    return text


def _rephrase_prescription(
    paragraph: str,
    template_id: str,
    reason_codes: list[str],
    goal: dict[str, str],
    allowed_families: set[str],
) -> str | None:
    try:
        text = _complete(paragraph, PRESCRIPTION_PROMPT)
    except (
        OSError,
        urllib.error.URLError,
        json.JSONDecodeError,
        KeyError,
        ValueError,
        TypeError,
    ):
        return None
    if text is None or not _prescription_acceptable(
        text, template_id, reason_codes, goal, allowed_families
    ):
        return None
    return text


def _rephrase_decision(
    paragraph: str,
    template_id: str,
    reason_codes: list[str],
    allowed_families: set[str],
) -> str | None:
    try:
        text = _complete(paragraph, DECISION_PROMPT)
    except (
        OSError,
        urllib.error.URLError,
        json.JSONDecodeError,
        KeyError,
        ValueError,
        TypeError,
    ):
        return None
    if text is None or not _decision_acceptable(
        text, template_id, reason_codes, allowed_families
    ):
        return None
    return text


def _complete(paragraph: str, prompt: str = PROMPT) -> str | None:
    """Ask the model to rephrase a restatement. None when it is not configured.

    Set RIO_EXPLAIN_API_KEY, RIO_EXPLAIN_MODEL, and RIO_EXPLAIN_BASE_URL.
    The base URL is the https API root, such as https://api.openai.com/v1.
    Calls stop once recorded spend reaches $25. Prices are USD per million
    tokens: RIO_EXPLAIN_INPUT_USD_PER_MILLION and
    RIO_EXPLAIN_OUTPUT_USD_PER_MILLION. When those are unset, $150 and $600
    are used so the record hits $25 before a typical invoice does.
    """
    key = os.environ.get("RIO_EXPLAIN_API_KEY", "").strip()
    model = os.environ.get("RIO_EXPLAIN_MODEL", "").strip()
    base = os.environ.get("RIO_EXPLAIN_BASE_URL", "").strip().rstrip("/")
    if (
        not key
        or not model
        or not base.startswith("https://")
        or any(char.isspace() for char in base)
    ):
        return None

    prices = _token_prices()
    if prices is None:
        return None
    price_in, price_out = prices
    message = prompt + paragraph
    worst = _worst_micro(message, price_in, price_out)
    if not _reserve_spend(worst):
        return None

    body = json.dumps(
        {
            "model": model,
            "temperature": 0.5,
            "max_tokens": 160,
            "messages": [{"role": "user", "content": message}],
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        base + "/chat/completions",
        data=body,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        _settle_spend(worst, 0)
        raise

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        _settle_spend(worst, worst)
        raise
    actual = _usage_micro(payload, price_in, price_out)
    _settle_spend(worst, worst if actual is None else actual)
    content = payload["choices"][0]["message"]["content"]
    if not isinstance(content, str):
        return None
    text = content.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1].strip()
    return text or None


def _acceptable(text: str, family: str, reason_codes: list[str]) -> bool:
    if not text or "\n" in text:
        return False
    if _word_count(text) > WORD_LIMIT:
        return False
    lowered = text.lower()
    if _plain_family(family).lower() not in lowered:
        return False
    if family == "unsure" and "the rules were unsure" not in lowered:
        return False
    if _mentioned_families(text) - {family}:
        return False
    for code in reason_codes:
        marks = REASON_MARKS.get(code, (_plain_code(code).lower(),))
        for mark in marks:
            if not _has_mark(lowered, mark.lower()):
                return False
    for banned in BANNED:
        if banned in lowered:
            return False
    return True


def _mentioned_families(paragraph: str) -> set[str]:
    """Family names in the paragraph. Longer names are taken first."""
    masked = paragraph.lower()
    found: set[str] = set()
    labels = sorted(FAMILY_TEXT.items(), key=lambda item: len(item[1]), reverse=True)
    for key, label in labels:
        needle = label.lower()
        if needle in masked:
            found.add(key)
            masked = masked.replace(needle, " ")
    return found


def _has_mark(text: str, mark: str) -> bool:
    if mark.isdigit():
        return re.search(r"(?<!\d)" + re.escape(mark) + r"(?!\d)", text) is not None
    return mark in text


def _word_count(text: str) -> int:
    return len(text.split())


def _plain_prescription_code(code: str) -> str:
    return PRESCRIPTION_REASON_TEXT.get(code, code.replace("_", " "))


def _decision_restatement(template_id: str, reason_codes: list[str]) -> str:
    parts = [_plain_prescription_code(code) for code in reason_codes]
    lead = f"The rules chose {template_id}."
    reasons = _join_clauses(parts)
    if not reasons:
        return lead
    return f"{lead} {reasons}"


def _decision_acceptable(
    text: str,
    template_id: str,
    reason_codes: list[str],
    allowed_families: set[str],
) -> bool:
    """Same guards as a prescription. A decision has no goal fields to copy."""
    return _prescription_acceptable(text, template_id, reason_codes, {}, allowed_families)


def _prescription_restatement(
    template_id: str, reason_codes: list[str], goal: dict[str, str]
) -> str:
    parts = [_plain_prescription_code(code) for code in reason_codes]
    lead = f"The rules chose {template_id}."
    reasons = _join_clauses(parts)
    chunks = [lead]
    if reasons:
        chunks.append(reasons)
    chunks.append(_goal_sentence(goal))
    return " ".join(chunks)


def _join_clauses(parts: list[str]) -> str:
    if not parts:
        return ""
    if len(parts) == 1:
        body = parts[0]
    elif len(parts) == 2:
        body = f"{parts[0]} and {parts[1]}"
    else:
        body = ", ".join(parts[:-1]) + ", and " + parts[-1]
    return body[0].upper() + body[1:] + "."


def _goal_fields(goal: dict) -> dict[str, str]:
    if not isinstance(goal, dict):
        raise ValueError("goal is missing")
    values: dict[str, str] = {}
    for key in GOAL_FIELDS:
        if key not in goal or goal[key] is None:
            raise ValueError(f"{key} is missing")
        values[key] = _field_text(goal[key])
    return values


def _field_text(value: object) -> str:
    if isinstance(value, (list, tuple)):
        bits = [str(item).strip() for item in value if str(item).strip()]
        if not bits:
            raise ValueError("goal field is empty")
        return ", ".join(bits)
    text = str(value).strip()
    if not text:
        raise ValueError("goal field is empty")
    return text


def _goal_sentence(goal: dict[str, str]) -> str:
    return (
        f"The current mark is {goal['current_mark']}. "
        f"The target time is {goal['target_time']}. "
        f"The target date is {goal['target_date']}. "
        f"Limiting capacities are {goal['limiting_capacities']}."
    )


def _prescription_acceptable(
    text: str,
    template_id: str,
    reason_codes: list[str],
    goal: dict[str, str],
    allowed_families: set[str],
) -> bool:
    if not text or "\n" in text:
        return False
    if _word_count(text) > WORD_LIMIT:
        return False
    if template_id not in text:
        return False
    allowed_ids = {template_id.lower()}
    for code in reason_codes:
        allowed_ids.add(code.lower())
    for value in goal.values():
        allowed_ids.update(_id_tokens(value))
    if _id_tokens(text) - allowed_ids:
        return False
    if _new_digits(text, template_id, reason_codes, goal):
        return False
    if _INTERVAL_MATH.search(text) is not None:
        return False
    lowered = text.lower()
    for word in STRUCTURE_WORDS:
        if re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", lowered):
            return False
    for banned in BANNED:
        if banned in lowered:
            return False
    if _mentioned_families(text) - allowed_families:
        return False
    for code in reason_codes:
        marks = PRESCRIPTION_REASON_MARKS.get(code, (_plain_prescription_code(code).lower(),))
        for mark in marks:
            if not _has_mark(lowered, mark.lower()):
                return False
    for value in goal.values():
        if any(char.isdigit() for char in value):
            if value not in text:
                return False
        elif value.lower() not in lowered:
            return False
    return True


def _id_tokens(text: str) -> set[str]:
    return set(_ID_TOKEN.findall(text.lower()))


def _new_digits(
    text: str, template_id: str, reason_codes: list[str], goal: dict[str, str]
) -> bool:
    """Digits left after the id, the reason codes, and the goal values are removed."""
    stripped = text
    for token in (template_id, *reason_codes, *goal.values()):
        if token:
            stripped = stripped.replace(token, " ")
    return re.search(r"\d", stripped) is not None


def _token_prices() -> tuple[float, float] | None:
    price_in = _usd_per_million(
        "RIO_EXPLAIN_INPUT_USD_PER_MILLION",
        DEFAULT_INPUT_USD_PER_MILLION,
    )
    price_out = _usd_per_million(
        "RIO_EXPLAIN_OUTPUT_USD_PER_MILLION",
        DEFAULT_OUTPUT_USD_PER_MILLION,
    )
    if price_in is None or price_out is None:
        return None
    return price_in, price_out


def _usd_per_million(name: str, default: float) -> float | None:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return None
    if value < 0:
        return None
    return value


def _micro(prompt_tokens: int, completion_tokens: int, price_in: float, price_out: float) -> int:
    # Prices are USD per million tokens. Microdollars = tokens x that price.
    cost = prompt_tokens * price_in + completion_tokens * price_out
    return int(round(cost))


def _worst_micro(message: str, price_in: float, price_out: float) -> int:
    input_tokens = max(len(message) // 2, 1)
    return _micro(input_tokens, 160, price_in, price_out)


def _usage_micro(payload: dict, price_in: float, price_out: float) -> int | None:
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        return None
    priced = _micro_from_tokens(usage, price_in, price_out)
    reported = usage.get("cost")
    if isinstance(reported, bool) or not isinstance(reported, (int, float)):
        return priced
    if reported < 0:
        return priced
    reported_micro = int(round(float(reported) * 1_000_000))
    if priced is None:
        return reported_micro
    return max(priced, reported_micro)


def _micro_from_tokens(usage: dict, price_in: float, price_out: float) -> int | None:
    try:
        prompt_tokens = int(usage.get("prompt_tokens", 0))
        completion_tokens = int(usage.get("completion_tokens", 0))
    except (TypeError, ValueError):
        return None
    if prompt_tokens < 0 or completion_tokens < 0:
        return None
    if prompt_tokens == 0 and completion_tokens == 0:
        return None
    return _micro(prompt_tokens, completion_tokens, price_in, price_out)


def _spend_path() -> Path:
    from engines.spend import spend_path

    return spend_path()


def _read_spend(path: Path) -> int | None:
    """Recorded microdollars. None when the record cannot be trusted."""
    from engines.spend import read_spend

    return read_spend(path)


def _write_spend(path: Path, micro: int) -> None:
    from engines.spend import write_spend

    write_spend(path, micro)


def _reserve_spend(worst: int) -> bool:
    """Hold worst-case cost before a call. False when the $25 cap would break.

    The shared row is used when migration 011 is present and this process is
    not pinned to RIO_EXPLAIN_SPEND_PATH. Otherwise the JSON file is used.
    """
    from engines.spend import reserve_spend

    return reserve_spend(worst)


# Reduced fields for one hard day. Raw activities, laps, and tokens are not keys.
INSIGHT_FIELDS = (
    "athlete_first_name",
    "goal_800",
    "race_date",
    "days_to_goal",
    "phase",
    "phase_name",
    "week_number",
    "session_date",
    "session_family",
    "session_label",
    "planned_summary",
    "result_band",
    "result_detail",
    "pace_factor_before",
    "pace_factor_after",
    "pace_factor_delta",
    "hard_days_this_week",
    "later_weeks_effect",
    "easy_hr_note",
    "tone",
    "max_sentences",
)
INSIGHT_BANDS = ("on_track", "fell_short", "went_better")
INSIGHT_EFFECTS = ("unchanged", "eased", "advanced", "next_week_easy", "unknown")
INSIGHT_HR = ("truly_easy", "not_easy", "missing")
_HARD_DAY_COUNTS = ("planned", "logged", "on_track", "fell_short", "went_better")
_INSIGHT_BANNED = (
    "strava",
    "gps",
    "chatgpt",
    "openai",
    "as an ai",
    "language model",
    "diagnos",
    "injury",
    "doctor",
    "medical",
    "new workout",
    "change the plan",
    "skip the session",
)
_BAND_WORDS = {
    "on_track": ("on track", "held", "as planned", "steady"),
    "fell_short": ("short", "ease", "eased", "behind"),
    "went_better": ("better", "ahead", "forward", "advanced"),
}


def insight_inputs_ok(payload: object) -> bool:
    """True when the payload is only the reduced hard-day fields."""
    if not isinstance(payload, dict):
        return False
    if set(payload) - set(INSIGHT_FIELDS):
        return False
    if payload.get("tone") != "plain" or payload.get("max_sentences") != 4:
        return False
    if payload.get("result_band") not in INSIGHT_BANDS:
        return False
    if payload.get("later_weeks_effect") not in INSIGHT_EFFECTS:
        return False
    note = payload.get("easy_hr_note")
    if note is not None and note not in INSIGHT_HR:
        return False
    counts = payload.get("hard_days_this_week")
    if not isinstance(counts, dict) or set(counts) != set(_HARD_DAY_COUNTS):
        return False
    for key in _HARD_DAY_COUNTS:
        value = counts[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return False
    if not isinstance(payload.get("phase"), int) or isinstance(payload.get("phase"), bool):
        return False
    if not 1 <= payload["phase"] <= 8:
        return False
    for key in ("goal_800", "race_date", "phase_name", "session_date", "session_family"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            return False
    days = payload.get("days_to_goal")
    if isinstance(days, bool) or not isinstance(days, int) or days < 0:
        return False
    week = payload.get("week_number")
    if isinstance(week, bool) or not isinstance(week, int) or week < 1:
        return False
    if _insight_has_stream(payload):
        return False
    return True


def _insight_has_stream(value: object) -> bool:
    """A list is a lap or sample stream. Names of other systems are refused."""
    if isinstance(value, list):
        return True
    if isinstance(value, dict):
        for key, item in value.items():
            if "strava" in str(key).lower() or _insight_has_stream(item):
                return True
        return False
    if isinstance(value, str):
        lowered = value.lower()
        return "strava" in lowered or "gps" in lowered
    return False


def _insight_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [part for part in parts if part.strip()]


def _insight_numbers(payload: dict) -> set[str]:
    return set(re.findall(r"\d+", json.dumps(payload, sort_keys=True, ensure_ascii=False)))


def insight_acceptable(output: object, inputs: dict) -> bool:
    """True when the model stayed inside the reduced note."""
    if not isinstance(output, dict):
        return False
    if set(output) != {"headline", "body", "carry_forward", "used_result_band"}:
        return False
    if output.get("used_result_band") != inputs.get("result_band"):
        return False
    headline = output.get("headline")
    body = output.get("body")
    carry = output.get("carry_forward")
    if not isinstance(headline, str) or not isinstance(body, str) or not isinstance(carry, str):
        return False
    words = [word for word in headline.split() if word]
    if not words or len(words) > 8:
        return False
    sentences = _insight_sentences(body)
    if len(sentences) < 2 or len(sentences) > 4:
        return False
    if carry and len(_insight_sentences(carry)) != 1:
        return False
    blob = f"{headline} {body} {carry}".lower()
    if any(token in blob for token in _INSIGHT_BANNED):
        return False
    allowed = _insight_numbers(inputs)
    for number in re.findall(r"\d+", blob):
        if number not in allowed:
            return False
    band = str(inputs.get("result_band") or "")
    if not any(word in blob for word in _BAND_WORDS.get(band, ())):
        return False
    return True


def _insight_json(text: str) -> dict | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        fence = cleaned.rfind("```")
        if fence >= 0:
            cleaned = cleaned[:fence]
    try:
        parsed = json.loads(cleaned.strip())
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _log_insight(canonical: str, output: dict) -> None:
    """Store a hash of the reduced input and the accepted note. Not the prompt."""
    override = os.environ.get("RIO_INSIGHT_LOG_PATH", "").strip()
    path = Path(override) if override else Path(__file__).resolve().parent.parent / "data" / "insight_log.jsonl"
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    line = json.dumps({"sha256": digest, "output": output}, ensure_ascii=False)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        return


def complete_insight(inputs: object) -> dict | None:
    """One note for a hard day. None when the input, the cap, or the reply fails."""
    if not insight_inputs_ok(inputs):
        return None
    canonical = json.dumps(inputs, sort_keys=True, ensure_ascii=False)
    prompt = (
        "Reply with one JSON object and no other text. "
        "Keys are headline, body, carry_forward, and used_result_band. "
        "Short sentences. No run-ons. "
        "used_result_band must equal result_band. "
        "Do not invent a number. Do not change the plan or name a new workout. "
        "Do not mention Strava, GPS, laps, or AI. No medical claims. "
        "headline is at most 8 words. body is 2 to 4 sentences. "
        "carry_forward is one sentence or an empty string. "
        "Say the result in plain words: on track, fell short, or went better.\n"
    )
    try:
        text = _complete(canonical, prompt)
    except (
        OSError,
        urllib.error.URLError,
        json.JSONDecodeError,
        KeyError,
        ValueError,
        TypeError,
    ):
        return None
    if not text:
        return None
    parsed = _insight_json(text)
    if parsed is None or not insight_acceptable(parsed, inputs):
        return None
    _log_insight(canonical, parsed)
    return parsed


def weekly_inputs_ok(payload: object) -> bool:
    """A finished week uses the same reduced fields. A live week does not."""
    if not isinstance(payload, dict) or payload.get("week_ended") is not True:
        return False
    reduced = {key: value for key, value in payload.items() if key != "week_ended"}
    return insight_inputs_ok(reduced)


def weekly_digest(payload: object) -> dict | None:
    """The same note shape for a week that has already ended."""
    if not weekly_inputs_ok(payload) or not isinstance(payload, dict):
        return None
    reduced = {key: value for key, value in payload.items() if key != "week_ended"}
    return complete_insight(reduced)


def _settle_spend(reserved: int, actual: int) -> None:
    """Replace a reservation with the cost of the call that just finished."""
    from engines.spend import settle_spend

    settle_spend(reserved, actual)
