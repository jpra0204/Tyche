"""Writing the workspace's configuration files (ADR-0047).

Available now: ``set_values``, which changes values in a TOML file's text and keeps every
comment, blank line and key order (tomlkit); and ``replace_with_backup``, which keeps
the file as it was in a history folder and writes the new one atomically.

This is the only package that imports tomlkit (an import contract says so). Reading
the configuration stays in ``tyche.config``, with the standard library's ``tomllib``.
"""

from tyche.adapters.config_files.toml_file import (
    TomlEditError,
    replace_with_backup,
    set_values,
)

__all__ = ["TomlEditError", "replace_with_backup", "set_values"]
