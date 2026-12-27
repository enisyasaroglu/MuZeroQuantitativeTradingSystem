import { useQuery } from "@tanstack/react-query";

import { api } from "../api";
import { describeRecord, tradingProblem } from "../explain";
import type { TradingRecord as Record } from "../types";
import { ErrorBox, Loading, Panel } from "./ui";

const useRecord = () => useQuery({ queryKey: ["trading-record"], queryFn: api.tradingRecord, refetchInterval: 60_000 });

/** Shown only when daily trading needs attention. */
export function TradingWarning() {
  const { data } = useRecord();
  const problem = data && tradingProblem(data);
  return problem ? <div className="notice bad" role="alert">{problem}</div> : null;
}

const state = (d: Record["days"][number]) =>
  d.missing ? "missing" : d.skipped ? "skipped" : d.filled ? "filled" : d.live ? "live" : "none";
const MEANING = { live: "traded on the day", filled: "filled in later", missing: "not recorded yet", skipped: "skipped by at least one portfolio",
  none: "before live trading" };

export function TradingRecord() {
  const { data, error } = useRecord();
  return (
    <Panel title="Daily trading record" extra="the last 20 market sessions">
      {error ? <ErrorBox error={error} /> : !data ? <Loading /> : <>
        <div className="record-strip" role="img" aria-label={describeRecord(data.days)}>
          {data.days.map((d) => (
            <span key={d.date} className={state(d)} title={`${d.date}: ${MEANING[state(d)]}`}>{d.date.slice(8)}</span>))}
        </div>
        <div className="row small muted record-key">
          {(["live", "filled", "skipped", "missing"] as const).map((s) => <span key={s}><i className={s} />{MEANING[s]}</span>)}
        </div>
        <p className="small" style={{ margin: "8px 0 0" }}>{describeRecord(data.days)} When the server was off, the
          session is filled in afterwards using only the prices known that day.</p>
      </>}
    </Panel>
  );
}
