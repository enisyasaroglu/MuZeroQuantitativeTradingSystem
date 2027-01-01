// Shapes returned by the FastAPI backend (src/service/api.py).

export interface RiskLimits {
  max_weight: number;
  max_gross_exposure: number;
  max_drawdown: number;
  max_daily_loss: number;
  min_trade_value: number;
  class_limits: Record<string, number>;
  target_volatility: number | null;
  stop_loss: number | null;
  stop_cooldown_days: number;
  rebalance_band: number;
  rebalance_frequency?: RebalanceFrequency;  // missing before the option existed: daily
}

export type RebalanceFrequency = "daily" | "weekly" | "monthly";

export interface PortfolioConfig {
  strategy: string;
  initial_cash: number;
  fee_rate: number;
  slippage: number;
  tickers: string[];
  risk: RiskLimits;
  execution: Execution;
  strategy_params?: StrategyParams;  // missing on portfolios created before strategies had settings
  broker?: Broker;                   // missing on portfolios created before brokers could be chosen
  name?: string;                     // missing on portfolios created before they had names
}

/** Where a portfolio's orders go: the service's simulator or Alpaca's paper account. */
export type Broker = "simulated" | "alpaca_paper";

/** The Settings page: automatic trading, and what a new portfolio starts with. */
export interface AppSettings {
  auto_trading: boolean;
  check_minutes: number;
  initial_cash: number;
  fee_rate: number;
  slippage: number;
  execution: Execution;
  risk: RiskLimits;
}

export interface DayResult { portfolio_id: string; date: string | null; status: string; message: string }

export interface SettingsResponse {
  settings: AppSettings;
  auto_trader_available: boolean;  // false when the server was not started with `serve`
  auto_trader: { running: boolean; last_check: string | null; last_results: DayResult[]; last_error: string | null } | null;
}

export interface AlertRecord {
  id: number;
  sent_at: string;
  level: "urgent" | "summary" | "test";
  key: string | null;
  subject: string;
  message: string;
  delivered: Record<string, string>;  // channel -> "sent" or the error
}

export interface AlertStatus {
  channels: { telegram: boolean; email: boolean };
  recent: AlertRecord[];
}

export interface BrokerStatus {
  configured: boolean;
  portfolio: string | null;  // the portfolio linked to the paper account
  account: { cash: number; equity: number; status: string; trading_blocked: boolean; currency: string } | null;
  error: string | null;
  order_window_open: boolean;
  keys: string[];  // the environment variables that hold the keys
}

/** A built-in strategy's settings, e.g. {k: 3, window: 126}. */
export type StrategyParams = Record<string, number>;

export interface ParamSpec {
  name: string;
  label: string;
  default: number;
  min: number;
  max: number;
  integer: boolean;
  help?: string;    // what the setting does and what changing it tends to do
  source?: string;  // where the default comes from
  switch?: boolean; // an on/off setting (1 on, 0 off), shown as a toggle
}

/** A strategy's idea, trade-offs and sources, for the library. */
export interface StrategyAbout {
  principle: string;
  strengths: string[];
  weaknesses: string[];
  suits: string;
  in_practice: string;
  references: string[];
}

/** A saved, named configuration of a built-in strategy. */
export interface Preset {
  name: string;
  strategy: string;
  params: StrategyParams;
  description: string;
  updated_at: string;
}

/** When an order decided after a day's close is filled: the next session's close, or that same close. */
export type Execution = "next_close" | "same_close";

export interface Performance {
  total_return?: number;
  cagr?: number;
  volatility?: number;
  sharpe?: number;
  sortino?: number;
  max_drawdown?: number;
  calmar?: number;
  win_rate?: number;
}

/** Whether luck alone could explain the best of all portfolios tried (Hansen's SPA test). */
export interface LuckCheck {
  tested: number;
  start: string;
  end: string;
  best: string;
  best_sharpe: number;
  benchmark_sharpe: number;
  p_value: number;
}

export interface PortfolioSummary extends Performance {
  portfolio_id: string;
  name: string;   // the name shown; the id when none was given
  scope: string;  // what it trades, e.g. "US stocks, gold · 2 ETFs"
  strategy: string;
  active: boolean;
  kill_switch: boolean;
  kill_reason: string | null;
  initial_cash: number;
  config: PortfolioConfig;
  days: number;
  live_days: number;
  live_since: string | null;
  last_date: string | null;
  equity: number;
  cash: number;
  drawdown: number;
  returns?: Record<PeriodKey, number | null>;  // null: the portfolio is younger than the period
  period_stats?: Record<PeriodKey, { pnl: number; sharpe: number | null; max_drawdown: number } | null>;
}

