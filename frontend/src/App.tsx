import { useQuery } from "@tanstack/react-query";
import {
  Activity, BookOpen, Database, Scale, FlaskConical, Layers, LayoutGrid, type LucideIcon, Microscope, Settings as SettingsIcon, Wallet,
} from "lucide-react";
import { lazy, Suspense } from "react";
import { NavLink, Route, Routes } from "react-router-dom";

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
import Settings from "./pages/Settings";
import StrategyLibrary from "./pages/StrategyLibrary";

// The code editor is large; load the Strategy Builder only when it is opened.
const StrategyBuilder = lazy(() => import("./pages/StrategyBuilder"));

const NAV: { to: string; label: string; icon: LucideIcon; end?: boolean }[] = [
  { to: "/", label: "Dashboard", icon: LayoutGrid, end: true },
  { to: "/portfolios", label: "Portfolios", icon: Wallet },
  { to: "/library", label: "Strategy Library", icon: BookOpen },
  { to: "/strategies", label: "Strategy Builder", icon: Layers },
  { to: "/backtests", label: "Backtesting", icon: FlaskConical },
  { to: "/evaluations", label: "Evaluation", icon: Scale },
  { to: "/research", label: "Research", icon: Microscope },
  { to: "/data", label: "Data Integration", icon: Database },
  { to: "/operations", label: "Operations", icon: Activity },
];

function HealthBadge() {
  const { data, isError } = useQuery({ queryKey: ["health"], queryFn: api.health });
  if (isError) return <Badge tone="bad">API unreachable</Badge>;
  if (!data) return <Badge>checking…</Badge>;
  if (data.status === "ok") return <Badge tone="good">Data up to {data.last_trading_day}</Badge>;
  return <Badge tone="warn">{data.stale ? "Data stale" : "Degraded"}</Badge>;
}

export default function App() {
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><span className="logo">QM</span>QMind</div>
        <nav className="nav">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}><Icon size={16} strokeWidth={2} />{label}</NavLink>
          ))}
        </nav>
        <div className="foot">
          <nav className="nav"><NavLink to="/settings"><SettingsIcon size={16} />Settings</NavLink></nav>
          <div style={{ padding: "10px 10px 0" }}><HealthBadge /></div>
          <p style={{ padding: "8px 10px 0" }}>Paper trading only. Simulated broker, end-of-day prices.</p>
        </div>
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/portfolios" element={<Overview />} />
          <Route path="/portfolios/new" element={<NewPortfolio />} />
          <Route path="/portfolios/:id" element={<PortfolioPage />} />
          <Route path="/strategies" element={<Suspense fallback={<Loading />}><StrategyBuilder /></Suspense>} />
          <Route path="/library" element={<StrategyLibrary />} />
          <Route path="/backtests" element={<Backtests />} />
          <Route path="/backtests/:id" element={<Backtests />} />
          <Route path="/evaluations" element={<Evaluations />} />
          <Route path="/evaluations/:id" element={<Evaluations />} />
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
