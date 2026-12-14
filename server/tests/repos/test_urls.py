"""Remote URLs: owner/name from every form git takes, and no credential ever kept."""

import pytest

from horkos.repos import RemoteAddress, parse_remote_url, strip_credentials
from horkos.repos.urls import scrub

COMMERCE = RemoteAddress("github.com", "acme", "commerce")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/acme/commerce", COMMERCE),
        ("https://github.com/acme/commerce.git", COMMERCE),
        ("https://github.com/acme/commerce/", COMMERCE),
        ("git@github.com:acme/commerce.git", COMMERCE),
        ("git@github.com:acme/commerce", COMMERCE),
        ("ssh://git@github.com/acme/commerce.git", COMMERCE),
        ("ssh://git@GitHub.com:22/acme/commerce.git", COMMERCE),
        ("git://github.com/acme/commerce.git", COMMERCE),
        ("https://ghp_token@github.com/acme/commerce.git", COMMERCE),
        ("persistent-https::https://github.com/acme/commerce", COMMERCE),
        (
            "https://ghe.acme.example/acme/commerce.git",
            RemoteAddress("ghe.acme.example", "acme", "commerce"),
        ),
        (
            "git@ghe.acme.example:Acme/Commerce.git",
            RemoteAddress("ghe.acme.example", "Acme", "Commerce"),
        ),
        ("https://[::1]:8443/acme/commerce", RemoteAddress("::1", "acme", "commerce")),
    ],
)
def test_owner_and_name_from_every_url_form(url: str, expected: RemoteAddress) -> None:
    """https, scp-like and ssh URLs, with or without .git, on github.com or another host."""
    assert parse_remote_url(url) == expected
    assert expected.slug == f"{expected.owner}/{expected.name}"


@pytest.mark.parametrize(
    "url",
    [
        "/srv/git/acme.git",
        "../acme.git",
        "./foo:bar",
        "C:\\code\\acme",
        "C:/code/acme",
        "file:///srv/git/acme/commerce.git",
        "git@github.com:commerce.git",
        "https://github.com/",
        "https://[bad/acme/commerce",
        "",
    ],
)
def test_a_local_path_or_a_short_path_has_no_address(url: str) -> None:
    """A local path, a Windows drive, a file URL or a path with one part points to no
    owner/name."""
    assert parse_remote_url(url) is None


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://ghp_abc@github.com/acme/commerce.git", "https://github.com/acme/commerce.git"),
        ("https://dana:hunter2@ghe.example/acme/x", "https://ghe.example/acme/x"),
        ("http://x-token:t0k@host:8080/a/b", "http://host:8080/a/b"),
        ("ssh://git:hunter2@github.com/acme/x.git", "ssh://git@github.com/acme/x.git"),
        ("git+ssh://dana:pw@host/a/b", "git+ssh://dana@host/a/b"),
        ("persistent-https::https://u:p@host/a/b", "persistent-https::https://host/a/b"),
        ("git@github.com:acme/x.git", "git@github.com:acme/x.git"),
        ("https://github.com/acme/x", "https://github.com/acme/x"),
        ("/srv/acme.git", "/srv/acme.git"),
        ("https://dana:p@ss@host/a/b", "https://host/a/b"),
        ("https://dana:pa#ss@host/a/b", "https://host/a/b"),
        ("https://dana:pa?ss@host/a/b", "https://host/a/b"),
        ("https://dana:a/b@host/x", "https://dana:a/b@host/x"),
        ("ssh://git:p@#?ss@host/a/b", "ssh://git@host/a/b"),
    ],
)
def test_credentials_are_stripped(url: str, expected: str) -> None:
    """A token or password before the host is never kept; an ssh account name is."""
    assert strip_credentials(url) == expected


def test_a_url_python_cant_split_still_loses_its_credentials() -> None:
    """A malformed URL still loses its user and password."""
    assert strip_credentials("https://u:p@[bad/a") == "https://[bad/a"


def test_scrub_takes_credentials_out_of_any_text() -> None:
    """A message from git that quotes a URL never carries its credentials on, even a password
    holding @."""
    text = "fatal: unable to access 'https://dana:hun@ter2@host/a/b/': 403"
    assert scrub(text) == "fatal: unable to access 'https://host/a/b/': 403"


@pytest.mark.parametrize("password", ["p@ss", "pa#ss", "pa?ss"])
def test_a_password_never_moves_the_host(password: str) -> None:
    """Parsing reads the host after the last @, as git does, whatever the password holds."""
    url = f"https://dana:{password}@github.com/acme/commerce.git"
    assert parse_remote_url(url) == COMMERCE
