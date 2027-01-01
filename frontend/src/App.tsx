import { useQuery } from "@tanstack/react-query";
import {
  Calculator, Database, Scale, Layers, LayoutGrid, LogIn, type LucideIcon, Presentation, Settings as SettingsIcon, ShieldCheck,
  UserRound, Wallet,
} from "lucide-react";
import { lazy, Suspense } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useParams } from "react-router-dom";

import { useAccount } from "./account";
import { api } from "./api";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Badge, Loading } from "./components/ui";
import Backtests from "./pages/Backtests";
import Dashboard from "./pages/Dashboard";
import DataIntegration from "./pages/DataIntegration";
import Evaluations from "./pages/Evaluations";
import NewPortfolio from "./pages/NewPortfolio";
import Overview from "./pages/Overview";
import PortfolioPage from "./pages/Portfolio";
import Research from "./pages/Research";
import Risk from "./pages/Risk";
import Settings, { Access, Trading, User } from "./pages/Settings";
import Strategies from "./pages/Strategies";
import StrategyLibrary from "./pages/StrategyLibrary";
import Summary from "./pages/Summary";
import System from "./pages/System";
import TradePlanner from "./pages/TradePlanner";
import Valuation from "./pages/Valuation";

// The code editor is large; load it only when it is opened.
const StrategyBuilder = lazy(() => import("./pages/StrategyBuilder"));

type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean };

/** The sections. Risk sits beside Portfolios, not inside it: limits are set and enforced independently. */
const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", icon: LayoutGrid, end: true },
  { to: "/summary", label: "Summary", icon: Presentation },
  { to: "/portfolios", label: "Portfolios", icon: Wallet },
  { to: "/risk", label: "Risk", icon: ShieldCheck },
  { to: "/planner", label: "Trade planner", icon: Calculator },
  { to: "/valuation", label: "Valuation", icon: Scale },
  { to: "/strategies", label: "Strategies", icon: Layers },
  { to: "/data", label: "Data sources", icon: Database },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
];

/** Who is signed in, linking to their settings; or a link to sign in. */
function AccountChip() {
  const { account } = useAccount();
  return account
    ? <NavLink to="/settings/user" className="account-chip"><UserRound size={14} />{account.display_name}</NavLink>
    : <NavLink to="/settings/access" className="account-chip muted"><LogIn size={14} />Sign in</NavLink>;
}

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
  const { pathname } = useLocation();
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><span className="logo">QM</span><span>QMind<small>Paper trading</small></span></div>
        <nav className="nav" aria-label="Main">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}><Icon size={16} strokeWidth={2} />{label}</NavLink>
          ))}
        </nav>
        <div className="foot">
          <AccountChip />
          <HealthBadge />
          <p>Simulated broker on end-of-day prices. No real money.</p>
        </div>
      </aside>
      <main className="main">
        <ErrorBoundary path={pathname}><Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/summary" element={<Summary />} />
          <Route path="/portfolios" element={<Overview />} />
          <Route path="/portfolios/new" element={<NewPortfolio />} />
          <Route path="/portfolios/:id" element={<PortfolioPage />} />
          <Route path="/risk" element={<Risk />} />
          <Route path="/planner" element={<TradePlanner />} />
          <Route path="/valuation" element={<Valuation />} />
          <Route path="/valuation/:ticker" element={<Valuation />} />
          <Route path="/strategies" element={<Strategies />}>
            <Route index element={<StrategyLibrary />} />
            <Route path="editor" element={<Suspense fallback={<Loading />}><StrategyBuilder /></Suspense>} />
            <Route path="backtest" element={<Backtests />} />
            <Route path="backtest/:id" element={<Backtests />} />
            <Route path="compare" element={<Evaluations />} />
            <Route path="compare/:id" element={<Evaluations />} />
            <Route path="research" element={<Research />} />
          </Route>
          <Route path="/library" element={<Moved to="/strategies" />} />
          <Route path="/backtests" element={<Moved to="/strategies/backtest" />} />
          <Route path="/backtests/:id" element={<Moved to="/strategies/backtest" />} />
          <Route path="/evaluations" element={<Moved to="/strategies/compare" />} />
          <Route path="/evaluations/:id" element={<Moved to="/strategies/compare" />} />
          <Route path="/research" element={<Moved to="/strategies/research" />} />
          <Route path="/operations" element={<Moved to="/settings" />} />
          <Route path="/data" element={<DataIntegration />} />
          <Route path="/settings" element={<Settings />}>
            <Route index element={<System />} />
            <Route path="trading" element={<Trading />} />
            <Route path="user" element={<User />} />
            <Route path="access" element={<Access />} />
          </Route>
          <Route path="*" element={<div className="empty">Page not found.</div>} />
        </Routes></ErrorBoundary>
      </main>
    </div>
  );
}
