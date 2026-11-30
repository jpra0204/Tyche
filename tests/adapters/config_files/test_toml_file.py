"""Changing values in a TOML file, and writing it with a backup (ADR-0047)."""

import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tyche.adapters.config_files import TomlEditError, replace_with_backup, set_values

PROFILE = """\
# How much of the account one trade may lose at its stop.
risk_per_trade = "0.01"

# The most positions held at once.
max_open_positions = 5  # across every strategy
"""

AT = datetime(2026, 11, 29, 15, 4, 5, 123456, tzinfo=UTC)


class TestSetValues:
    def test_changes_only_the_values_and_keeps_every_comment(self) -> None:
        text = set_values(PROFILE, {"risk_per_trade": "0.015"})

        assert text == PROFILE.replace('"0.01"', '"0.015"')

    def test_an_integer_stays_an_integer(self) -> None:
        text = set_values(PROFILE, {"max_open_positions": 3})

        assert tomllib.loads(text)["max_open_positions"] == 3
        assert "# The most positions held at once." in text

    def test_a_new_key_is_added(self) -> None:
        text = set_values(PROFILE, {"daily_loss_limit": "0.03"})

        assert tomllib.loads(text)["daily_loss_limit"] == "0.03"
        assert text.startswith(PROFILE.rstrip("\n"))

    def test_a_value_already_equal_is_left_as_written(self) -> None:
        text = (
            "[parameters]\n"
            "instruments = [\n"
            '    { symbol = "SPY", exchange = "ARCX", asset_class = "etf" },\n'
            "]\n"
            "holdings = 3\n"
        )

        changed = set_values(
            text,
            {
                "instruments": [{"symbol": "SPY", "exchange": "ARCX", "asset_class": "etf"}],
                "holdings": 2,
            },
            table="parameters",
        )

        assert changed == text.replace("holdings = 3", "holdings = 2")

    def test_in_a_table(self) -> None:
        text = set_values(
            '[strategies]\n# one line each\nbuy_and_hold = "1.0"\n\n[backtest]\nx = 1\n',
            {"buy_and_hold": "0.5", "trend_rotation": "0.5"},
            table="strategies",
        )

        data = tomllib.loads(text)
        assert data["strategies"] == {"buy_and_hold": "0.5", "trend_rotation": "0.5"}
        assert data["backtest"] == {"x": 1}
        assert "# one line each" in text

    def test_removes_a_key_and_keeps_the_rest(self) -> None:
        text = '[strategies]\n# one line each\nbuy_and_hold = "0.5"\ntrend_rotation = "0.5"\n'

        changed = set_values(
            text, {"buy_and_hold": "1.0"}, table="strategies", remove=["trend_rotation", "x"]
        )

        assert tomllib.loads(changed) == {"strategies": {"buy_and_hold": "1.0"}}
        assert "# one line each" in changed

    def test_a_missing_table_is_added(self) -> None:
        text = set_values("a = 1\n", {"starting_cash": "1000"}, table="backtest")

        assert tomllib.loads(text) == {"a": 1, "backtest": {"starting_cash": "1000"}}

    def test_refuses_text_that_is_not_toml(self) -> None:
        with pytest.raises(TomlEditError, match="not valid TOML"):
            set_values("a = = 1", {"a": 2})

    def test_refuses_a_value_named_as_a_table(self) -> None:
        with pytest.raises(TomlEditError, match="not a table"):
            set_values("backtest = 1\n", {"x": 2}, table="backtest")


class TestReplaceWithBackup:
    def test_keeps_the_old_file_then_writes_the_new(self, tmp_path: Path) -> None:
        path = tmp_path / "config" / "risk" / "default.toml"
        path.parent.mkdir(parents=True)
        path.write_text("old\n")
        history = tmp_path / "config" / ".history"

        backup = replace_with_backup(path, "new\n", history, AT)

        assert path.read_text() == "new\n"
        assert backup == history / "20261129T150405123456Z-risk-default.toml"
        assert backup.read_text() == "old\n"
        assert list(path.parent.iterdir()) == [path]  # no temporary file left

    def test_a_new_file_has_no_backup(self, tmp_path: Path) -> None:
        path = tmp_path / "careful.toml"

        backup = replace_with_backup(path, "new\n", tmp_path / ".history", AT)

        assert backup is None
        assert path.read_text() == "new\n"
        assert not (tmp_path / ".history").exists()
