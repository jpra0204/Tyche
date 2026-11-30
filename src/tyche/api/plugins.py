"""What the strategy forms offer: each plugin's parameters, and the candidates (E2).

The form is drawn from each plugin's own parameter model, so a new plugin, or a new
parameter, appears in the page without a change here. A parameter of a type the form
cannot draw fails the API's tests, rather than being shown wrong.
"""

from decimal import Decimal
from enum import Enum
from typing import Any, Literal, get_args, get_origin

from pydantic.fields import FieldInfo

from tyche.api.models import CandidateView, ParameterFieldView, PluginsView, PluginView
from tyche.config import ConfigError, Workspace, load_config
from tyche.strategies import PLUGINS, InstrumentParameters
from tyche.strategies.registry import Plugin


class UnknownParameterTypeError(TypeError):
    """A plugin takes a parameter of a type the form cannot draw."""


def read_plugins(workspace: Workspace) -> PluginsView:
    """Every plugin with its parameters, and the market profile's candidates."""
    plugins = [describe(plugin) for _, plugin in sorted(PLUGINS.items())]
    try:
        profile = load_config(workspace).market_profile
    except ConfigError as error:
        return PluginsView(plugins=plugins, candidates=[], error=str(error))
    candidates = [
        CandidateView(
            symbol=i.symbol,
            exchange=i.exchange,
            asset_class=str(i.asset_class),
            label=str(i),
        )
        for i in profile.universe.instruments
    ]
    return PluginsView(plugins=plugins, candidates=candidates)


def describe(plugin: Plugin[Any]) -> PluginView:
    """``plugin``'s parameters, as the form draws them."""
    return PluginView(
        name=plugin.name,
        fields=[_field(name, info) for name, info in plugin.parameters.model_fields.items()],
    )


def _field(name: str, info: FieldInfo) -> ParameterFieldView:
    annotation = info.annotation
    choices: list[str] = []
    kind: Literal["int", "decimal", "text", "choice", "instruments"]
    if annotation is bool:
        raise UnknownParameterTypeError(f"{name}: a true/false parameter has no form yet")
    if annotation is int:
        kind = "int"
    elif annotation is Decimal:
        kind = "decimal"
    elif annotation is str:
        kind = "text"
    elif isinstance(annotation, type) and issubclass(annotation, Enum):
        kind = "choice"
        choices = [str(member.value) for member in annotation]
    elif get_origin(annotation) is tuple and get_args(annotation)[:1] == (InstrumentParameters,):
        kind = "instruments"
    else:
        raise UnknownParameterTypeError(f"{name}: {annotation!r} has no form yet")
    # pydantic keeps Field(ge=..., gt=..., lt=..., min_length=...) as small objects in
    # the metadata, each with the one attribute it is named after.
    bounds: dict[str, Any] = {}
    for rule in info.metadata:
        for attribute in ("ge", "gt", "lt"):
            if hasattr(rule, attribute):
                bounds[attribute] = str(getattr(rule, attribute))
        if hasattr(rule, "min_length"):
            bounds["min_items"] = rule.min_length
    required = info.is_required()
    default = None if required else _plain(info.default)
    return ParameterFieldView(
        name=name, kind=kind, default=default, required=required, choices=choices, **bounds
    )


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, Decimal):
        return str(value)
    return value
