"""The config writer: the one way code changes horkos.yaml and role files.

Build a change as a tuple of edits, plan it with plan_change, which makes it in memory and checks
the result, show the plan's diffs and problems, then write it with apply_plan, which refuses a
file changed since it was read and writes every file or none. Comments and layout are kept.
Import from horkos.config. See "Changing config from code" in CONTRIBUTING.md.
"""

from horkos.config.writer.apply import Applied, apply_plan
from horkos.config.writer.edits import (
    MAX_ROLE_FILE_BYTES,
    DeleteKey,
    Edit,
    MoveKey,
    RenameKey,
    SetValue,
    WriteRoleFile,
    edit_from_json,
)
from horkos.config.writer.file_change import FileChange
from horkos.config.writer.plan import Plan, plan_change

__all__ = [
    "MAX_ROLE_FILE_BYTES",
    "Applied",
    "DeleteKey",
    "Edit",
    "FileChange",
    "MoveKey",
    "Plan",
    "RenameKey",
    "SetValue",
    "WriteRoleFile",
    "apply_plan",
    "edit_from_json",
    "plan_change",
]
