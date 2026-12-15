"""problems.py: RFC 9457 problem details, with the request id and no exception text."""

import json

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from horkos.server.context import REQUEST, RequestFacts
from horkos.server.problems import DETAILS, MEDIA_TYPE, problem


def test_a_problem_has_the_rfc_members_and_the_request_id() -> None:
    request = make_mocked_request("GET", "/")
    request[REQUEST] = RequestFacts("abc123")
    response = problem(request, 405, Allow="GET")
    assert response.status == 405
    assert response.content_type == MEDIA_TYPE
    assert response.headers["Allow"] == "GET"
    assert isinstance(response.text, str)
    assert json.loads(response.text) == {
        "type": "about:blank",
        "title": "Method Not Allowed",
        "status": 405,
        "detail": DETAILS[405],
        "code": "request.method-not-allowed",
        "request_id": "abc123",
    }


def test_a_logged_error_carries_its_id_and_every_status_its_code() -> None:
    request = make_mocked_request("GET", "/")
    body = json.loads(str(problem(request, 500, error_id="7f3a2c1b").text))
    assert (body["code"], body["error_id"]) == ("internal.unexpected", "7f3a2c1b")
    assert json.loads(str(problem(request, 422).text))["code"] == "request.bad"
    assert json.loads(str(problem(request, 502).text))["code"] == "internal.unexpected"


def test_a_problem_before_the_request_id_and_with_no_detail_of_its_own() -> None:
    response = problem(make_mocked_request("GET", "/"), 418, None)
    assert isinstance(response, web.Response)
    assert isinstance(response.text, str)
    body = json.loads(response.text)
    assert "request_id" not in body
    assert body["detail"] == "I'm a Teapot."


def test_a_given_detail_replaces_the_standard_one() -> None:
    response = problem(make_mocked_request("GET", "/"), 503, "The ledger is closed.")
    assert isinstance(response.text, str)
    assert json.loads(response.text)["detail"] == "The ledger is closed."


def test_extension_members_never_replace_the_standard_ones() -> None:
    """A refusal's fix and facts are added, but can't change the status or code a client reads."""
    request = make_mocked_request("GET", "/")
    extra = {"fix": "reload the room.", "revision": 4, "status": 200, "code": "x.y"}
    body = json.loads(
        str(problem(request, 412, "Changed.", code="rooms.changed", extra=extra).text)
    )
    assert (body["status"], body["code"]) == (412, "rooms.changed")
    assert (body["fix"], body["revision"]) == ("reload the room.", 4)
