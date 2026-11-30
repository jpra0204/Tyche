"""The console's server: the API under ``/api``, the built React app everywhere else.

``create_app`` builds it for one workspace and one launch's token; ``serve`` runs it
with uvicorn on ``127.0.0.1``. Routes are thin: each reads through ``tyche.runtime`` or
``tyche.config`` and answers with a model from ``tyche.api.models``.
"""

from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import uvicorn
from fastapi import APIRouter, Body, Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import FileResponse, HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from tyche import __version__
from tyche.adapters.clocks import SystemClock
from tyche.api.backtests import RecordNotFoundError, list_backtests, report_html
from tyche.api.data import read_data
from tyche.api.models import (
    BacktestSummary,
    BudgetsForm,
    DataView,
    NewRiskProfileForm,
    NewStrategyForm,
    PaperView,
    PluginsView,
    ProfileName,
    ResearchView,
    RiskProfileForm,
    RunId,
    RunRequest,
    RunView,
    SaveView,
    StartingCashForm,
    StatusView,
    StrategyForm,
    StudyKind,
    StudySummary,
    WorkspaceConfigView,
)
from tyche.api.paper import read_paper
from tyche.api.plugins import read_plugins
from tyche.api.runs import TYCHE, RunBusyError, Runner, RunStartError
from tyche.api.security import LOCAL_HOSTS, TOKEN_HEADER, same_token
from tyche.api.status import read_status
from tyche.api.studies import StudyNotFoundError, list_studies, read_research, study_report
from tyche.api.workspace_config import read_workspace_config
from tyche.config import Workspace
from tyche.core.ports import Clock
from tyche.core.risk import DEFAULT_RISK_PROFILE
from tyche.runtime.config_edit import (
    ConfigEditError,
    ParameterValue,
    RiskProfileValues,
    SaveOutcome,
    paper_started,
    save_budgets,
    save_risk_profile,
    save_starting_cash,
    save_strategy,
)

HOST = "127.0.0.1"
"""The only address the console listens on (ADR-0046)."""

DEFAULT_PORT = 8765


def default_app_dir() -> Path:
    """Where ``make ui`` puts the built app: ``ui/dist`` in this checkout."""
    return Path(__file__).resolve().parents[3] / "ui" / "dist"