export interface EquityRow {
  date: string;
  cash: number;
  equity: number;
  peak_equity: number;
  drawdown: number;
  source: "live" | "backfill" | "backtest";
}

export interface Position {
  symbol: string;
  quantity: number;
  price: number;
  value: number;
}

export interface Target {
  symbol: string;
  strategy_weight: number;
  approved_weight: number | null;
}

export interface Order {
  order_id: string;
  date: string;
  symbol: string;
  side: "buy" | "sell";
  quantity: number;
  status: "pending" | "filled" | "partial" | "cancelled";
  price: number | null;
  commission: number | null;
  slippage_cost: number | null;
}

export interface RiskEvent {
  id: number;
  date: string;
  rule: string;
  symbol: string | null;
  detail: string;
}

export interface Change {
  id: number;
  changed_at: string;
  field: string;
  old_value: string | null;
  new_value: string | null;
  reason: string;
}

export interface RiskReport {
  realised: {
    days: number;
    var_95?: number;
    cvar_95?: number;
    worst_day?: number;
    best_day?: number;
    beta?: number;
    alpha?: number;
    alpha_t?: number | null;
    correlation_to_benchmark?: number;
    tracking_error?: number;
    information_ratio?: number | null;
    drawdown_series?: { date: string; drawdown: number }[];
    rolling_volatility?: { date: string; volatility: number }[];
  };
  expected: {
    weights: Record<string, number>;
    cash_weight: number;
    exposure_by_class: Record<string, number>;
    expected_volatility?: number;
    parametric_var_95?: number;
    parametric_var_95_cash?: number;
    risk_contribution?: Record<string, number>;
    correlation?: { symbols: string[]; matrix: number[][] };
  };
  /** From the ledger: turnover, costs, income, and each asset's profit
   * (these plus interest minus commission = profit). */
  trading: {
    days: number;
    profit?: number;
    traded?: number;
    turnover_per_year?: number | null;
    commission?: number;
    slippage?: number;
    interest?: number;
    dividends?: number;
    cost_drag_per_year?: number | null;
    by_asset?: { symbol: string; profit: number; return_contribution: number; dividends: number; value_now: number }[];
  };
  limits: RiskLimits;
}

export interface StrategyVariant {
  name: string;   // its code, stored with portfolios
  title: string;
  params: StrategyParams;
}

export interface Strategy {
  name: string;
  title: string;             // what the app shows: "Risk Parity" for risk_parity
  strategy_code?: string;    // shown under the title: "risk_parity_base" for the default settings
  category?: string;         // its family: "Momentum", "Machine learning", ...
  variants?: StrategyVariant[];  // named versions with fixed settings ("market_hedge_adv")
  kind: "learned" | "built-in" | "code";
  summary: string;
  details: string;
  params: Record<string, unknown>;
  param_spec?: ParamSpec[];  // built-in strategies only
  recommended_rebalance?: RebalanceFrequency;  // the schedule a new portfolio starts with
  code?: string | null;      // a built-in's logic as editor code; null for the learned agent
  required_tickers?: string[];  // the strategy trades exactly these assets
  needs_tickers?: string[];     // the portfolio must include these assets
  about?: StrategyAbout | null; // built-ins and the learned agent; null for your own code
  model?: Record<string, unknown> | null;  // a learned agent: what was trained, on what data
  lookback_days: number | null;
  portfolios: string[];
  archived?: boolean;          // your own code only: hidden from the list unless shown
}

export type GradeLevel = "green" | "yellow" | "orange" | "red";

export interface Grade {
  level: GradeLevel;
  label: string;   // Good, Fine, Danger, Fail
  reason: string;
}

export interface BacktestSummary extends Performance {
  final_equity: number;
  orders: number;
  commission: number;
  turnover_per_year: number;
  risk_events: Record<string, number>;
  benchmark: string;
  benchmark_return: number;
  benchmark_sharpe?: number | null;        // missing in backtests saved before grading
  benchmark_max_drawdown?: number | null;
  grade?: Grade | null;                     // null: under a year, or saved before grading
  days: number;
  execution?: Execution;  // missing in backtests saved before the option existed (same close)
  risk_free?: string;     // what Sharpe and Sortino are measured over; missing before the T-bill rate was used
}

