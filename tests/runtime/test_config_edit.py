"""Saving a risk profile from the console: changed, checked, backed up (ADR-0047)."""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from tests.config.test_risk_config import add_risk_table
from tyche.config import Workspace, init_workspace, load_config, read_strategy
from tyche.core.sim import SimClock
from tyche.runtime.config_edit import (
    ConfigEditError,
    RiskProfileValues,
    save_budgets,
    save_risk_profile,
    save_starting_cash,
    save_strategy,
)

NOW = SimClock(datetime(2026, 11, 29, 15, 0, tzinfo=UTC))

CAREFUL = RiskProfileValues(
    risk_per_trade=Decimal("0.005"),
    max_open_positions=3,
    max_position_size=Decimal("0.20"),
    daily_loss_limit=Decimal("0.02"),
    drawdown_kill=Decimal("0.10"),
)


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    home = tmp_path / "home"
    home.mkdir()
    return init_workspace(home / "ws", user_home=home)


def default_file(workspace: Workspace) -> Path:
    return workspace.risk_dir / "default.toml"


class TestEditing:
    def test_changes_the_values_and_keeps_the_comments(self, workspace: Workspace) -> None:
        before = default_file(workspace).read_text()

        outcome = save_risk_profile(workspace, "default", CAREFUL, clock=NOW)

        after = default_file(workspace).read_text()
        assert load_config(workspace).risk_profile.risk_per_trade == Decimal("0.005")
        assert [line for line in after.splitlines() if line.startswith("#")] == [
            line for line in before.splitlines() if line.startswith("#")
        ]
        assert outcome.path == "config/risk/default.toml"
        assert outcome.config_hash == load_config(workspace).config_hash

    def test_keeps_the_file_as_it_was(self, workspace: Workspace) -> None:
        before = default_file(workspace).read_text()

        outcome = save_risk_profile(workspace, "default", CAREFUL, clock=NOW)

        assert outcome.backup == "config/.history/20261129T150000000000Z-risk-default.toml"
        assert (workspace.root / outcome.backup).read_text() == before

    def test_a_backup_is_never_read_as_config(self, workspace: Workspace) -> None:
        save_risk_profile(workspace, "default", CAREFUL, clock=NOW)

        assert load_config(workspace).risk_profiles == ("default",)

    def test_refuses_a_limit_above_its_guardrail_and_changes_nothing(
        self, workspace: Workspace
    ) -> None:
        before = default_file(workspace).read_text()
        loose = RiskProfileValues(
            risk_per_trade=Decimal("0.5"),
            max_open_positions=5,
            max_position_size=Decimal("0.20"),
            daily_loss_limit=Decimal("0.03"),
            drawdown_kill=Decimal("0.15"),
        )

        with pytest.raises(ConfigEditError, match="the check refuses it") as caught:
            save_risk_profile(workspace, "default", loose, clock=NOW)

        assert "risk_per_trade" in str(caught.value)
        assert "tyche-config-check" not in str(caught.value)  # names the real workspace
        assert default_file(workspace).read_text() == before
        assert not (workspace.config_dir / ".history").exists()

    def test_refuses_a_profile_a_strategy_s_own_limit_breaks(self, workspace: Workspace) -> None:
        add_risk_table(workspace, 'risk_per_trade = "0.008"\n')

        with pytest.raises(ConfigEditError, match="may only be stricter"):
            save_risk_profile(workspace, "default", CAREFUL, clock=NOW)

    def test_refuses_a_profile_that_does_not_exist(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="no risk profile named 'stage-9'"):
            save_risk_profile(workspace, "stage-9", CAREFUL, clock=NOW)


