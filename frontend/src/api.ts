// Typed client for the trading service API. Changes need a signed-in session or the
// server's API token; both are kept in this browser's localStorage, never in the code.

import type {
  Account, Backtest, BacktestListItem, Breadth, Headline, History, MacroSeries, MarketSnapshot, Change, CheckResult, CodeLibrary, CodeStrategyDetail, CodeStrategySummary, EquityRow, EvaluationItem, PeriodReturns, RiskOverview, EvaluationRequest, Execution, Preset, StrategyParams,
  AppSettings, BrokerStatus, Broker, DayResult, SettingsResponse,
  Health, Instrument, Order, PortfolioSummary, Position, Provider, ResearchDetail, ResearchSet, RiskEvent, RiskLimits, RiskReport, RunLog, Strategy, Target, TradingRecord, TrainingRun,
  AlertStatus, LuckCheck, StopResult, OutlookSnapshot, BasketDetail, BasketSummary, LongShortReport, ValuationDetail, ValuationList, Journal, JournalTrade, TradePlan, TradePlanInput, TradeRules,
} from "./types";

const TOKEN_KEY = "trading-desk-token";
const SESSION_KEY = "qmind-session";

export function getSession(): string {
  try {
    return localStorage.getItem(SESSION_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setSession(token: string): void {
  try {
    if (token) localStorage.setItem(SESSION_KEY, token);
    else localStorage.removeItem(SESSION_KEY);
  } catch {
    /* storage unavailable: signed in for this page only */
  }
}

export function getToken(): string {
  try {
    return localStorage.getItem(TOKEN_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setToken(token: string): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable: the token lasts for this page only */
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public line: number | null = null,
    public logs = "") {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const token = getSession() || getToken();  // a signed-in session first, else the API token
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(path, { ...init, headers: { ...headers, ...(init.headers as object) } });
  if (!response.ok) {
    let message = response.statusText;
    let line: number | null = null;
    let logs = "";
    try {
      const body = await response.json();
      const detail = body.detail;
      if (typeof detail === "string") message = detail;
      else if (detail && typeof detail.message === "string") {
        // Strategy code errors: {message, line, logs}
        message = detail.message;
        line = detail.line ?? null;
        logs = detail.logs ?? "";
      } else if (Array.isArray(detail)) message = detail.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join("; ");
      else message = JSON.stringify(detail);
    } catch {
      /* keep the status text */
    }
    throw new ApiError(response.status, message, line, logs);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

const post = <T>(path: string, body: unknown) => request<T>(path, { method: "POST", body: JSON.stringify(body) });
const put = <T>(path: string, body: unknown) => request<T>(path, { method: "PUT", body: JSON.stringify(body) });
const p = (id: string) => `/api/portfolios/${encodeURIComponent(id)}`;

export const api = {
  health: () => request<Health>("/health"),
  runs: () => request<RunLog[]>("/api/runs?limit=100"),
  tradingRecord: () => request<TradingRecord>("/api/trading-record"),
  portfolios: () => request<PortfolioSummary[]>("/api/portfolios"),
  luckCheck: () => request<LuckCheck | null>("/api/luck-check"),
  portfolio: (id: string) => request<PortfolioSummary>(p(id)),
  equity: (id: string) => request<EquityRow[]>(`${p(id)}/equity`),
  positions: (id: string) => request<Position[]>(`${p(id)}/positions`),
  targets: (id: string) => request<Target[]>(`${p(id)}/targets`),
  orders: (id: string) => request<Order[]>(`${p(id)}/orders?limit=200`),
  riskEvents: (id: string) => request<RiskEvent[]>(`${p(id)}/risk-events?limit=200`),
  changes: (id: string) => request<Change[]>(`${p(id)}/changes`),
  risk: (id: string) => request<RiskReport>(`${p(id)}/risk`),
  createPortfolio: (body: {
    portfolio_id: string; strategy: string; initial_cash: number; fee_rate: number; slippage: number;
    tickers: string[]; risk: RiskLimits; execution: Execution; strategy_params: StrategyParams; broker: Broker;
    name?: string;
  }) => post<PortfolioSummary>("/api/portfolios", body),
  settings: () => request<SettingsResponse>("/api/settings"),
  saveSettings: (body: AppSettings) => put<SettingsResponse>("/api/settings", body),
  runDaily: () => post<DayResult[]>("/api/run-daily", {}),
  broker: () => request<BrokerStatus>("/api/broker"),
  alerts: () => request<AlertStatus>("/api/alerts"),
  testAlert: () => post<Record<string, string>>("/api/alerts/test", {}),
  updateRisk: (id: string, risk: RiskLimits, reason: string) => put<PortfolioSummary>(`${p(id)}/risk`, { risk, reason }),
  rename: (id: string, name: string) => put<PortfolioSummary>(`${p(id)}/name`, { name }),
  setActive: (id: string, active: boolean, reason: string) => post<PortfolioSummary>(`${p(id)}/active`, { active, reason }),
  killSwitch: (id: string, engaged: boolean, reason: string) =>
    post<PortfolioSummary>(`${p(id)}/kill-switch`, { engaged, reason }),
  stopAll: (reason: string) => post<StopResult>("/api/kill-switch", { reason }),
  strategies: () => request<Strategy[]>("/api/strategies"),
  riskOverview: () => request<RiskOverview>("/api/risk"),
  valuation: () => request<ValuationList>("/api/valuation"),
  valuationBacktest: () => request<LongShortReport>("/api/valuation/backtest"),
  baskets: () => request<BasketSummary[]>("/api/baskets"),
  basket: (id: number) => request<BasketDetail>(`/api/baskets/${id}`),
  valuationDetail: (ticker: string) => request<ValuationDetail>(`/api/valuation/${encodeURIComponent(ticker)}`),
  tradeRules: () => request<TradeRules>("/api/trade-rules"),
  saveTradeRules: (rules: TradeRules) => put<TradeRules>("/api/trade-rules", rules),
  planTrade: (input: TradePlanInput) => post<TradePlan>("/api/trades/plan", input),
  journal: () => request<Journal>("/api/trades"),
  recordTrade: (input: TradePlanInput & { reason: string }) => post<JournalTrade>("/api/trades", input),
  closeTrade: (id: number, exitPrice: number, fees: number, notes: string) =>
    post<JournalTrade>(`/api/trades/${id}/close`, { exit_price: exitPrice, fees, notes: notes || null }),
  deleteTrade: (id: number) => request<void>(`/api/trades/${id}`, { method: "DELETE" }),
  periodReturns: (symbols: string[] = []) =>
    request<Record<string, PeriodReturns>>(`/api/market/performance?symbols=${encodeURIComponent(symbols.join(","))}`),
  strategyCode: (name: string, params: StrategyParams = {}) =>
    request<{ name: string; params: StrategyParams; code: string }>(
      `/api/strategies/${encodeURIComponent(name)}/code?params=${encodeURIComponent(JSON.stringify(params))}`),
  presets: () => request<Preset[]>("/api/presets"),
  savePreset: (name: string, body: { strategy: string; params: StrategyParams; description: string }) =>
    put<Preset>(`/api/presets/${encodeURIComponent(name)}`, body),
  deletePreset: (name: string) => request<void>(`/api/presets/${encodeURIComponent(name)}`, { method: "DELETE" }),
  universe: () => request<Instrument[]>("/api/universe"),
  providers: () => request<Provider[]>("/api/providers"),
  codeStrategies: () => request<CodeStrategySummary[]>("/api/code-strategies"),
  codeStrategy: (name: string, version?: number) =>
    request<CodeStrategyDetail>(`/api/code-strategies/${encodeURIComponent(name)}${version ? `?version=${version}` : ""}`),
  codeLibrary: () => request<CodeLibrary>("/api/code-strategies/library"),
  archiveCodeStrategy: (name: string, archived: boolean) =>
    put<CodeStrategyDetail>(`/api/code-strategies/${encodeURIComponent(name)}/archived`, { archived }),
  deleteCodeStrategy: (name: string) =>
    request<void>(`/api/code-strategies/${encodeURIComponent(name)}`, { method: "DELETE" }),
  login: (username: string, password: string) =>
    post<{ token: string; user: Account }>("/api/auth/login", { username, password }),
  logout: () => post<void>("/api/auth/logout", {}),
  me: () => request<Account>("/api/auth/me"),
  updateMe: (body: { display_name: string; timezone: string }) => put<Account>("/api/auth/me", body),
  changePassword: (current: string, next: string) => put<void>("/api/auth/password", { current, new: next }),
  users: () => request<Account[]>("/api/users"),
  addUser: (body: { username: string; display_name: string; password: string; role: Account["role"]; timezone: string }) =>
    post<Account>("/api/users", body),
  removeUser: (username: string) => request<void>(`/api/users/${encodeURIComponent(username)}`, { method: "DELETE" }),
  saveCodeStrategy: (body: { name: string; description: string; code: string; tickers: string[]; note: string }) =>
    post<CodeStrategyDetail>("/api/code-strategies", body),
  checkCode: (code: string, tickers: string[], days = 5) =>
    post<CheckResult>("/api/code-strategies/check", { code, tickers, days }),
  backtests: () => request<BacktestListItem[]>("/api/backtests"),
  backtest: (id: number) => request<Backtest>(`/api/backtests/${id}`),
  runBacktest: (body: {
    name: string; start: string; end: string; strategy: string; initial_cash: number; fee_rate: number;
    slippage: number; tickers: string[]; risk: RiskLimits; execution: Execution; strategy_params?: StrategyParams;
  }) => post<Backtest>("/api/backtests", body),
  evaluations: () => request<EvaluationItem[]>("/api/evaluations"),
  evaluation: (id: number) => request<EvaluationItem>(`/api/evaluations/${id}`),
  runEvaluation: (body: EvaluationRequest) => post<EvaluationItem>("/api/evaluations", body),
  rerunEvaluation: (id: number) => post<EvaluationItem>(`/api/evaluations/${id}/rerun`, {}),
  marketSnapshot: () => request<MarketSnapshot>("/api/market/snapshot"),
  intraday: () => request<Record<string, { time: string; value: number }[]>>("/api/market/intraday"),
  history: (symbol: string, range: string) =>
    request<History>(`/api/market/history/${encodeURIComponent(symbol)}?range=${range}`),
  breadth: () => request<Breadth>("/api/market/breadth"),
  macro: () => request<MacroSeries[]>("/api/alt/macro"),
  outlooks: () => request<OutlookSnapshot>("/api/alt/outlooks"),
  news: (symbol: string) => request<Headline[]>(`/api/alt/news?symbol=${encodeURIComponent(symbol)}`),
  researchSets: () => request<ResearchSet[]>("/api/research"),
  research: (s: ResearchSet) => request<ResearchDetail>(`/api/research/${s.dataset}/${s.cost_profile}/${s.split}`),
  training: () => request<TrainingRun[]>("/api/research/training"),
};
