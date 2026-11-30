// The one place the console talks to Tyche's API. Every call carries the token.
import type {
  BacktestSummary,
  DataView,
  PaperView,
  ResearchView,
  WorkspaceConfigView,
  NewRiskProfileForm,
  RiskProfileForm,
  SaveView,
  PluginsView,
  StrategyForm,
  NewStrategyForm,
  BudgetsForm,
  StartingCashForm,
  StudyKind,
  StudySummary,
  RunRequest,
  RunView,
  StatusView,
} from "./types";

export const TOKEN_HEADER = "X-Tyche-Token";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export interface Api {
  getStatus(riskProfile: string): Promise<StatusView>;
  getData(): Promise<DataView>;
  getPaper(): Promise<PaperView>;
  getResearch(): Promise<ResearchView>;
  getConfig(): Promise<WorkspaceConfigView>;
  saveRiskProfile(name: string, form: RiskProfileForm): Promise<SaveView>;
  createRiskProfile(form: NewRiskProfileForm): Promise<SaveView>;
  getPlugins(): Promise<PluginsView>;
  saveStrategy(name: string, form: StrategyForm): Promise<SaveView>;
  createStrategy(form: NewStrategyForm): Promise<SaveView>;
  saveBudgets(form: BudgetsForm): Promise<SaveView>;
  saveStartingCash(form: StartingCashForm): Promise<SaveView>;
  listStudies(kind: StudyKind): Promise<StudySummary[]>;
  getStudyReport(kind: StudyKind, studyId: string): Promise<string>;
  listBacktests(): Promise<BacktestSummary[]>;
  getBacktestReport(runId: string): Promise<string>;
  startRun(request: RunRequest): Promise<RunView>;
  getCurrentRun(): Promise<RunView | null>;
}

// FastAPI answers a refused request with `detail`: a sentence, or for a form that does
// not validate, a list of {loc, msg}.
function describe(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item: { loc?: unknown[]; msg?: string }) => {
      const field = Array.isArray(item.loc) ? item.loc.slice(2).join(".") : "";
      return field ? `${field}: ${item.msg ?? "invalid"}` : (item.msg ?? "invalid");
    });
    if (messages.length > 0) return messages.join("; ");
  }
  return fallback;
}

export function createApi(token: string): Api {
  async function call(path: string, init: RequestInit = {}, accept = "application/json") {
    const response = await fetch(`/api${path}`, {
      ...init,
      headers: { [TOKEN_HEADER]: token, Accept: accept, ...init.headers },
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
      throw new ApiError(response.status, describe(body?.detail, response.statusText));
    }
    return response;
  }

  async function get<T>(path: string, query: Record<string, string> = {}): Promise<T> {
    const search = new URLSearchParams(query).toString();
    const response = await call(`${path}${search ? `?${search}` : ""}`);
    return (await response.json()) as T;
  }

  async function send<T>(method: "POST" | "PUT", path: string, body: unknown): Promise<T> {
    const response = await call(path, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return (await response.json()) as T;
  }

  return {
    getStatus: (riskProfile) => get<StatusView>("/status", { risk_profile: riskProfile }),
    getData: () => get<DataView>("/data"),
    getPaper: () => get<PaperView>("/paper"),
    listBacktests: () => get<BacktestSummary[]>("/backtests"),
    getBacktestReport: async (runId) => {
      const response = await call(`/backtests/${encodeURIComponent(runId)}/report`, {}, "text/html");
      return await response.text();
    },
    getResearch: () => get<ResearchView>("/research"),
    getConfig: () => get<WorkspaceConfigView>("/config"),
    saveRiskProfile: (name, form) =>
      send<SaveView>("PUT", `/config/risk/${encodeURIComponent(name)}`, form),
    createRiskProfile: (form) => send<SaveView>("POST", "/config/risk", form),
    getPlugins: () => get<PluginsView>("/plugins"),
    saveStrategy: (name, form) =>
      send<SaveView>("PUT", `/config/strategies/${encodeURIComponent(name)}`, form),
    createStrategy: (form) => send<SaveView>("POST", "/config/strategies", form),
    saveBudgets: (form) => send<SaveView>("PUT", "/config/budgets", form),
    saveStartingCash: (form) => send<SaveView>("PUT", "/config/starting-cash", form),
    listStudies: (kind) => get<StudySummary[]>(`/studies/${kind}`),
    getStudyReport: async (kind, studyId) => {
      const path = `/studies/${kind}/${encodeURIComponent(studyId)}/report`;
      const response = await call(path, {}, "text/html");
      return await response.text();
    },
    startRun: (request) => send<RunView>("POST", "/runs", request),
    getCurrentRun: () => get<RunView | null>("/runs/current"),
  };
}
