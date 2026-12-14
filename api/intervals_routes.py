# intervals_routes.py — /intervals/* stays missing in this phase.

"""A closed flag or a blank credential is a missing path.

This phase has no handler, so a configured process is a missing path too.
A later handler belongs above the catch-all. The first match wins.
Nothing here calls the network or stores a credential.
"""

from __future__ import annotations

from fastapi import APIRouter

from api.errors import ApiError
from api.intervals_config import configured

router = APIRouter(prefix="/intervals", tags=["intervals"])

_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def _missing() -> None:
    if not configured():
        raise ApiError(404, "Not Found")
    raise ApiError(404, "Not Found")


@router.api_route("", methods=_METHODS, include_in_schema=False)
def intervals_root() -> None:
    _missing()


@router.api_route("/", methods=_METHODS, include_in_schema=False)
def intervals_slash() -> None:
    _missing()


@router.api_route("/{rest:path}", methods=_METHODS, include_in_schema=False)
def intervals_rest(rest: str) -> None:
    del rest
    _missing()