export interface BacktestListItem {
  id: number;
  created_at: string;
  name: string;
  config: PortfolioConfig;
  start: string;
  end: string;
  summary: BacktestSummary;
}

export interface Backtest extends BacktestListItem {
  result: {
    summary: BacktestSummary;
    curve: { date: string; equity: number; drawdown: number; benchmark: number; equal_weight: number }[];
    orders: Order[];
    risk_events: RiskEvent[];
    final_positions: Position[];
  };
}

export interface ResearchSet {
  dataset: string;
  cost_profile: string;
  split: string;
}

export interface ResearchAgentBlock {
  mean: Record<string, number>;
  min: Record<string, number>;
  max: Record<string, number>;
  per_seed: Record<string, Record<string, number | Record<string, number>>>;
  seed_averaged: { sharpe: number; sharpe_ci95: number[]; [key: string]: unknown };
}

export interface ResearchDetail {
  summary: {
    dataset: string;
    split: string;
    cost_profile: string;
    benchmark: string;
    traded_start: string;
    traded_end: string;
    traded_days: number;
    agents: Record<string, ResearchAgentBlock>;
    baselines: Record<string, Record<string, unknown>>;
  };
  curves: Record<string, { date: string; value: number }[]>;
}

export interface TrainingRun {
  run: string;
  dataset: string;
  agent: string;
  seed: number;
  episodes: number;
  planned: number;
  curve: { episode: number; pnl_pct: number }[];
  last_policy_loss: number;
  last_value_loss: number;
}

/** An account that signs in (never its password). */
export interface Account {
  username: string;
  display_name: string;
  role: "admin" | "trader";
  timezone: string;
  created_at: string;
}

export interface Health {
  status: "ok" | "degraded";
  database: boolean;
  last_trading_day: string | null;
  expected_trading_day: string;
  stale: boolean;
  writes_enabled: boolean;
  accounts?: number;  // how many accounts exist (older servers leave it out)
}

export interface TradingRecord {
  /** How many active portfolios traded each session on the day, had it filled in later, still miss it
   *  (the next run fills it in), or skipped it for good. */
  days: { date: string; live: number; filled: number; missing: number; skipped: number }[];
  automatic: boolean;
  error: string | null;
}

export interface RunLog {
  id: number;
  portfolio_id: string;
  date: string | null;
  status: "completed" | "skipped" | "failed";
  message: string;
  logged_at: string;
}

export interface Instrument {
  ticker: string;
  name: string;
  asset_class: string;
  kind: "etf" | "stock";
  sector: string;
}

export interface CodeStrategySummary {
  name: string;
  description: string;
  created_at: string;
  latest_version: number;
  reference: string;
  portfolios: string[];
}

export interface CodeStrategyDetail {
  name: string;
  description: string;
  version: number;
  code: string;
  lookback: number;
  saved_at: string;
  note: string;
  reference: string;
  versions: { version: number; saved_at: string; note: string; lookback: number }[];
}

export interface LibraryFunction {
  name: string;
  signature: string;
  doc: string;
}

export interface CodeLibrary {
  functions: LibraryFunction[];
  templates: Record<string, string>;
}

export interface CheckResult {
  lookback: number;
  assets: string[];
  logs: string;
  targets: Record<string, Record<string, number>>;
}

export interface Provider {
  id: string;
  name: string;
  category: string;
  provides: string;
  realtime: string;
  env_vars: string[];
  missing_env_vars: string[];
  wired: boolean;
  status: "active" | "configured" | "not connected";
  docs: string;
  note: string;
}

export interface Quote {
  symbol: string;
  name: string;
  price: number;
  previous_close: number | null;
  change: number | null;
  change_pct: number | null;
  high: number | null;
  low: number | null;
  volume: number | null;
  as_of: string;
}

export interface MarketSnapshot {
  updated_at: string;
  market: { open: boolean; label: string; local_time: string };
  quotes: Record<string, Quote>;
  source: string;
  groups: { indices: string[]; sectors: string[]; volatility: string[] };
  error: string | null;
}

/** One bar and its indicators, named as in the server's market.with_indicators. */
export type Bar = { time: string | number; open: number; high: number; low: number; close: number; volume: number | null }
  & Partial<Record<IndicatorField, number | null>>;

