"""The made-up people and their identities."""

from horkos.sample.people import DANA, SAM, identity


def test_people_are_made_up_on_a_reserved_domain() -> None:
    for person in (DANA, SAM):
        assert person.email.endswith("@acme.example")


def test_identity_makes_the_person_author_and_committer() -> None:
    assert identity(SAM, "@0 +0000") == {
        "GIT_AUTHOR_NAME": "Sam Okafor",
        "GIT_AUTHOR_EMAIL": "sam@acme.example",
        "GIT_AUTHOR_DATE": "@0 +0000",
        "GIT_COMMITTER_NAME": "Sam Okafor",
        "GIT_COMMITTER_EMAIL": "sam@acme.example",
        "GIT_COMMITTER_DATE": "@0 +0000",
    }
