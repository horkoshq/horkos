"""SchemaNode: one place in the JSON Schema, with every fragment that applies there."""

from typing import Any

type Schema = dict[str, Any]


class SchemaNode:
    """One place in the schema: the fragments that apply there, each with its $ref followed."""

    def __init__(self, fragments: list[Schema], defs: Schema) -> None:
        self.defs = defs
        self.fragments: list[Schema] = []
        for fragment in fragments:
            self._add(fragment)

    def _add(self, fragment: Schema) -> None:
        """Add `fragment`, its $ref's target merged in, after the branches of its allOf that
        always apply. A branch with an if applies only sometimes: fields.py reads those."""
        if "$ref" in fragment:
            target = self.defs[fragment["$ref"].removeprefix("#/$defs/")]
            fragment = {**target, **{k: v for k, v in fragment.items() if k != "$ref"}}
        for branch in fragment.get("allOf", []):
            if "if" not in branch:
                self._add(branch)
        self.fragments.append(fragment)

    def first(self, key: str, default: Any = None) -> Any:
        """The value of `key` in the first fragment that has it."""
        return next((each[key] for each in self.fragments if key in each), default)

    def every(self, key: str) -> list[Any]:
        """The value of `key` in each fragment that has it."""
        return [each[key] for each in self.fragments if key in each]

    def child(self, fragments: list[Schema]) -> "SchemaNode":
        """The place that `fragments`, found under this one, describe."""
        return SchemaNode(fragments, self.defs)