export type IndicatorField = "sma20" | "sma50" | "sma200" | "ema20" | "bb_upper" | "bb_lower" | "kc_upper" | "kc_lower"
  | "dc_upper" | "dc_lower" | "ichi_fast" | "ichi_slow" | "ichi_a" | "ichi_b" | "supertrend_up" | "supertrend_down"
  | "vwap" | "rsi" | "macd" | "macd_signal" | "macd_hist" | "stoch_k" | "stoch_d" | "adx" | "di_plus" | "di_minus"
  | "atr_pct" | "mfi" | "obv";

export interface History {
  symbol: string;
  name: string;
  range: string;
  interval: string;
  bars: Bar[];
}

export interface Mover {
  symbol: string;
  name: string;
  price: number;
  change_pct: number;
}

export interface Breadth {
  count: number;
  advancers: number;
  decliners: number;
  unchanged: number;
  pct_above_50d: number;
  pct_above_200d: number;
  new_highs: number;
  new_lows: number;
  top_gainers: Mover[];
  top_losers: Mover[];
}

export interface MacroSeries {
  id: string;
  name: string;
  group: string;
  unit: string;
  why: string;
  value?: number;
  date?: string;
  previous?: number | null;
  change?: number | null;
  history?: { date: string; value: number }[];
  error?: string;
}

export interface Headline {
  title: string;
  link: string;
  published: string | null;
  source: string;
  tone: { score: number; label: "positive" | "negative" | "neutral" };
}

// ---------- evaluations: strategies compared under identical conditions ----------

export interface EvaluationStrategy {
  strategy: string;
  params: StrategyParams;
  label: string;
}

export interface EvaluationRequest {
  name: string;
  strategies: EvaluationStrategy[];
  start: string;
  end: string;
  tickers: string[];
  initial_cash: number;
  fee_rate: number;
  slippage: number;
  execution: Execution;
  risk: RiskLimits | null;  // null: the strategies alone, without portfolio safety rules
  rebalance_frequency?: RebalanceFrequency;  // applies to every strategy, with or without risk rules
  window_months: number;
  train_months: number;
  cost_multipliers: number[];
  sensitivity: boolean;
}

/** Return, Sharpe and drawdown over one stretch of days. */
export interface WindowStats {
  total_return: number;
  sharpe: number;
  max_drawdown: number;
  days: number;
}

export interface AnnualStats {
  annual_return?: number;
  volatility?: number;
  sharpe?: number;
  days: number;
}

export interface EvaluationSummaryRow extends Partial<Performance> {
  label: string;
  strategy: string;
  params: StrategyParams;
  final_equity: number;
  var_95?: number;
  cvar_95?: number;
  costs_paid?: number;
  cost_drag_per_year?: number;
  turnover_per_year?: number;
  average_exposure?: number;
  beta?: number;
  alpha?: number;
  tracking_error?: number;
  information_ratio?: number;
  kill_switch_on?: string | null;
  sharpe_ci: [number, number];
  /** Probability the Sharpe is real after `trials` configurations; null when returns do not vary. */
  deflated_sharpe?: { trials: number; expected_max_sharpe: number; probability: number | null };
  sharpe_vs_benchmark_ci?: [number, number];
  sharpe_vs_reference_ci?: [number, number];
}

export interface MonteCarloReport {
  paths: number; block_days: number; history_days: number; percentiles: number[];
  horizons: Record<string, Record<string, {
    annual_return: Record<string, number>; max_drawdown: Record<string, number>;
    p_loss: number; p_drawdown_20: number; p_behind_benchmark?: number;
  }>>;
  fan: { months: number[]; series: Record<string, Record<string, number[]>> };
}

