"""ConfigModel, the base of every model in horkos.yaml."""

from pydantic import BaseModel, ConfigDict


class ConfigModel(BaseModel):
    """A part of horkos.yaml. It holds settings only, and adds no behaviour.

    Unknown keys are errors, so a typo never becomes a setting that is quietly ignored. Models are
    frozen, because a running room changes its config only through the config writer. Text is
    stripped, defaults are checked like any value, and field docstrings become their descriptions.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        validate_default=True,
        use_attribute_docstrings=True,
    )
