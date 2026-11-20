import { useQuery } from "@tanstack/react-query";
import {
  Activity, Database, Layers, LayoutGrid, type LucideIcon, Microscope, Settings as SettingsIcon, ShieldCheck, Wallet,
} from "lucide-react";
import { lazy, Suspense } from "react";
import { Navigate, NavLink, Route, Routes, useParams } from "react-router-dom";

import { api } from "./api";
import { Badge, Loading } from "./components/ui";
import Backtests from "./pages/Backtests";
import Dashboard from "./pages/Dashboard";
import DataIntegration from "./pages/DataIntegration";
import Evaluations from "./pages/Evaluations";
import NewPortfolio from "./pages/NewPortfolio";
import Operations from "./pages/Operations";
import Overview from "./pages/Overview";
import PortfolioPage from "./pages/Portfolio";
import Research from "./pages/Research";
import Risk from "./pages/Risk";
import Settings from "./pages/Settings";
import Strategies from "./pages/Strategies";
import StrategyLibrary from "./pages/StrategyLibrary";

// The code editor is large; load it only when it is opened.
const StrategyBuilder = lazy(() => import("./pages/StrategyBuilder"));

type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean };

/** The sidebar, in the order of the daily workflow: watch, trade, research, run. */
const NAV: { title?: string; items: NavItem[] }[] = [
  { items: [{ to: "/", label: "Dashboard", icon: LayoutGrid, end: true }] },
  { title: "Trading", items: [
    { to: "/portfolios", label: "Portfolios", icon: Wallet },
    { to: "/risk", label: "Risk", icon: ShieldCheck },
  ] },
  { title: "Research", items: [
    { to: "/strategies", label: "Strategies", icon: Layers },
    { to: "/research", label: "Agent research", icon: Microscope },
  ] },
  { title: "System", items: [
    { to: "/data", label: "Data sources", icon: Database },
    { to: "/operations", label: "Operations", icon: Activity },
    { to: "/settings", label: "Settings", icon: SettingsIcon },
  ] },
];

function HealthBadge() {
  const { data, isError } = useQuery({ queryKey: ["health"], queryFn: api.health });
  if (isError) return <Badge tone="bad">API unreachable</Badge>;
  if (!data) return <Badge>checking…</Badge>;
  if (data.status === "ok") return <Badge tone="good">Data to {data.last_trading_day}</Badge>;
  return <Badge tone="warn">{data.stale ? "Data stale" : "Degraded"}</Badge>;
}

/** Old addresses (bookmarks, saved links) lead to their new place. */
function Moved({ to }: { to: string }) {
  const { id } = useParams();
  return <Navigate replace to={id ? `${to}/${id}` : to} />;
}

export default function App() {
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><span className="logo">QM</span><span>QMind<small>Paper trading</small></span></div>
        <nav className="nav" aria-label="Main">
          {NAV.map((group, i) => (
            <div key={i} className="nav-group">
              {group.title && <div className="nav-title">{group.title}</div>}
              {group.items.map(({ to, label, icon: Icon, end }) => (
                <NavLink key={to} to={to} end={end}><Icon size={16} strokeWidth={2} />{label}</NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="foot">
          <HealthBadge />
          <p>Simulated broker on end-of-day prices. No real money.</p>
        </div>
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/portfolios" element={<Overview />} />
          <Route path="/portfolios/new" element={<NewPortfolio />} />
          <Route path="/portfolios/:id" element={<PortfolioPage />} />
          <Route path="/risk" element={<Risk />} />
          <Route path="/strategies" element={<Strategies />}>
            <Route index element={<StrategyLibrary />} />
            <Route path="editor" element={<Suspense fallback={<Loading />}><StrategyBuilder /></Suspense>} />
            <Route path="backtest" element={<Backtests />} />
            <Route path="backtest/:id" element={<Backtests />} />
            <Route path="compare" element={<Evaluations />} />
            <Route path="compare/:id" element={<Evaluations />} />
          </Route>
          <Route path="/library" element={<Moved to="/strategies" />} />
          <Route path="/backtests" element={<Moved to="/strategies/backtest" />} />
          <Route path="/backtests/:id" element={<Moved to="/strategies/backtest" />} />
          <Route path="/evaluations" element={<Moved to="/strategies/compare" />} />
          <Route path="/evaluations/:id" element={<Moved to="/strategies/compare" />} />
          <Route path="/research" element={<Research />} />
          <Route path="/data" element={<DataIntegration />} />
          <Route path="/operations" element={<Operations />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<div className="empty">Page not found.</div>} />
        </Routes>
      </main>
    </div>
  );
}
