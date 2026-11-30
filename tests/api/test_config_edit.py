"""Editing risk profiles from the console (ADR-0047, console E1)."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.test_app import TOKEN, client
from tests.api.test_runs import BACKTEST, console, finished
from tests.runtime.test_kill_switch import running, save
from tyche.api import create_app
from tyche.config import Workspace, init_workspace, load_config

FORM: dict[str, Any] = {
    "risk_per_trade": "0.005",
    "max_open_positions": 3,
    "max_position_size": "0.25",
    "daily_loss_limit": "0.02",
    "drawdown_kill": "0.10",
}


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    home = tmp_path / "home"
    home.mkdir()
    return init_workspace(home / "ws", user_home=home)


def editor(workspace: Workspace) -> TestClient:
    return client(create_app(workspace, TOKEN, environ={}))


class TestEditing:
    def test_saves_checks_and_keeps_the_old_file(self, workspace: Workspace) -> None:
        response = editor(workspace).put("/api/config/risk/default", json=FORM)

        assert response.status_code == 200
        body = response.json()
        assert body["path"] == "config/risk/default.toml"
        assert body["backup"].startswith("config/.history/")
        assert (workspace.root / body["backup"]).is_file()
        config = load_config(workspace)
        assert config.risk_profile.max_open_positions == 3
        assert body["config_hash"] == config.config_hash

    def test_needs_the_token(self, workspace: Workspace) -> None:
        response = client(create_app(workspace, TOKEN, environ={}), token=None).put(
            "/api/config/risk/default", json=FORM
        )

        assert response.status_code == 401

    def test_a_limit_above_its_guardrail_is_not_saved(self, workspace: Workspace) -> None:
        before = (workspace.risk_dir / "default.toml").read_text()

        response = editor(workspace).put(
            "/api/config/risk/default", json={**FORM, "max_open_positions": 50}
        )

        assert response.status_code == 400
        assert "the check refuses it" in response.json()["detail"]
        assert (workspace.risk_dir / "default.toml").read_text() == before

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param({"risk_per_trade": "1.5"}, id="a fraction above 1"),
            pytest.param({"risk_per_trade": "1%"}, id="a percent sign"),
            pytest.param({"drawdown_kill": "-0.1"}, id="a negative fraction"),
            pytest.param({"max_open_positions": 0}, id="no positions"),
            pytest.param({"max_total_capital": "1000"}, id="a guardrail"),
            pytest.param({"holdout_starts": "2030-01-01"}, id="the holdout"),
        ],
    )
    def test_refuses_what_the_form_cannot_hold(
        self, workspace: Workspace, change: dict[str, Any]
    ) -> None:
        response = editor(workspace).put("/api/config/risk/default", json={**FORM, **change})

        assert response.status_code == 422

    def test_a_profile_that_does_not_exist(self, workspace: Workspace) -> None:
        response = editor(workspace).put("/api/config/risk/stage-9", json=FORM)

        assert response.status_code == 400
        assert "no risk profile named" in response.json()["detail"]

    def test_the_guardrails_have_no_route(self, workspace: Workspace) -> None:
        response = editor(workspace).put("/api/config/guardrails", json=FORM)

        assert response.status_code in (404, 405)


class TestCreating:
    def test_from_a_copy(self, workspace: Workspace) -> None:
        test_client = editor(workspace)

        response = test_client.post(
            "/api/config/risk", json={**FORM, "name": "careful", "copy_from": "default"}
        )

        assert response.status_code == 201
        assert response.json()["backup"] is None
        profiles = test_client.get("/api/config").json()["profiles"]
        assert [p["name"] for p in profiles] == ["careful", "default"]
        assert profiles[0]["profile"]["max_open_positions"] == 3

    @pytest.mark.parametrize("name", ["Careful", "a b", "../x", "-x"])
    def test_refuses_a_name_that_cannot_be_a_file(self, workspace: Workspace, name: str) -> None:
        response = editor(workspace).post(
            "/api/config/risk", json={**FORM, "name": name, "copy_from": "default"}
        )

        assert response.status_code == 422


class TestOneThingAtATime:
    def test_no_save_while_a_command_runs(self, workspace: Workspace, tmp_path: Path) -> None:
        gate = tmp_path / "gate"
        test_client = client(console(workspace, environ={"GATE": str(gate)}))
        test_client.post("/api/runs", json=BACKTEST)

        response = test_client.put("/api/config/risk/default", json=FORM)

        assert response.status_code == 409
        assert "still running" in response.json()["detail"]
        gate.touch()
        finished(test_client)
        assert test_client.put("/api/config/risk/default", json=FORM).status_code == 200


class TestPaper:
    def test_once_paper_trading_has_started_a_save_needs_a_confirmation(
        self, workspace: Workspace
    ) -> None:
        save(workspace, running())
        test_client = editor(workspace)

        assert test_client.get("/api/config").json()["paper_started"] is True
        refused = test_client.put("/api/config/risk/default", json=FORM)
        assert refused.status_code == 409
        assert "next paper run" in refused.json()["detail"]

        confirmed = test_client.put(
            "/api/config/risk/default", json={**FORM, "paper_confirmed": True}
        )
        assert confirmed.status_code == 200

    def test_before_paper_trading_no_confirmation_is_needed(self, workspace: Workspace) -> None:
        assert editor(workspace).get("/api/config").json()["paper_started"] is False
