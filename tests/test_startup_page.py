# test_startup_page.py — the track page renders first. Continue opens Log in.

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.jpeg_size import jpeg_size
from ui.startup import (
    CREATOR_STATEMENT,
    HEADLINE,
    PHOTO_CREDIT,
    PHOTO_PATH,
    SEEN_KEY,
    acknowledge_startup,
    startup_css,
    startup_html,
    startup_pending,
)

TRACK_SHA256 = "39c70865c53f556d63f3231dfdd8d6e3826e4c2f277d29ef24bce08b4f3a19f3"


def test_the_photo_is_the_track_without_the_infield() -> None:
    """16:9, the red track, and no green infield along the top."""
    if not PHOTO_PATH.is_file():
        raise AssertionError(PHOTO_PATH)
    if PHOTO_PATH.stat().st_size >= 1_000_000:
        raise AssertionError(PHOTO_PATH.stat().st_size)
    digest = hashlib.sha256(PHOTO_PATH.read_bytes()).hexdigest()
    if digest != TRACK_SHA256:
        raise AssertionError(digest)
    width, height = jpeg_size(PHOTO_PATH)
    if width < 1920 or width * 9 != height * 16:
        raise AssertionError((width, height))


def test_startup_page_renders_and_leads_to_login() -> None:
    """The track page is still in the file, ahead of login.

    A visit now stops on the moved screen, so Continue is not what opens.
    """
    if HEADLINE != "RIO headline goes here":
        raise AssertionError(HEADLINE)
    if CREATOR_STATEMENT != "Personal creator statement goes here.":
        raise AssertionError(CREATOR_STATEMENT)
    if PHOTO_CREDIT != "Photo by Giant Asparagus on Pexels":
        raise AssertionError(PHOTO_CREDIT)
    source = (ROOT / "ui" / "startup.py").read_text(encoding="utf-8")
    if "Photo by Giant Asparagus on Pexels" not in source:
        raise AssertionError("the photo credit is missing")
    if "pexels.com/photo/aerial-view-of-empty-athletic-track-and-field-35678275" not in source:
        raise AssertionError("the photo source is missing")
    for token in (
        "engines",
        "explain(",
        "urlopen",
        "localStorage",
        "probability",
        "readiness",
        "intervals",
    ):
        if token in source:
            raise AssertionError(token)
    html = startup_html()
    css = startup_css()
    for piece in (
        HEADLINE,
        CREATOR_STATEMENT,
        PHOTO_CREDIT,
        "Placeholder",
        "Personal creator statement",
        'data-placeholder="personal-creator-statement"',
        "rio-startup-shade",
        "rio-startup-statement",
    ):
        if piece not in html and piece not in css:
            raise AssertionError(piece)
    if "data:image/jpeg;base64," not in css or "background-size: cover" not in css:
        raise AssertionError("the photo is not the full-screen background")
    if "rgba(0, 0, 0, 0.64)" not in css:
        raise AssertionError("the dark overlay is missing")
    fresh: dict[str, object] = {}
    if not startup_pending(fresh):
        raise AssertionError("a new session skipped the startup page")
    acknowledge_startup(fresh)
    if startup_pending(fresh) or fresh.get(SEEN_KEY) is not True:
        raise AssertionError("Continue did not leave the startup page")
    if not startup_pending({}):
        raise AssertionError("another session stayed on the far side of Continue")

    app = (ROOT / "ui" / "streamlit_app.py").read_text(encoding="utf-8")
    boot = app[app.index("\nst.set_page_config(") :]
    gate_at = boot.index("if _account_identity() is None:")
    head = boot[:gate_at]
    if "startup_pending(st.session_state)" not in head or "render_startup()" not in head:
        raise AssertionError("startup is not before login")
    if "acknowledge_startup(st.session_state)" not in head or "st.stop()" not in head:
        raise AssertionError("Continue does not leave the startup page")
    if head.index("render_startup()") > head.index("_restore_session()"):
        raise AssertionError("startup is after the session restore")
    if head.index("_open_restored_session(") < head.index("_restore_session()"):
        raise AssertionError("a reload routes before the token is restored")
    login_gate = boot[gate_at : boot.index("st.navigation(")]
    if "_render_login()" not in login_gate or "st.stop()" not in login_gate:
        raise AssertionError("Continue does not lead to login")
    if "localStorage" in (ROOT / "ui" / "startup.py").read_text(encoding="utf-8"):
        raise AssertionError("startup is stored in this browser")


def main() -> None:
    test_the_photo_is_the_track_without_the_infield()
    test_startup_page_renders_and_leads_to_login()
    print("startup page ok")


if __name__ == "__main__":
    main()
