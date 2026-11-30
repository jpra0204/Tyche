"""Editing strategies from the console (ADR-0047, console E2)."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.test_app import TOKEN, client
from tests.runtime.test_kill_switch import running, save
from tyche.api import create_app
from tyche.api.plugins import describe
from tyche.config import Workspace, init_workspace, load_config, read_strategy
from tyche.strategies import PLUGINS

QQQ = {"symbol": "QQQ", "exchange": "XNAS", "asset_class": "etf"}
SPY = {"symbol": "SPY", "exchange": "ARCX", "asset_class": "etf"}


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    home = tmp_path / "home"
    home.mkdir()
    return init_workspace(home / "ws", user_home=home)


def editor(workspace: Workspace) -> TestClient:
    return client(create_app(workspace, TOKEN, environ={}))


class TestPlugins:
    def test_every_plugin_can_be_drawn(self) -> None:
        # A parameter type the form cannot draw raises here, not in the page.
        for plugin in PLUGINS.values():
            describe(plugin)

    def test_trend_rotation_s_parameters(self, workspace: Workspace) -> None:
        body = editor(workspace).get("/api/plugins").json()

        plugin = next(p for p in body["plugins"] if p["name"] == "trend_rotation")
        fields = {f["name"]: f for f in plugin["fields"]}
        assert fields["instruments"]["kind"] == "instruments"
        assert fields["instruments"]["required"] is True
        assert fields["instruments"]["min_items"] == 1
        assert fields["holdings"] == {
            "name": "holdings",
            "kind": "int",
            "default": 3,
            "required": False,
            "choices": [],
            "ge": "1",
            "gt": None,
            "lt": None,
            "min_items": None,
        }

    def test_decimals_and_choices(self, workspace: Workspace) -> None:
        plugins = {p["name"]: p for p in editor(workspace).get("/api/plugins").json()["plugins"]}

        entry = next(f for f in plugins["mean_reversion"]["fields"] if f["name"] == "entry_rsi")
        assert (entry["kind"], entry["default"], entry["gt"], entry["lt"]) == (
            "decimal",
            "10",
            "0",
            "100",
        )
        asset = next(f for f in plugins["buy_and_hold"]["fields"] if f["name"] == "asset_class")
        assert asset["kind"] == "choice"
        assert set(asset["choices"]) == {"etf", "stock"}

    def test_the_candidates(self, workspace: Workspace) -> None:
        candidates = editor(workspace).get("/api/plugins").json()["candidates"]

        assert {**SPY, "label": "SPY@ARCX"} in candidates


class TestEditing:
    def test_saves_the_parameters(self, workspace: Workspace) -> None:
        response = editor(workspace).put(
            "/api/config/strategies/buy_and_hold", json={"parameters": QQQ}
        )

        assert response.status_code == 200
        assert response.json()["backup"].startswith("config/.history/")
        (spec,) = load_config(workspace).strategies
        assert spec.parameters == QQQ

    def test_an_instrument_list(self, workspace: Workspace) -> None:
        response = editor(workspace).put(
            "/api/config/strategies/trend_rotation",
            json={"parameters": {"instruments": [SPY, QQQ], "holdings": 2}},
        )

        assert response.status_code == 200
        assert read_strategy(workspace, "trend_rotation").parameters["instruments"] == [SPY, QQQ]

    def test_a_value_the_plugin_refuses_is_not_saved(self, workspace: Workspace) -> None:
        response = editor(workspace).put(
            "/api/config/strategies/trend_rotation",
            json={"parameters": {"instruments": [SPY], "holdings": 5}},
        )

        assert response.status_code == 400
        assert "holdings" in response.json()["detail"]

    @pytest.mark.parametrize(
        "parameters",
        [
            pytest.param({"entry_rsi": 10.5}, id="a float"),
            pytest.param({"holdings": "2; rm"}, id="text that is not a value"),
            pytest.param({"Holdings": 2}, id="a key that is not a name"),
            pytest.param({"instruments": [{"symbol": "--all"}]}, id="a broken instrument"),
        ],
    )
    def test_refuses_what_the_form_cannot_hold(
        self, workspace: Workspace, parameters: dict[str, Any]
    ) -> None:
        response = editor(workspace).put(
            "/api/config/strategies/trend_rotation", json={"parameters": parameters}
        )

        assert response.status_code == 422

    def test_needs_the_paper_confirmation_once_paper_has_started(
        self, workspace: Workspace
    ) -> None:
        save(workspace, running())
        test_client = editor(workspace)

        refused = test_client.put("/api/config/strategies/buy_and_hold", json={"parameters": QQQ})
        confirmed = test_client.put(
            "/api/config/strategies/buy_and_hold",
            json={"parameters": QQQ, "paper_confirmed": True},
        )

        assert refused.status_code == 409
        assert confirmed.status_code == 200


class TestCreating:
    def test_from_a_plugin(self, workspace: Workspace) -> None:
        test_client = editor(workspace)

        response = test_client.post(
            "/api/config/strategies",
            json={
                "name": "rotation_two",
                "plugin": "trend_rotation",
                "parameters": {"instruments": [SPY, QQQ], "holdings": 1},
            },
        )

        assert response.status_code == 201
        strategies = {
            s["strategy_id"]: s for s in test_client.get("/api/config").json()["strategies"]
        }
        assert strategies["rotation_two"]["budget"] is None
        assert strategies["rotation_two"]["parameters"]["holdings"] == 1

    def test_an_unknown_plugin(self, workspace: Workspace) -> None:
        response = editor(workspace).post(
            "/api/config/strategies",
            json={"name": "fast", "plugin": "momentum", "parameters": QQQ},
        )

        assert response.status_code == 400
        assert "no plugin named" in response.json()["detail"]
