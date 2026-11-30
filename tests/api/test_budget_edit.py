"""Editing budgets and the backtests' starting cash from the console (ADR-0047, E3)."""

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.test_app import TOKEN, client
from tests.runtime.test_kill_switch import running, save
from tyche.api import create_app
from tyche.config import Workspace, init_workspace, load_config


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    home = tmp_path / "home"
    home.mkdir()
    return init_workspace(home / "ws", user_home=home)


def editor(workspace: Workspace) -> TestClient:
    return client(create_app(workspace, TOKEN, environ={}))


class TestBudgets:
    def test_sets_which_strategies_run(self, workspace: Workspace) -> None:
        response = editor(workspace).put(
            "/api/config/budgets",
            json={"budgets": {"buy_and_hold": "0.6", "trend_rotation": "0.4"}},
        )

        assert response.status_code == 200
        assert load_config(workspace).budgets == {
            "buy_and_hold": Decimal("0.6"),
            "trend_rotation": Decimal("0.4"),
        }

    def test_budgets_above_1_in_total_are_not_saved(self, workspace: Workspace) -> None:
        response = editor(workspace).put(
            "/api/config/budgets",
            json={"budgets": {"buy_and_hold": "0.6", "trend_rotation": "0.6"}},
        )

        assert response.status_code == 400
        assert "more than 1" in response.json()["detail"]

    @pytest.mark.parametrize(
        "budgets",
        [
            pytest.param({"buy_and_hold": "0"}, id="zero"),
            pytest.param({"buy_and_hold": "1.5"}, id="above 1"),
            pytest.param({"buy_and_hold": "50%"}, id="a percent"),
            pytest.param({"--all": "0.5"}, id="an id that is an option"),
        ],
    )
    def test_refuses_what_the_form_cannot_hold(
        self, workspace: Workspace, budgets: dict[str, Any]
    ) -> None:
        response = editor(workspace).put("/api/config/budgets", json={"budgets": budgets})

        assert response.status_code == 422

    def test_need_the_paper_confirmation_once_paper_has_started(self, workspace: Workspace) -> None:
        save(workspace, running())
        body = {"budgets": {"buy_and_hold": "0.9"}}

        assert editor(workspace).put("/api/config/budgets", json=body).status_code == 409
        confirmed = editor(workspace).put(
            "/api/config/budgets", json={**body, "paper_confirmed": True}
        )
        assert confirmed.status_code == 200


class TestStartingCash:
    def test_sets_it_and_shows_it(self, workspace: Workspace) -> None:
        test_client = editor(workspace)
        holdout = load_config(workspace).backtest.holdout_starts

        response = test_client.put("/api/config/starting-cash", json={"amount": "1000"})

        assert response.status_code == 200
        market = test_client.get("/api/config").json()["market"]
        assert (market["starting_cash_amount"], market["currency"]) == ("1000", "USD")
        assert load_config(workspace).backtest.holdout_starts == holdout

    def test_needs_no_paper_confirmation(self, workspace: Workspace) -> None:
        # It only changes where backtests start; the paper account is IBKR's.
        save(workspace, running())

        response = editor(workspace).put("/api/config/starting-cash", json={"amount": "5000"})

        assert response.status_code == 200

    @pytest.mark.parametrize("amount", ["-5", "1e4", "ten", "1000.555"])
    def test_refuses_what_is_not_an_amount(self, workspace: Workspace, amount: str) -> None:
        response = editor(workspace).put("/api/config/starting-cash", json={"amount": amount})

        assert response.status_code == 422

    def test_the_holdout_has_no_route(self, workspace: Workspace) -> None:
        response = editor(workspace).put(
            "/api/config/starting-cash", json={"amount": "1000", "holdout_starts": "2030-01-01"}
        )

        assert response.status_code == 422
