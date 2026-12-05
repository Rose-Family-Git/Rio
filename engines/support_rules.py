# support_rules.py — one support session, classified by rules.

"""PA8b. The constants live in rio/v0.3/support.yml.

classify_support labels one session. prescribe_support returns the ACSM
rest window or the Behm stretch bounds for that same session. A second
session, a week, and a frequency are refused. Nothing here is a model,
a score, a probability, or a readiness value.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from engines.classify import RULE_FAMILIES
from engines.pace_config import PaceConfigError
from engines.pace_config import _parse as _parse_paper
from engines.pace_config import get_pace_config
from engines.pace_config import print_ontology_version as print_pace_ontology

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "rio" / "v0.3" / "support.yml"
ONTOLOGY_VERSION = "rio/v0.3"
ITEM = "PA8b"

FAMILIES = ("strength", "hypertrophy", "power", "endurance", "stretch")
ISOMETRIC_TAG = "isometric"
ISOMETRIC_REASON = "support_isometric"
ONE_SESSION = "support_one_session"
PROGRAMME_REFUSED = "support_programme_refused"
NO_PATTERN = "support_no_pattern"
CONFLICTING = "support_conflicting_rules"
REST_OUTSIDE = "support_acsm_rest_outside"
DOMAIN_REASON = "pace_support_domain"

_TOP_KEYS = (
    "ontology_version",
    "item",
    "domain",
    "session",
    "families",
    "isometric",
    "acsm_rest",
    "behm_stretch",
    "reason_codes",
)
_SESSION_KEYS = ("count", "programme", "running_meters", "hard_sessions")
_REST_NAMES = ("strength", "hypertrophy", "power", "endurance")
_REP_REST_KEYS = ("reps_min", "reps_max", "rest_s_min", "rest_s_max", "reason")
_POWER_REST_KEYS = ("rest_s_min", "rest_s_max", "reason")
_ENDURANCE_KEYS = ("reps_over", "rest_s_under", "reason")
_BEHM_KEYS = (
    "prolonged_over_s",
    "before_power_max_s",
    "dynamic_at_least_s",
    "reason_static_under",
    "reason_static_over",
    "reason_dynamic",
    "reason_dynamic_short",
    "reason_separate",
)
_FAMILY_REASON = {name: f"support_family_{name}" for name in FAMILIES}
_REST_REASON = {
    "strength": "support_acsm_rest_strength",
    "hypertrophy": "support_acsm_rest_hypertrophy",
    "power": "support_acsm_rest_power",
    "endurance": "support_acsm_rest_endurance",
}
_BEHM_REASONS = {
    "reason_static_under": "support_behm_static_under_60s",
    "reason_static_over": "support_behm_static_over_60s",
    "reason_dynamic": "support_behm_dynamic",
    "reason_dynamic_short": "support_behm_dynamic_short",
    "reason_separate": "support_behm_static_separate",
}
_REASON_CODES = (
    ONE_SESSION,
    PROGRAMME_REFUSED,
    *_FAMILY_REASON.values(),
    ISOMETRIC_REASON,
    *_REST_REASON.values(),
    REST_OUTSIDE,
    *_BEHM_REASONS.values(),
    NO_PATTERN,
    CONFLICTING,
    DOMAIN_REASON,
)
_BANNED = ("score", "probability", "readiness", "readiness_score")
_PROGRAMME_KEYS = ("weeks", "frequency", "mesocycle", "microcycle", "macrocycle")
_POWER_PARTS = {"plyo", "plyometric", "power"}
_STRETCH_PARTS = {"stretch", "mobility"}
_NAMED_ZONES = {"hypertrophy", "endurance"}

_cached_path: str | None = None
_cached: SupportConfig | None = None


class SupportConfigError(ValueError):
    """The support file is missing, unreadable, or does not check out."""


@dataclass(frozen=True)
class SupportConfig:
    """The checked support table. Rest and stretch numbers stay ints."""

    path: Path
    ontology_version: str
    item: str
    domain: str
    session_count: int
    programme: bool
    running_meters: int
    hard_sessions: int
    families: tuple[str, ...]
    isometric_tag: str
    acsm_rest: dict
    behm: dict
    reason_codes: tuple[str, ...]
    raw: dict


def print_ontology_version() -> None:
    """The pace contract version. The prescriber and the classifier print this line."""
    print_pace_ontology()


def load_support_config(path: Path | None = None) -> SupportConfig:
    """Read one file and refuse it when the table does not check out."""
    paper = DEFAULT_PATH if path is None else Path(path)
    if not paper.is_file():
        raise SupportConfigError(f"support config is missing: {paper}")
    try:
        text = paper.read_text(encoding="utf-8")
    except OSError as exc:
        raise SupportConfigError(f"support config could not be read: {paper}") from exc
    try:
        parsed = _parse_paper(text, paper)
    except PaceConfigError as exc:
        raise SupportConfigError(str(exc)) from exc
    return _validate(parsed, paper)


def get_support_config() -> SupportConfig:
    """The cached table for this process. The first call checks the file."""
    global _cached, _cached_path
    path = DEFAULT_PATH.resolve()
    key = str(path)
    if _cached is not None and _cached_path == key:
        return _cached
    loaded = load_support_config(path)
    _cached = loaded
    _cached_path = key
    return loaded


def clear_support_config_cache() -> None:
    """Drop the cache. Tests use this."""
    global _cached, _cached_path
    _cached = None
    _cached_path = None


def support_families() -> frozenset[str]:
    """The families the ledger may store for this domain."""
    return frozenset(get_support_config().families)


def classify_support(payload: dict) -> dict:
    """Label one support session.

    The family is strength, hypertrophy, power, endurance, or stretch.
    A hold sets the isometric tag. Two families, or a programme, is unsure.
    """
    cfg = get_support_config()
    _refuse_score(payload)
    if not isinstance(payload, dict):
        return _unsure(cfg, [NO_PATTERN])
    if _is_programme(payload):
        return _unsure(cfg, [PROGRAMME_REFUSED])
    session = _unwrap(payload)
    exercises = _exercises(session)
    if exercises is None:
        return _unsure(cfg, [NO_PATTERN])
    stretch = _stretch(session.get("stretch"))
    if session.get("stretch") is not None and stretch is None:
        return _unsure(cfg, [NO_PATTERN])
    rest_s = _rest(session)
    if rest_s is False:
        return _unsure(cfg, [NO_PATTERN])

    part = _part(session)
    reps = [row["reps"] for row in exercises if "reps" in row]
    holds = [row for row in exercises if "seconds" in row]
    isometric = bool(holds)
    named = _named_family(part)
    inferred = _inferred_family(cfg, named, reps, holds, stretch)

    if inferred is None or inferred == "gap":
        return _unsure(cfg, [NO_PATTERN])
    if inferred == "conflict":
        return _unsure(cfg, [CONFLICTING])
    if named == "power" and inferred != "power":
        return _unsure(cfg, [CONFLICTING])
    if named == "stretch" and inferred != "stretch":
        return _unsure(cfg, [CONFLICTING])
    if named in _NAMED_ZONES and inferred != named:
        return _unsure(cfg, [CONFLICTING])

    codes = [ONE_SESSION, _FAMILY_REASON[inferred]]
    if isometric:
        codes.append(ISOMETRIC_REASON)
    if inferred == "stretch":
        stretch_codes = _stretch_codes(cfg, stretch)
        if stretch_codes is None:
            return _unsure(cfg, [NO_PATTERN])
        codes.extend(stretch_codes)
    else:
        codes.extend(_rest_codes(cfg, inferred, rest_s))
    codes.append(DOMAIN_REASON)
    return _labelled(cfg, inferred, codes, isometric)


def prescribe_support(session: dict) -> dict:
    """The constants for one classified session.

    Rest and stretch numbers are copied from the support file. The call
    returns that one session. A programme raises support_programme_refused.
    """
    cfg = get_support_config()
    _refuse_score(session)
    if not isinstance(session, dict) or _is_programme(session):
        raise ValueError(PROGRAMME_REFUSED)
    if isinstance(session.get("reason_codes"), list) and isinstance(session.get("family"), str):
        classified = session
    else:
        classified = classify_support(session)
    _refuse_score(classified)
    family = str(classified.get("family") or "")
    if family not in cfg.families:
        raise ValueError(NO_PATTERN)
    if classified.get("programme") is True:
        raise ValueError(PROGRAMME_REFUSED)
    isometric = classified.get("isometric")
    if not isinstance(isometric, bool):
        raise ValueError("isometric tag is missing")

    pace = get_pace_config().support
    codes = [str(code) for code in classified.get("reason_codes") or []]
    _append(codes, _FAMILY_REASON[family])
    _append(codes, ONE_SESSION)
    if isometric:
        _append(codes, ISOMETRIC_REASON)
    prescribed = {
        "ontology_version": cfg.ontology_version,
        "domain": cfg.domain,
        "family": family,
        "isometric": isometric,
        "session_count": cfg.session_count,
        "programme": False,
        "running_meters": cfg.running_meters,
        "hard_sessions": cfg.hard_sessions,
        "moves_anchor": pace["moves_anchor"],
        "spends_ceiling": pace["spends_ceiling"],
        "starts_hold": pace["starts_hold"],
    }
    if family == "stretch":
        prescribed["prolonged_over_s"] = cfg.behm["prolonged_over_s"]
        prescribed["before_power_max_s"] = cfg.behm["before_power_max_s"]
        prescribed["dynamic_at_least_s"] = cfg.behm["dynamic_at_least_s"]
    elif family == "endurance":
        window = cfg.acsm_rest["endurance"]
        prescribed["reps_over"] = window["reps_over"]
        prescribed["rest_s_under"] = window["rest_s_under"]
        if REST_OUTSIDE not in codes:
            _append(codes, window["reason"])
    else:
        window = cfg.acsm_rest[family]
        prescribed["rest_s_min"] = window["rest_s_min"]
        prescribed["rest_s_max"] = window["rest_s_max"]
        if "reps_min" in window:
            prescribed["reps_min"] = window["reps_min"]
            prescribed["reps_max"] = window["reps_max"]
        if REST_OUTSIDE not in codes:
            _append(codes, window["reason"])
    _append(codes, DOMAIN_REASON)
    for code in codes:
        if code not in cfg.reason_codes:
            raise SupportConfigError(f"emitted {code} is not in {cfg.path}")
    prescribed["reason_codes"] = codes
    return prescribed


def _validate(parsed: dict, path: Path) -> SupportConfig:
    if not isinstance(parsed, dict):
        raise SupportConfigError(f"{path} is not a table")
    _reject_banned(parsed, str(path))
    _exact(parsed, _TOP_KEYS, str(path))
    if parsed["ontology_version"] != ONTOLOGY_VERSION:
        raise SupportConfigError(f"{path} ontology_version is not {ONTOLOGY_VERSION}")
    if parsed["item"] != ITEM:
        raise SupportConfigError(f"{path} item is not {ITEM}")
    pace = get_pace_config()
    domain = parsed["domain"]
    if domain != str(pace.support["domain"]).strip():
        raise SupportConfigError(f"{path} domain is not the pace support domain")

    session = _mapping(parsed["session"], f"{path} session")
    _exact(session, _SESSION_KEYS, f"{path} session")
    if session["count"] != 1 or session["programme"] is not False:
        raise SupportConfigError(f"{path} session is not one session")
    if session["running_meters"] != 0 or session["hard_sessions"] != 0:
        raise SupportConfigError(f"{path} session adds running load")

    families = parsed["families"]
    if not isinstance(families, list) or tuple(families) != FAMILIES:
        raise SupportConfigError(f"{path} families are not the support families")
    overlap = set(FAMILIES) & (set(RULE_FAMILIES) | {domain})
    if overlap:
        raise SupportConfigError(f"{path} families collide with running families")

    isometric = _mapping(parsed["isometric"], f"{path} isometric")
    _exact(isometric, ("tag",), f"{path} isometric")
    if isometric["tag"] != ISOMETRIC_TAG:
        raise SupportConfigError(f"{path} isometric tag is not {ISOMETRIC_TAG}")

    rest = _mapping(parsed["acsm_rest"], f"{path} acsm_rest")
    _exact(rest, _REST_NAMES, f"{path} acsm_rest")
    strength = _rest_window(rest["strength"], _REP_REST_KEYS, f"{path} acsm_rest.strength")
    hypertrophy = _rest_window(rest["hypertrophy"], _REP_REST_KEYS, f"{path} acsm_rest.hypertrophy")
    power = _rest_window(rest["power"], _POWER_REST_KEYS, f"{path} acsm_rest.power")
    endurance = _rest_window(rest["endurance"], _ENDURANCE_KEYS, f"{path} acsm_rest.endurance")
    if strength["reason"] != _REST_REASON["strength"]:
        raise SupportConfigError(f"{path} strength rest reason drifted")
    if hypertrophy["reason"] != _REST_REASON["hypertrophy"]:
        raise SupportConfigError(f"{path} hypertrophy rest reason drifted")
    if power["reason"] != _REST_REASON["power"]:
        raise SupportConfigError(f"{path} power rest reason drifted")
    if endurance["reason"] != _REST_REASON["endurance"]:
        raise SupportConfigError(f"{path} endurance rest reason drifted")
    if not (1 <= strength["reps_min"] <= strength["reps_max"]):
        raise SupportConfigError(f"{path} strength reps are empty")
    if not (strength["reps_max"] <= hypertrophy["reps_min"] <= hypertrophy["reps_max"]):
        raise SupportConfigError(f"{path} hypertrophy reps do not meet strength")
    if endurance["reps_over"] < hypertrophy["reps_max"]:
        raise SupportConfigError(f"{path} endurance reps overlap hypertrophy")
    if not (strength["rest_s_min"] < strength["rest_s_max"]):
        raise SupportConfigError(f"{path} strength rest is empty")
    if not (hypertrophy["rest_s_min"] < hypertrophy["rest_s_max"] < strength["rest_s_min"]):
        raise SupportConfigError(f"{path} hypertrophy rest is not shorter than strength")
    if (power["rest_s_min"], power["rest_s_max"]) != (strength["rest_s_min"], strength["rest_s_max"]):
        raise SupportConfigError(f"{path} power rest is not the strength window")
    if endurance["rest_s_under"] <= 0:
        raise SupportConfigError(f"{path} endurance rest is not under a positive bound")

    behm = _mapping(parsed["behm_stretch"], f"{path} behm_stretch")
    _exact(behm, _BEHM_KEYS, f"{path} behm_stretch")
    for key in ("prolonged_over_s", "before_power_max_s", "dynamic_at_least_s"):
        if not isinstance(behm[key], int) or isinstance(behm[key], bool) or behm[key] <= 0:
            raise SupportConfigError(f"{path} behm_stretch.{key} is not a positive count")
    if behm["prolonged_over_s"] != behm["before_power_max_s"]:
        raise SupportConfigError(f"{path} behm static bounds disagree")
    if behm["dynamic_at_least_s"] <= behm["before_power_max_s"]:
        raise SupportConfigError(f"{path} dynamic stretch is not longer than the static bound")
    for key, code in _BEHM_REASONS.items():
        if behm[key] != code:
            raise SupportConfigError(f"{path} behm_stretch.{key} drifted")

    codes = parsed["reason_codes"]
    if not isinstance(codes, list) or tuple(codes) != _REASON_CODES:
        raise SupportConfigError(f"{path} reason_codes are not the closed list")

    return SupportConfig(
        path=path,
        ontology_version=ONTOLOGY_VERSION,
        item=ITEM,
        domain=domain,
        session_count=1,
        programme=False,
        running_meters=0,
        hard_sessions=0,
        families=FAMILIES,
        isometric_tag=ISOMETRIC_TAG,
        acsm_rest={"strength": strength, "hypertrophy": hypertrophy, "power": power, "endurance": endurance},
        behm=behm,
        reason_codes=_REASON_CODES,
        raw=parsed,
    )


def _inferred_family(cfg: SupportConfig, named: str | None, reps: list[int], holds: list, stretch: dict | None):
    """One family, 'conflict', 'gap', or None when the session has no work."""
    if named == "power":
        if reps or holds:
            return "power"
        return None
    if named == "stretch":
        if reps:
            return "conflict"
        if stretch is not None or holds:
            return "stretch"
        return None
    if stretch is not None and reps:
        return "conflict"
    if stretch is not None and not reps:
        return "stretch"
    if reps:
        return _rep_zone(cfg, reps)
    if holds:
        return "strength"
    return None


def _rep_zone(cfg: SupportConfig, reps: list[int]):
    strength = cfg.acsm_rest["strength"]
    hypertrophy = cfg.acsm_rest["hypertrophy"]
    endurance = cfg.acsm_rest["endurance"]

    def in_strength(count: int) -> bool:
        return strength["reps_min"] <= count <= strength["reps_max"]

    def in_hypertrophy(count: int) -> bool:
        return hypertrophy["reps_min"] <= count <= hypertrophy["reps_max"]

    def in_endurance(count: int) -> bool:
        return count > endurance["reps_over"]

    if all(in_strength(count) for count in reps):
        return "strength"
    if all(in_hypertrophy(count) for count in reps):
        return "hypertrophy"
    if all(in_endurance(count) for count in reps):
        return "endurance"
    if any(in_strength(count) or in_hypertrophy(count) or in_endurance(count) for count in reps):
        return "conflict"
    return "gap"


def _rest_codes(cfg: SupportConfig, family: str, rest_s: int | None) -> list[str]:
    window = cfg.acsm_rest[family]
    if rest_s is None:
        return [window["reason"]]
    if family == "endurance":
        inside = rest_s < window["rest_s_under"]
    else:
        inside = window["rest_s_min"] <= rest_s <= window["rest_s_max"]
    if inside:
        return [window["reason"]]
    return [REST_OUTSIDE]


def _stretch_codes(cfg: SupportConfig, stretch: dict | None) -> list[str] | None:
    """The Behm line for this stretch. None means the block is not readable."""
    if stretch is None:
        return [cfg.behm["reason_separate"]]
    kind = stretch.get("kind")
    seconds = stretch.get("seconds_per_muscle")
    if kind not in ("static", "dynamic"):
        return None
    if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds < 1:
        return None
    before = stretch.get("before_power", False)
    if not isinstance(before, bool):
        return None
    if kind == "dynamic":
        if seconds >= cfg.behm["dynamic_at_least_s"]:
            return [cfg.behm["reason_dynamic"]]
        return [cfg.behm["reason_dynamic_short"]]
    if before:
        if seconds > cfg.behm["prolonged_over_s"]:
            return [cfg.behm["reason_static_over"]]
        return [cfg.behm["reason_static_under"]]
    return [cfg.behm["reason_separate"]]


def _named_family(part: str) -> str | None:
    """The part the athlete named, when that part is a family.

    `strength` is the resistance block from the support log. The rep
    counts choose strength, hypertrophy, or endurance.
    """
    if part in _POWER_PARTS:
        return "power"
    if part in _STRETCH_PARTS:
        return "stretch"
    if part in _NAMED_ZONES:
        return part
    return None


def _is_programme(payload: dict) -> bool:
    if payload.get("programme") is True or payload.get("program") is True:
        return True
    if any(key in payload for key in _PROGRAMME_KEYS):
        return True
    sessions = payload.get("sessions")
    return isinstance(sessions, list) and len(sessions) != 1


def _unwrap(payload: dict) -> dict:
    sessions = payload.get("sessions")
    if isinstance(sessions, list):
        only = sessions[0]
        if isinstance(only, dict):
            return only
    return payload


def _exercises(session: dict) -> list[dict] | None:
    raw = session.get("exercises")
    if raw is None:
        result = session.get("result")
        if isinstance(result, list):
            raw = result
        elif isinstance(result, dict):
            raw = result.get("exercises")
    if raw is None:
        return []
    if not isinstance(raw, list):
        return None
    parsed: list[dict] = []
    for item in raw:
        row = _exercise(item)
        if row is None:
            return None
        parsed.append(row)
    return parsed


def _exercise(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    has_reps = "reps" in raw and raw.get("reps") is not None
    has_seconds = "seconds" in raw and raw.get("seconds") is not None
    if has_reps == has_seconds:
        return None
    if has_reps:
        reps = raw.get("reps")
        if isinstance(reps, bool) or not isinstance(reps, int) or reps < 1:
            return None
        return {"reps": reps}
    seconds = raw.get("seconds")
    if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds < 1:
        return None
    return {"seconds": seconds}


def _stretch(raw: object) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        return None
    return raw


def _rest(session: dict):
    if "rest_s" not in session or session.get("rest_s") is None:
        return None
    rest_s = session.get("rest_s")
    if isinstance(rest_s, bool) or not isinstance(rest_s, int) or rest_s < 0:
        return False
    return rest_s


def _part(session: dict) -> str:
    part = session.get("part")
    if not isinstance(part, str):
        return ""
    return part.strip().lower()


def _labelled(cfg: SupportConfig, family: str, codes: list[str], isometric: bool) -> dict:
    ordered: list[str] = []
    for code in codes:
        if code not in cfg.reason_codes:
            raise SupportConfigError(f"emitted {code} is not in {cfg.path}")
        if code not in ordered:
            ordered.append(code)
    return {
        "family": family,
        "reason_codes": ordered,
        "confidence": "high",
        "ontology_version": cfg.ontology_version,
        "domain": cfg.domain,
        "isometric": isometric,
        "session_count": cfg.session_count,
        "programme": False,
    }


def _unsure(cfg: SupportConfig, codes: list[str]) -> dict:
    return {
        "family": "unsure",
        "reason_codes": list(codes),
        "confidence": "unsure",
        "ontology_version": cfg.ontology_version,
        "domain": cfg.domain,
        "isometric": False,
        "programme": PROGRAMME_REFUSED in codes,
    }


def _append(codes: list[str], code: str) -> None:
    if code not in codes:
        codes.append(code)


def _refuse_score(payload: object) -> None:
    if isinstance(payload, dict):
        for key in _BANNED:
            if key in payload:
                raise ValueError(f"{key} is not a support field")
        for value in payload.values():
            _refuse_score(value)
    elif isinstance(payload, list):
        for value in payload:
            _refuse_score(value)


def _reject_banned(value: object, where: str) -> None:
    if isinstance(value, dict):
        for key in _BANNED:
            if key in value:
                raise SupportConfigError(f"{where} has {key}")
        for key, item in value.items():
            _reject_banned(item, f"{where}.{key}")
    elif isinstance(value, list):
        for item in value:
            _reject_banned(item, where)


def _exact(mapping: dict, keys: tuple[str, ...], where: str) -> None:
    if tuple(mapping) != keys:
        raise SupportConfigError(f"{where} keys are not {', '.join(keys)}")


def _mapping(value: object, where: str) -> dict:
    if not isinstance(value, dict):
        raise SupportConfigError(f"{where} is not a table")
    return value


def _rest_window(value: object, keys: tuple[str, ...], where: str) -> dict:
    window = _mapping(value, where)
    _exact(window, keys, where)
    for key, item in window.items():
        if key == "reason":
            if not isinstance(item, str) or not item:
                raise SupportConfigError(f"{where}.reason is empty")
            continue
        if isinstance(item, bool) or not isinstance(item, int) or item <= 0:
            raise SupportConfigError(f"{where}.{key} is not a positive count")
    return window
