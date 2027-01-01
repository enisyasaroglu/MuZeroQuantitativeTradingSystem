import { BookOpen, Code2, FlaskConical, Microscope, Scale } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";

const TABS = [
  { to: "/strategies", label: "Library", icon: BookOpen, end: true,
    hint: "Built-in strategies and yours: what each does, its logic and its settings." },
  { to: "/strategies/editor", label: "Editor", icon: Code2, end: false,
    hint: "Write a strategy in Python, or start from a copy of a built-in one." },
  { to: "/strategies/backtest", label: "Backtest", icon: FlaskConical, end: false,
    hint: "Run one strategy over past prices with the live trading code." },
  { to: "/strategies/compare", label: "Compare", icon: Scale, end: false,
    hint: "Evaluate one or more strategies under identical conditions." },
  { to: "/strategies/research", label: "Agent research", icon: Microscope, end: false,
    hint: "Pre-registered results of the learning agents (MuZero, PPO, SAC) against baselines." },
];

/** One place for strategies: browse, build, backtest, compare and the agent research. */
export default function Strategies() {
  return (
    <div className="stack">
      <div className="page-head">
        <div><h1>Strategies</h1></div>
      </div>
      <nav className="section-tabs" aria-label="Strategies">
        {TABS.map(({ to, label, icon: Icon, end, hint }) => (
          <NavLink key={to} to={to} end={end} title={hint}><Icon size={15} />{label}</NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  );
}
