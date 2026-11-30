"""Saving a change to the workspace's configuration, checked first (ADR-0047).

Every save follows the same three steps:

1. **Change the text.** Only the values the form shows are set; comments stay
   (``tyche.adapters.config_files.set_values``).
2. **Check it in a copy.** The workspace's ``config/`` is copied into a temporary
   folder, the changed file is written there, and the copy is loaded as
   ``tyche config check --risk-profile <profile>`` loads it: the configuration, every
   risk profile against the guardrails, every strategy built. A change the check refuses
   is never written; the error says why, as the check would.
3. **Write it, with a backup.** The file as it was goes to ``config/.history/``; the new
   one is written atomically. The save is logged.

E1 saves risk profiles (edit, and create from a copy). E2 and E3 add strategies,
budgets and the starting cash through the same steps.
"""

import logging
import re
import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from tyche.adapters.config_files import TomlEditError, replace_with_backup, set_values
from tyche.config import ConfigError, Workspace, load_config
from tyche.core.ports import Clock
from tyche.runtime.kill_switch import status
from tyche.runtime.strategies import build_strategies

_log = logging.getLogger(__name__)

HISTORY_FOLDER = ".history"
"""Where each file is kept as it was before a save, inside ``config/``."""

NAME = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")
"""A new profile's or strategy's name: it becomes a file name and a run-record key."""


class ConfigEditError(Exception):
    """The change was not saved: the name is taken or missing, or the check refused it."""


@dataclass(frozen=True, slots=True)
class RiskProfileValues:
    """A risk profile's five limits, as the form gives them (ADR-0032)."""

    risk_per_trade: Decimal
    max_open_positions: int
    max_position_size: Decimal
    daily_loss_limit: Decimal
    drawdown_kill: Decimal

    def as_toml(self) -> dict[str, str | int]:
        """As the file writes them: decimals as strings, so they stay exact."""
        return {
            "risk_per_trade": str(self.risk_per_trade),
            "max_open_positions": self.max_open_positions,
            "max_position_size": str(self.max_position_size),
            "daily_loss_limit": str(self.daily_loss_limit),
            "drawdown_kill": str(self.drawdown_kill),
        }


@dataclass(frozen=True, slots=True)
class SaveOutcome:
    """A change written.

    Attributes:
        path: The file written, relative to the workspace.
        backup: Where the file as it was is kept, relative to the workspace, or ``None``
            for a new file.
        config_hash: The configuration's hash with the change, under the profile it was
            checked with.
    """

    path: str
    backup: str | None
    config_hash: str


def paper_started(workspace: Workspace) -> bool:
    """True once a paper run has saved state: from then on, the next paper run trades
    with whatever is saved. A state database that cannot be read counts as started."""
    current = status(workspace)
    return current.checkpoint is not None or current.unreadable is not None


def history_dir(workspace: Workspace) -> Path:
    return workspace.config_dir / HISTORY_FOLDER


def save_risk_profile(
    workspace: Workspace,
    name: str,
    values: RiskProfileValues,
    *,
    clock: Clock,
    copy_from: str | None = None,
) -> SaveOutcome:
    """Change the risk profile ``name``, or with ``copy_from`` create it from a copy.

    Raises:
        ConfigEditError: The profile is missing (or, to create, already exists), or the
            configuration with the change does not pass its check.
    """
    path = workspace.risk_dir / f"{name}.toml"
    if copy_from is None:
        if not path.is_file():
            raise ConfigEditError(f"no risk profile named {name!r} in config/risk/")
        source = path
    else:
        if not NAME.match(name):
            raise ConfigEditError(
                f"{name!r} cannot name a profile: use lower-case letters, digits, - and _, "
                "starting with a letter, at most 40 characters"
            )
        if path.exists():
            raise ConfigEditError(f"a risk profile named {name!r} already exists")
        source = workspace.risk_dir / f"{copy_from}.toml"
        if not source.is_file():
            raise ConfigEditError(f"no risk profile named {copy_from!r} to copy")
    text = _set(source, values.as_toml())
    return _save(workspace, path, text, profile=name, keys=values.as_toml(), clock=clock)


def _set(source: Path, values: Mapping[str, str | int], table: str | None = None) -> str:
    try:
        return set_values(source.read_text(encoding="utf-8"), values, table=table)
    except TomlEditError as error:
        raise ConfigEditError(f"{source.name}: {error}") from None


def _save(
    workspace: Workspace,
    path: Path,
    text: str,
    *,
    profile: str,
    keys: Mapping[str, object],
    clock: Clock,
) -> SaveOutcome:
    relative = path.relative_to(workspace.root)
    config_hash = _checked(workspace, relative, text, profile)
    backup = replace_with_backup(path, text, history_dir(workspace), clock.now())
    outcome = SaveOutcome(
        path=str(relative),
        backup=str(backup.relative_to(workspace.root)) if backup is not None else None,
        config_hash=config_hash,
    )
    _log.warning(
        "config saved",
        extra={
            "fields": {
                "path": outcome.path,
                "keys": sorted(keys),
                "backup": outcome.backup,
                "config_hash": config_hash,
            }
        },
    )
    return outcome


def _checked(workspace: Workspace, relative: Path, text: str, profile: str) -> str:
    """The configuration's hash with ``text`` at ``relative``, if it passes its check."""
    with tempfile.TemporaryDirectory(prefix="tyche-config-check-") as folder:
        root = Path(folder)
        shutil.copytree(
            workspace.config_dir,
            root / workspace.config_dir.name,
            ignore=shutil.ignore_patterns(HISTORY_FOLDER),
        )
        (root / relative).write_text(text, encoding="utf-8")
        try:
            config = load_config(Workspace(root), profile)
            build_strategies(config)
        except ConfigError as error:
            message = str(error).replace(str(root), str(workspace.root))
            raise ConfigEditError(f"not saved: the check refuses it.\n{message}") from None
        return config.config_hash
