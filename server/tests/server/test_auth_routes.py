"""auth_routes.py: making codes, signing in once, who am I, sign out, rotate, and the sign-in page.

The page's script is checked by its content here; a browser test of it comes with P4.11.
"""

from html.parser import HTMLParser
from importlib.resources import files
from pathlib import Path

import pytest

from horkos.server.context import SESSIONS
from horkos.server.middleware.security_headers import content_security_policy
from tests.server.kit import TOKEN, client_for, make_app

PAGES = files("horkos.server") / "pages"


@pytest.mark.asyncio
async def test_a_code_signs_a_browser_in_once(tmp_path: Path) -> None:
    """A link opened twice, or replayed from a log, makes one session only."""
    app = make_app(tmp_path)
    async with client_for(app) as operator, client_for(app, token=False) as browser:
        made = await (await operator.post("/api/auth/sign-in-codes")).json()
        assert made["expires_in"] == 60
        assert made["code"].startswith("horkos_code_")
        first = await browser.post("/api/auth/session", json={"code": made["code"]})
        answer = await first.json()
        assert (first.status, answer["idle_hours"]) == (200, 12)
        again = await browser.post("/api/auth/session", json={"code": made["code"]})
        refused = await again.json()
        assert (again.status, refused["code"]) == (400, "auth.code-invalid")
        assert refused["detail"].startswith("This sign-in link was already used")
        assert made["code"] not in str(refused)
        mine = {"Authorization": f"Bearer {answer['session']}"}
        assert await (await browser.get("/api/auth/session", headers=mine)).json() == {
            "via": "session"
        }
        assert await (await operator.get("/api/auth/session")).json() == {
            "via": "token", "sessions": 1}  # fmt: skip


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [b"", b"not json", b"[]", b'{"code": 7}', b"\xff"])
async def test_a_body_without_a_code_is_400(tmp_path: Path, body: bytes) -> None:
    async with client_for(make_app(tmp_path), token=False) as client:
        response = await client.post("/api/auth/session", data=body)
        assert response.status == 400


@pytest.mark.asyncio
async def test_sign_out_ends_this_session_only(tmp_path: Path) -> None:
    app = make_app(tmp_path)
    sessions = app[SESSIONS]
    one, two = (sessions.start_session(sessions.issue_code()) for _ in range(2))
    async with client_for(app, token=False) as browser:
        out = await browser.delete("/api/auth/session", headers={"Authorization": f"Bearer {one}"})
        assert out.status == 204
        again = await browser.get("/api/auth/session", headers={"Authorization": f"Bearer {one}"})
        assert again.status == 401
        other = await browser.get("/api/auth/session", headers={"Authorization": f"Bearer {two}"})
        assert other.status == 200
    async with client_for(app) as operator:
        response = await operator.delete("/api/auth/session")
        assert response.status == 400
        assert "horkos token rotate" in (await response.json())["detail"]


@pytest.mark.asyncio
async def test_rotate_signs_every_browser_out_and_refuses_the_old_token(tmp_path: Path) -> None:
    app = make_app(tmp_path)
    session = app[SESSIONS].start_session(app[SESSIONS].issue_code())
    async with client_for(app) as operator:
        assert (await operator.post("/api/auth/token/rotate")).status == 204
        assert (await operator.get("/api/auth/session")).status == 401
        signed_in = {"Authorization": f"Bearer {session}"}
        assert (await operator.get("/api/auth/session", headers=signed_in)).status == 401
    assert app[SESSIONS].check(TOKEN).kind == "unknown"


@pytest.mark.asyncio
async def test_the_sign_in_page_is_served_with_every_security_header(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path), token=False) as client:
        page = await client.get("/sign-in")
        script = await client.get("/sign-in.js")
    assert page.content_type == "text/html"
    assert page.charset == "utf-8"
    assert script.content_type == "text/javascript"
    policy = page.headers["Content-Security-Policy"]
    assert policy == content_security_policy({})  # No extend_csp: the page needs nothing more.
    assert "'unsafe-inline'" not in policy
    assert page.headers["Cache-Control"] == "no-store"
    assert page.headers["Referrer-Policy"] == "no-referrer"


class Tags(HTMLParser):
    """Every start tag with its attributes, and the text inside each <script>, as a browser's
    parser sees them: names in lower case, whatever case the file uses."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.script_text: list[str] = []
        self._in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))
        self._in_script = tag == "script"

    def handle_endtag(self, tag: str) -> None:
        self._in_script = False

    def handle_data(self, data: str) -> None:
        if self._in_script and data.strip():
            self.script_text.append(data)


def test_the_page_has_no_inline_script_or_style() -> None:
    """default-src 'self' blocks inline script and style: the page must work without either."""
    html = (PAGES / "sign-in.html").read_text(encoding="utf-8")
    parsed = Tags()
    parsed.feed(html)
    parsed.close()
    scripts = [attrs for tag, attrs in parsed.tags if tag == "script"]
    assert scripts == [{"src": "/sign-in.js", "defer": None}]
    assert parsed.script_text == []
    assert not [tag for tag, _ in parsed.tags if tag == "style"]
    attributes = {name for _, attrs in parsed.tags for name in attrs}
    assert "style" not in attributes
    assert not [name for name in attributes if name.startswith("on")]  # No inline handlers.
    assert 'role="status"' in html
    assert html.count("<h1>") == 1
    assert "<noscript>" in html
    assert 'content="light dark"' in html
    assert "http" not in html.replace("http-equiv", "")  # No external fonts or scripts.


def test_the_script_removes_the_code_before_any_request() -> None:
    """The code leaves the address bar first, so history and a screenshot never keep it."""
    script = (PAGES / "sign-in.js").read_text(encoding="utf-8")
    assert script.index("history.replaceState") < script.index("fetch(")
    assert 'localStorage.setItem("horkos.session"' in script
    assert "Signed in to this room. You can close this tab." in script
    assert "This sign-in link was already used or is more than a minute old." in script
    assert "document.cookie" not in script
    assert "eval(" not in script
    assert 'credentials: "same-origin"' in script  # A proxy's own login still reaches it.