export interface EvaluationReport {
  spec: EvaluationRequest & { strategies: EvaluationStrategy[]; risk: RiskLimits };
  provenance: {
    created_at: string; code_version: string; data_sha256: string; first_day: string; last_day: string;
    trading_days: number; benchmark: string; reference: string; runs: number;
    snapshot?: string; risk_free?: string; risk_free_average?: number; trials?: number;
  };
  warnings: string[];
  summary: EvaluationSummaryRow[];
  curves: Record<string, number | string>[];
  rolling: {
    window_months: number;
    windows: ({ start: string; end: string } & Record<string, WindowStats | string>)[];
    consistency: Record<string, {
      windows: number; positive: number; beat_benchmark: number; beat_reference: number | null;
      worst: number; best: number; sharpe_spread: number;
    }>;
  };
  walk_forward: {
    label: string; candidates: number; first_test_day: string;
    walk_forward: WindowStats; fixed_settings: WindowStats; SPY: WindowStats;
    windows: { start: string; end: string; chosen: StrategyParams; training_sharpe: number; test: WindowStats }[];
  }[];
  regimes: { definitions: Record<string, string> } & Record<string, Record<string, Record<string, AnnualStats>>>;
  monte_carlo?: MonteCarloReport;
  kelly?: Record<string, {
    full: number; ci: [number, number]; cautious: number;
    at_full: { annual_return: number; max_drawdown: number } | null;
  }>;
  stress: {
    events: ({ name: string; start: string; end: string; description: string; days: number }
      & Record<string, WindowStats | string | number>)[];
    worst_20_days: Record<string, { return: number; ending: string }>;
  };
  costs: { label: string; multiplier: number; total_return: number; sharpe: number; cagr: number; costs_paid: number }[];
  sensitivity: {
    label: string; setting: string; sharpe_range: [number, number];
    points: { value: number; chosen: boolean; total_return: number; sharpe: number; max_drawdown: number }[];
  }[];
}

export interface EvaluationItem {
  id: number;
  created_at: string;
  name: string;
  spec: EvaluationRequest;
  status: "running" | "completed" | "failed";
  progress: number;
  message: string;
  report?: EvaluationReport | null;
}

// ---------- the Risk section ----------

export type RiskStatus = "ok" | "warn" | "breach";

export interface LimitUsage {
  rule: string;
  label: string;
  kind: "loss" | "allocation";  // allocation limits are enforced before each trade; being at one is normal
  value: number;
  limit: number;
  usage: number;  // value / limit
  status: RiskStatus;
}

export interface Scenario {
  name: string;
  description: string;
  kind: "shock" | "history";
  return: number | null;  // null: no prices for the period
  start?: string;
  end?: string;
  note?: string;
  worst_holding?: { symbol: string; return: number };
}

export interface PortfolioRisk {
  portfolio_id: string;
  strategy: string;
  active: boolean;
  kill_switch: boolean;
  kill_reason: string | null;
  last_date: string | null;
  equity: number;
  day_return: number | null;
  drawdown: number;
  weights: Record<string, number>;
  cash_weight: number;
  exposure_by_class: Record<string, number>;
  limits: LimitUsage[];
  status: RiskStatus;
  measures: {
    expected_volatility?: number; var_95?: number; var_95_cash?: number; realised_var_95?: number;
    realised_cvar_95?: number; beta?: number; risk_contribution: Record<string, number>;
  };
  scenarios: Scenario[];
  events_30_days: Record<string, number>;
}

export interface RiskOverview {
  portfolios: PortfolioRisk[];
  totals: {
    portfolios: number; equity: number; var_95_cash_sum: number | null; breaches: number; warnings: number;
    kill_switches: number; paused: number;
  };
  events: (RiskEvent & { portfolio_id: string })[];
  warn_at: number;
}

/** The dashboard's periods: trading days back, or since the start of the calendar year. */
export type PeriodKey = "1d" | "5d" | "1m" | "3m" | "6m" | "1y" | "5y" | "ytd";

/** Returns over standard periods for one symbol, dividends included. */
export interface PeriodReturns {
  symbol: string;
  name: string;
  last: number;
  as_of: string;
  "1d": number | null;
  "5d": number | null;
  "1m": number | null;
  "3m": number | null;
  "6m": number | null;
  "1y": number | null;
  "5y": number | null;
  ytd: number | null;
  from_52w_high: number;
  volatility_30d: number | null;
  above_200d: boolean | null;
}

// ----- trade planner and journal (manual trades) -----

export interface TradeRules {
  account_size: number;
  currency: string;
  risk_per_trade: number;
  max_position: number;
  max_leverage: number;
  max_trades_per_week: number;
  daily_loss_limit: number;
  big_win: number;
  cooldown_days: number;
  min_reward_risk: number;
}

export type CheckStatus = "ok" | "warn" | "block";

export interface TradeCheck {
  rule: string;
  status: CheckStatus;
  detail: string;
}

export interface TradePlanInput {
  symbol: string;
  direction: "long" | "short";
  entry: number;
  stop: number;
  target?: number | null;
  leverage: number;
}