class TestCreating:
    def test_from_a_copy_with_its_comments(self, workspace: Workspace) -> None:
        outcome = save_risk_profile(workspace, "careful", CAREFUL, copy_from="default", clock=NOW)

        assert outcome.path == "config/risk/careful.toml"
        assert outcome.backup is None
        text = (workspace.risk_dir / "careful.toml").read_text()
        assert text.startswith("#")
        config = load_config(workspace, "careful")
        assert config.risk_profile.max_open_positions == 3
        assert config.risk_profiles == ("careful", "default")

    def test_refuses_a_name_already_taken(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="already exists"):
            save_risk_profile(workspace, "default", CAREFUL, copy_from="default", clock=NOW)

    @pytest.mark.parametrize("name", ["", "Careful", "-x", "1x", "../x", "a b", "x" * 41])
    def test_refuses_a_name_that_cannot_be_a_file(self, workspace: Workspace, name: str) -> None:
        with pytest.raises(ConfigEditError, match="cannot name a profile"):
            save_risk_profile(workspace, name, CAREFUL, copy_from="default", clock=NOW)

    def test_refuses_to_copy_a_profile_that_does_not_exist(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="to copy"):
            save_risk_profile(workspace, "careful", CAREFUL, copy_from="bold", clock=NOW)

    def test_a_refused_new_profile_leaves_no_file(self, workspace: Workspace) -> None:
        loose = RiskProfileValues(
            risk_per_trade=Decimal("0.01"),
            max_open_positions=50,
            max_position_size=Decimal("0.20"),
            daily_loss_limit=Decimal("0.03"),
            drawdown_kill=Decimal("0.15"),
        )

        with pytest.raises(ConfigEditError):
            save_risk_profile(workspace, "wide", loose, copy_from="default", clock=NOW)

        assert not (workspace.risk_dir / "wide.toml").exists()


SPY = {"symbol": "SPY", "exchange": "ARCX", "asset_class": "etf"}
QQQ = {"symbol": "QQQ", "exchange": "XNAS", "asset_class": "etf"}


def strategy_file(workspace: Workspace, name: str) -> Path:
    return workspace.strategies_dir / f"{name}.toml"


class TestEditingAStrategy:
    def test_changes_its_parameters_and_keeps_the_comments(self, workspace: Workspace) -> None:
        before = strategy_file(workspace, "buy_and_hold").read_text()

        outcome = save_strategy(workspace, "buy_and_hold", QQQ, clock=NOW)

        (spec,) = load_config(workspace).strategies
        assert spec.parameters == QQQ
        after = strategy_file(workspace, "buy_and_hold").read_text()
        assert [line for line in after.splitlines() if line.startswith("#")] == [
            line for line in before.splitlines() if line.startswith("#")
        ]
        assert outcome.backup == (
            "config/.history/20261129T150000000000Z-strategies-buy_and_hold.toml"
        )

    def test_one_without_a_budget_is_checked_too(self, workspace: Workspace) -> None:
        # trend_rotation ships with a file but no budget, so the config does not load it.
        before = strategy_file(workspace, "trend_rotation").read_text()

        with pytest.raises(ConfigEditError, match="holdings"):
            save_strategy(
                workspace, "trend_rotation", {"holdings": 2, "instruments": [SPY]}, clock=NOW
            )

        assert strategy_file(workspace, "trend_rotation").read_text() == before

    def test_an_instrument_list_is_written_one_per_line(self, workspace: Workspace) -> None:
        save_strategy(
            workspace, "trend_rotation", {"holdings": 2, "instruments": [SPY, QQQ]}, clock=NOW
        )

        spec = read_strategy(workspace, "trend_rotation")
        assert spec.parameters["instruments"] == [SPY, QQQ]
        assert spec.parameters["momentum_sessions"] == 126  # untouched
        assert '    {symbol = "QQQ", exchange = "XNAS", asset_class = "etf"},' in (
            strategy_file(workspace, "trend_rotation").read_text()
        )

    def test_an_unknown_parameter_is_refused(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="speed"):
            save_strategy(workspace, "buy_and_hold", {"speed": 3}, clock=NOW)

    def test_an_exchange_tyche_does_not_know_is_refused(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="the check refuses it"):
            save_strategy(
                workspace,
                "buy_and_hold",
                {"symbol": "SPY", "exchange": "XXXX", "asset_class": "etf"},
                clock=NOW,
            )

    def test_a_strategy_that_does_not_exist(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="no strategy named"):
            save_strategy(workspace, "momentum", QQQ, clock=NOW)


