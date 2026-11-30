"""Saving a risk profile from the console: changed, checked, backed up (ADR-0047)."""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from tests.config.test_risk_config import add_risk_table
from tyche.config import Workspace, init_workspace, load_config
from tyche.core.sim import SimClock
from tyche.runtime.config_edit import ConfigEditError, RiskProfileValues, save_risk_profile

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
