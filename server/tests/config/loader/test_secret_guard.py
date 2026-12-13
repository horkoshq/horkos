"""secret_guard.py: the secrets guard's findings, placed where each key or value was set.

The guard's own rules are tested in tests/secrets/test_config_guard.py, with the whole loader."""

from horkos.config.loader.secret_guard import secret_problems
from horkos.config.loader.sources import KeyPath, Origin, Source
from tests.secrets.kit import token


def test_a_finding_takes_the_nearest_place_set_above_it() -> None:
    whole = Source.environment("HORKOS_PROJECT__NAME")
    origins = {KeyPath(("agents",)): Origin(whole, whole)}
    [problem] = secret_problems({"agents": [{"role": token("slack-bot")}]}, origins)
    assert problem.source == whole
    [unplaced] = secret_problems({"x": token("slack-bot")}, {})
    assert unplaced.source is None
