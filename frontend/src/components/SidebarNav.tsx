import {
  Bot,
  CandlestickChart,
  FlaskConical,
  KeyRound,
  ScrollText,
  ShieldCheck,
} from "lucide-react";
import type { NavTab } from "../types/trading";

interface SidebarNavProps {
  activeTab: NavTab;
  onSelect: (tab: NavTab) => void;
  runningBotsCount: number;
  openPositionsCount: number;
}

const ITEMS: Array<{ id: NavTab; label: string; icon: typeof CandlestickChart }> = [
  { id: "terminal", label: "Trading Terminal", icon: CandlestickChart },
  { id: "bots", label: "Autonomous Bots", icon: Bot },
  { id: "backtest", label: "Backtest Lab", icon: FlaskConical },
  { id: "risk", label: "Portfolio & Risk", icon: ShieldCheck },
  { id: "vault", label: "Exchange Vault", icon: KeyRound },
  { id: "logs", label: "Audit Logs", icon: ScrollText },
];

export function SidebarNav({
  activeTab,
  onSelect,
  runningBotsCount,
  openPositionsCount,
}: SidebarNavProps) {
  return (
    <aside className="w-14 md:w-52 shrink-0 border-r border-slate-800/90 bg-[#0a0f1a] flex flex-col py-3 px-2 gap-1">
      {ITEMS.map((item) => {
        const Icon = item.icon;
        const active = activeTab === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => onSelect(item.id)}
            className={`group flex items-center justify-between gap-2.5 px-2.5 py-2.5 rounded-lg text-xs font-medium transition cursor-pointer ${
              active
                ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 shadow-sm"
                : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent"
            }`}
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <Icon className={`w-4 h-4 shrink-0 ${active ? "text-cyan-400" : "text-slate-400 group-hover:text-slate-200"}`} />
              <span className="hidden md:inline truncate">{item.label}</span>
            </div>

            {item.id === "bots" && runningBotsCount > 0 && (
              <span className="hidden md:inline-flex items-center justify-center px-1.5 py-0.5 text-[10px] font-mono-num font-bold rounded bg-emerald-500/20 text-emerald-300">
                {runningBotsCount}
              </span>
            )}
            {item.id === "terminal" && openPositionsCount > 0 && (
              <span className="hidden md:inline-flex items-center justify-center px-1.5 py-0.5 text-[10px] font-mono-num font-bold rounded bg-cyan-500/20 text-cyan-300">
                {openPositionsCount}
              </span>
            )}
          </button>
        );
      })}
    </aside>
  );
}