export interface TradePlan {
  units: number;
  position_value: number;
  margin: number;
  risk_amount: number;
  stop_distance: number;
  reward_risk: number | null;
  verdict: CheckStatus;
  checks: TradeCheck[];
  rules: TradeRules;
}

export interface JournalTrade {
  id: number;
  opened_on: string;
  symbol: string;
  direction: "long" | "short";
  entry: number;
  stop: number;
  target: number | null;
  leverage: number;
  units: number;
  risk_amount: number;
  position_value: number;
  verdict: CheckStatus;
  checks: TradeCheck[];
  reason: string;
  closed_on: string | null;
  exit_price: number | null;
  fees: number | null;
  pnl: number | null;
  notes: string | null;
}

export interface JournalStats {
  trades: number;
  open: number;
  closed: number;
  win_rate: number | null;
  avg_win: number | null;
  avg_loss: number | null;
  payoff: number | null;
  avg_r: number | null;
  total_pnl: number;
  rule_breaks: number;
}

export interface Journal {
  trades: JournalTrade[];
  stats: JournalStats;
  rules: TradeRules;
}

// ----- valuation agent -----

export type Verdict = "cheap" | "fair" | "expensive" | "cant_assess";

export interface ValuationRow {
  ticker: string;
  name: string;
  group?: string;
  sector: string;
  verdict: Verdict;
  value_score: number | null;
  confidence: "high" | "medium" | "low";
  price: number;
  metrics: Record<string, number | null>;
  top_reason: string | null;
}

export interface ValuationList {
  as_of: string | null;
  stocks: ValuationRow[];
}

export interface ValuationReason {
  kind: string;
  text: string;
  strength: number;
}

export interface ValuationDetail extends Omit<ValuationRow, "top_reason"> {
  as_of: string;
  model_version: string;
  percentiles: Record<string, { own: number | null; sector: number | null; combined: number | null;
    history_months: number; peers: number }>;
  reasons: ValuationReason[];
  history: { as_of: string; verdict: Verdict; value_score: number | null; confidence: string; price: number }[];
}

// ----- valuation long-short test and forward baskets -----

export interface SeriesStats {
  months: number; annual_return: number; annual_volatility: number; sharpe: number | null; t_stat: number | null;
  hit_rate: number; max_drawdown: number; total_return: number;
}

export interface LongShortReport {
  model_version: string;
  period: [string, string];
  verdict: "passes" | "fails";
  long_short: SeriesStats; long: SeriesStats; short: SeriesStats; spy: SeriesStats;
  before_2021: SeriesStats; from_2021: SeriesStats;
  quintiles: Record<string, SeriesStats>;
  by_year: Record<string, { long_short: number; long: number; spy: number }>;
  average_stocks_scored: number; average_turnover: number; average_monthly_costs: number;
  growth?: { date: string; long_short: number; long: number; spy: number }[];
}

export interface BasketSummary { id: number; name: string; formed_on: string; model_version: string; size: number }

export interface BasketDetail extends BasketSummary {
  status: "waiting" | "tracking";
  detail?: string;
  entry?: string;
  last?: string;
  curve: { date: string; long: number; short: number; long_short: number; spy: number | null }[];
  checkpoints: { months: number; date: string; reached: boolean; long?: number; short?: number; long_short?: number;
    spy?: number | null }[];
  members: { ticker: string; side: "long" | "short"; score: number; return?: number | null }[];
}

// ----- bank outlooks (alternative data) -----

export type Stance = "positive" | "neutral" | "cautious";

export interface Outlook {
  firm: string; title: string; published: string; url: string; basis: "report" | "page" | "search";
  equities: Stance | null; bonds: Stance | null; sp500_target: number | null; sp500: string | null;
  us_growth: string | null; rates: string | null; inflation: string | null; other: string | null;
  themes: string[]; risks: string[];
}

export interface OutlookSnapshot {
  year: number; collected: string; outlooks: Outlook[];
  consensus: { firms: number; equities: Record<string, number>; bonds: Record<string, number>;
    sp500_targets: { firm: string; target: number }[]; sp500_range: [number, number] | null; mentions_ai: number };
}

/** What the emergency stop did: the portfolios stopped, and those it could not stop. */
export interface StopResult { stopped: string[]; failed: { portfolio_id: string; error: string }[] }