class TestCreatingAStrategy:
    def test_from_a_plugin(self, workspace: Workspace) -> None:
        outcome = save_strategy(
            workspace,
            "rotation_two",
            {"holdings": 1, "instruments": [SPY, QQQ]},
            plugin="trend_rotation",
            clock=NOW,
        )

        assert outcome.path == "config/strategies/rotation_two.toml"
        assert outcome.backup is None
        spec = read_strategy(workspace, "rotation_two")
        assert spec.plugin == "trend_rotation"
        assert spec.parameters == {"holdings": 1, "instruments": [SPY, QQQ]}
        text = strategy_file(workspace, "rotation_two").read_text()
        assert text.startswith("# Strategy rotation_two: the trend_rotation plugin")
        # It does not run until it has a budget, so the configuration is unchanged.
        assert [s.strategy_id for s in load_config(workspace).strategies] == ["buy_and_hold"]

    def test_a_new_strategy_s_parameters_must_build(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="instruments"):
            save_strategy(workspace, "empty", {}, plugin="trend_rotation", clock=NOW)

        assert not strategy_file(workspace, "empty").exists()

    def test_refuses_an_unknown_plugin(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="no plugin named 'momentum'"):
            save_strategy(workspace, "fast", QQQ, plugin="momentum", clock=NOW)

    def test_refuses_a_name_already_taken(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="already exists"):
            save_strategy(workspace, "buy_and_hold", QQQ, plugin="buy_and_hold", clock=NOW)

    @pytest.mark.parametrize("name", ["Fast", "1x", "../x", "a b"])
    def test_refuses_a_name_that_cannot_be_a_file(self, workspace: Workspace, name: str) -> None:
        with pytest.raises(ConfigEditError, match="cannot name a strategy"):
            save_strategy(workspace, name, QQQ, plugin="buy_and_hold", clock=NOW)


class TestBudgets:
    def test_sets_which_strategies_run(self, workspace: Workspace) -> None:
        outcome = save_budgets(
            workspace,
            {"buy_and_hold": Decimal("0.5"), "trend_rotation": Decimal("0.3")},
            clock=NOW,
        )

        assert load_config(workspace).budgets == {
            "buy_and_hold": Decimal("0.5"),
            "trend_rotation": Decimal("0.3"),
        }
        assert outcome.path == "config/tyche.toml"
        assert outcome.backup == "config/.history/20261129T150000000000Z-config-tyche.toml"

    def test_a_strategy_left_out_stops_running_and_keeps_its_file(
        self, workspace: Workspace
    ) -> None:
        save_budgets(workspace, {"trend_rotation": Decimal("1")}, clock=NOW)

        assert list(load_config(workspace).budgets) == ["trend_rotation"]
        assert strategy_file(workspace, "buy_and_hold").is_file()

    def test_keeps_the_comments(self, workspace: Workspace) -> None:
        before = [
            line for line in workspace.tyche_config.read_text().splitlines() if line.startswith("#")
        ]

        save_budgets(workspace, {"buy_and_hold": Decimal("0.8")}, clock=NOW)

        after = workspace.tyche_config.read_text().splitlines()
        assert [line for line in after if line.startswith("#")] == before

    @pytest.mark.parametrize(
        ("budgets", "why"),
        [
            pytest.param(
                {"buy_and_hold": "0.7", "trend_rotation": "0.5"}, "more than 1", id="over 1"
            ),
            pytest.param({"buy_and_hold": "0"}, "above 0", id="zero"),
            pytest.param({}, "at least one", id="none"),
            pytest.param({"momentum": "0.5"}, "does not exist", id="no file"),
        ],
    )
    def test_refused_budgets_change_nothing(
        self, workspace: Workspace, budgets: dict[str, str], why: str
    ) -> None:
        before = workspace.tyche_config.read_text()

        with pytest.raises(ConfigEditError, match=why):
            save_budgets(workspace, {k: Decimal(v) for k, v in budgets.items()}, clock=NOW)

        assert workspace.tyche_config.read_text() == before


class TestStartingCash:
    def test_sets_it_and_never_the_holdout(self, workspace: Workspace) -> None:
        holdout = load_config(workspace).backtest.holdout_starts

        save_starting_cash(workspace, Decimal("1000"), clock=NOW)

        settings = load_config(workspace).backtest
        assert settings.starting_cash.amount == Decimal("1000")
        assert settings.holdout_starts == holdout

    def test_refuses_nothing_at_all(self, workspace: Workspace) -> None:
        with pytest.raises(ConfigEditError, match="positive"):
            save_starting_cash(workspace, Decimal("0"), clock=NOW)
