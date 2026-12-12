"""The document layer: horkos.yaml edited in place, keeping its comments, order and layout.

Load the file with ConfigDocument.load, change it with get_value, set_value, rename_key,
move_key and delete_key, each by KeyPath, show the change with preview, then write it with
replace_file, which is atomic and can leave a backup. YAML is only ever changed through
ruamel.yaml's round-trip objects, never by searching the text. Code outside horkos.config
changes config through the config writer, which uses these. Import from horkos.config.
"""

from horkos.backup_names import backup_path
from horkos.config.document.diff import preview
from horkos.config.document.document import ConfigDocument
from horkos.config.document.edits import (
    EditError,
    delete_key,
    get_value,
    move_key,
    rename_key,
    set_value,
)
from horkos.config.document.layout import Layout
from horkos.config.document.write import WriteError, replace_file

__all__ = [
    "ConfigDocument",
    "EditError",
    "Layout",
    "WriteError",
    "backup_path",
    "delete_key",
    "get_value",
    "move_key",
    "preview",
    "rename_key",
    "replace_file",
    "set_value",
]