def create_app(
    workspace: Workspace,
    token: str,
    *,
    environ: Mapping[str, str],
    app_dir: Path | None = None,
    clock: Clock | None = None,
    program: Sequence[str] = TYCHE,
) -> FastAPI:
    """The console for ``workspace``, locked with ``token``.

    Args:
        workspace: The workspace every route reads.
        token: This launch's token; every ``/api`` call must carry it in ``X-Tyche-Token``.
        environ: The process environment, for secrets set there (whether, never what).
        app_dir: The built React app to serve, or ``None`` to serve the API alone.
        clock: When runs start and end. Defaults to the system clock.
        program: The ``tyche`` a run starts; tests pass a stand-in.
    """
    clock = clock or SystemClock()
    runner = Runner(workspace, environ, clock, program)

    def require_token(
        given: Annotated[str | None, Header(alias=TOKEN_HEADER)] = None,
    ) -> None:
        if not same_token(given, token):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or wrong console token")

    app = FastAPI(
        title="Tyche console",
        version=__version__,
        docs_url=None,
        redoc_url=None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(LOCAL_HOSTS))
    app.state.runner = runner  # for tests, to wait for a run to end

    api = APIRouter(prefix="/api", dependencies=[Depends(require_token)])

    @api.get("/status", operation_id="getStatus")
    def get_status(
        risk_profile: Annotated[str, Query()] = DEFAULT_RISK_PROFILE,
    ) -> StatusView:
        """The workspace, its config, which secrets are set, what stops trading, and the
        account as the latest checkpoint saved it."""
        return read_status(workspace, risk_profile, environ)

    @api.get("/data", operation_id="getData")
    def get_data() -> DataView:
        """What ``tyche data fetch`` can fetch: the exchanges, and what ``--all`` fetches."""
        return read_data(workspace)

    @api.get("/paper", operation_id="getPaper")
    def get_paper() -> PaperView:
        """The last paper cycle's reconciliations, and the latest alerts from the logs."""
        return read_paper(workspace)

    @api.get("/backtests", operation_id="listBacktests")
    def get_backtests() -> list[BacktestSummary]:
        """Every recorded backtest in the workspace, newest first."""
        return list_backtests(workspace)

    @api.get(
        "/backtests/{run_id}/report",
        operation_id="getBacktestReport",
        response_class=HTMLResponse,
    )
    def get_backtest_report(run_id: RunId) -> HTMLResponse:
        """A backtest's ``report.html``, for the page to show in a sandboxed frame."""
        try:
            html = report_html(workspace, run_id)
        except RecordNotFoundError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
        # Opened by itself, it could run nothing: reports have no script, and this says so.
        return HTMLResponse(html, headers={"Content-Security-Policy": "sandbox"})

    @api.get("/config", operation_id="getConfig")
    def get_config() -> WorkspaceConfigView:
        """The workspace's configuration, read-only: the check, every risk profile, the
        guardrails, strategies, sweeps, market profile, and each loaded file."""
        return read_workspace_config(workspace)

    def may_save(paper_confirmed: bool, *, paper: bool = True) -> None:
        """A save waits for any run and, when ``paper`` (the change is one the paper run
        trades with), asks first once paper trading has started."""
        current = runner.current()
        if current is not None and current.state == "running":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"run {current.number} ({' '.join(current.argv)}) is still running; "
                "save when it ends",
            )
        if paper and not paper_confirmed and paper_started(workspace):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "paper trading has started: the next paper run trades with this change; "
                "confirm to save it",
            )

    def saved(save: Callable[[], SaveOutcome]) -> SaveView:
        try:
            outcome = save()
        except ConfigEditError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
        return SaveView(path=outcome.path, backup=outcome.backup, config_hash=outcome.config_hash)

    @api.put("/config/risk/{name}", operation_id="saveRiskProfile")
    def save_profile(name: ProfileName, form: RiskProfileForm) -> SaveView:
        """Change a risk profile's limits: checked first, the old file kept (ADR-0047)."""
        may_save(form.paper_confirmed)
        return saved(lambda: save_risk_profile(workspace, name, _profile_values(form), clock=clock))

    @api.post("/config/risk", operation_id="createRiskProfile", status_code=201)
    def create_profile(form: NewRiskProfileForm) -> SaveView:
        """Create a risk profile from a copy of another, with these limits (ADR-0047)."""
        may_save(form.paper_confirmed)
        return saved(
            lambda: save_risk_profile(
                workspace,
                form.name,
                _profile_values(form),
                copy_from=form.copy_from,
                clock=clock,
            )
        )

    @api.get("/plugins", operation_id="getPlugins")
    def get_plugins() -> PluginsView:
        """Each strategy plugin's parameters, and the market profile's candidates."""
        return read_plugins(workspace)

    @api.put("/config/strategies/{name}", operation_id="saveStrategy")
    def save_strategy_parameters(name: ProfileName, form: StrategyForm) -> SaveView:
        """Change a strategy's parameters: checked first, the old file kept (ADR-0047)."""
        may_save(form.paper_confirmed)
        return saved(lambda: save_strategy(workspace, name, _parameters(form), clock=clock))

    @api.post("/config/strategies", operation_id="createStrategy", status_code=201)
    def create_strategy(form: NewStrategyForm) -> SaveView:
        """Create a strategy from a plugin, with these parameters (ADR-0047)."""
        may_save(form.paper_confirmed)
        return saved(
            lambda: save_strategy(
                workspace, form.name, _parameters(form), plugin=form.plugin, clock=clock
            )
        )

    @api.put("/config/budgets", operation_id="saveBudgets")
    def save_strategy_budgets(form: BudgetsForm) -> SaveView:
        """Set which strategies run and each one's budget (ADR-0047)."""
        may_save(form.paper_confirmed)
        budgets = {key: Decimal(value) for key, value in form.budgets.items()}
        return saved(lambda: save_budgets(workspace, budgets, clock=clock))

    @api.put("/config/starting-cash", operation_id="saveStartingCash")
    def save_backtest_cash(form: StartingCashForm) -> SaveView:
        """Set the backtests' starting cash; never the holdout (ADR-0047)."""
        may_save(False, paper=False)
        amount = Decimal(form.amount)
        return saved(lambda: save_starting_cash(workspace, amount, clock=clock))

    @api.get("/research", operation_id="getResearch")
    def get_research() -> ResearchView:
        """What the Research page's forms offer: the sweeps, and the capital defaults."""
        return read_research(workspace)

    @api.get("/studies/{kind}", operation_id="listStudies")
    def get_studies(kind: StudyKind) -> list[StudySummary]:
        """Every recorded walk-forward, sweep, capital analysis or profile comparison."""
        return list_studies(workspace, kind)

    @api.get(
        "/studies/{kind}/{study_id}/report",
        operation_id="getStudyReport",
        response_class=HTMLResponse,
    )
    def get_study_report(kind: StudyKind, study_id: RunId) -> HTMLResponse:
        """A study's ``report.html``, for the page to show in a sandboxed frame."""
        try:
            html = study_report(workspace, kind, study_id)
        except StudyNotFoundError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
        return HTMLResponse(html, headers={"Content-Security-Policy": "sandbox"})

    @api.post("/runs", operation_id="startRun", status_code=status.HTTP_201_CREATED)
    def start_run(request: Annotated[RunRequest, Body()]) -> RunView:
        """Start a ``tyche`` command; refused while another is running."""
        try:
            return runner.start(request)
        except RunBusyError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
        except RunStartError as error:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, str(error)) from error

    @api.get("/runs/current", operation_id="getCurrentRun")
    def get_current_run() -> RunView | None:
        """The run going now, or the last one since the console started, with its output."""
        return runner.current()

    app.include_router(api)

    if app_dir is not None:
        root = app_dir.resolve()
        index = root / "index.html"

        @app.get("/{path:path}", include_in_schema=False)
        def page(path: str) -> FileResponse:
            """A built file if it exists, else the app's page: its router takes over."""
            if path.startswith("api/"):
                raise HTTPException(status.HTTP_404_NOT_FOUND)
            target = (root / path).resolve()
            if path and target.is_file() and target.is_relative_to(root):
                return FileResponse(target)
            return FileResponse(index)

    return app


def _profile_values(form: RiskProfileForm) -> RiskProfileValues:
    return RiskProfileValues(
        risk_per_trade=Decimal(form.risk_per_trade),
        max_open_positions=form.max_open_positions,
        max_position_size=Decimal(form.max_position_size),
        daily_loss_limit=Decimal(form.daily_loss_limit),
        drawdown_kill=Decimal(form.drawdown_kill),
    )


def _parameters(form: StrategyForm) -> dict[str, ParameterValue]:
    """The form's parameters as the file writes them: instruments as plain tables."""
    return {
        key: [item.model_dump() for item in value] if isinstance(value, list) else value
        for key, value in form.parameters.items()
    }


def serve(app: FastAPI, port: int = DEFAULT_PORT) -> None:
    """Run ``app`` on ``127.0.0.1:port`` until interrupted."""
    uvicorn.run(app, host=HOST, port=port, log_level="warning")
