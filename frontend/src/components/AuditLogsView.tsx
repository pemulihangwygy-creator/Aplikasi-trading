import { RefreshCw, ScrollText } from "lucide-react";
import { useState } from "react";
import { formatDateTime } from "../lib/format";
import type { BotLog } from "../types/trading";

interface AuditLogsViewProps {
  logs: BotLog[];
  onRefresh: () => void;
}

export function AuditLogsView({ logs, onRefresh }: AuditLogsViewProps) {
  const [filter, setFilter] = useState<string>("ALL");

  const filtered = filter === "ALL" ? logs : logs.filter((l) => l.level === filter);

  return (
    <div className="bg-[#0b101b] border border-slate-800/90 rounded-xl flex flex-col h-full overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ScrollText className="w-4 h-4 text-cyan-400" />
          <h2 className="text-sm font-bold text-white">Real-Time Execution & Bot Brain Audit Logs</h2>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center bg-[#070b12] p-0.5 rounded-lg border border-slate-800 text-[11px]">
            {["ALL", "ORDER", "SIGNAL", "RISK", "INFO"].map((lvl) => (
              <button
                key={lvl}
                type="button"
                onClick={() => setFilter(lvl)}
                className={`px-2.5 py-1 rounded transition cursor-pointer ${
                  filter === lvl ? "bg-slate-800 text-white" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {lvl}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={onRefresh}
            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-auto p-3 space-y-1.5 font-mono-num text-xs">
        {filtered.length === 0 ? (
          <div className="text-center text-slate-500 py-10 font-sans">No audit events recorded yet.</div>
        ) : (
          filtered.map((log) => (
            <div
              key={log.id}
              className="flex flex-wrap items-start gap-2.5 px-3 py-2 rounded-lg bg-[#070b12] border border-slate-800/70"
            >
              <span className="text-slate-500 text-[11px] shrink-0">
                {formatDateTime(log.created_at)}
              </span>
              <span
                className={`px-1.5 py-0.5 rounded text-[10px] font-bold shrink-0 ${
                  log.level === "RISK" || log.level === "ERROR"
                    ? "bg-rose-500/20 text-rose-300"
                    : log.level === "ORDER"
                    ? "bg-emerald-500/20 text-emerald-300"
                    : log.level === "SIGNAL"
                    ? "bg-cyan-500/20 text-cyan-300"
                    : "bg-slate-800 text-slate-300"
                }`}
              >
                {log.level}
              </span>
              <span className="text-slate-400 text-[11px] shrink-0">[{log.category}]</span>
              {log.symbol && <span className="text-amber-300 text-[11px] shrink-0">{log.symbol}</span>}
              <span className="text-slate-200 font-sans text-xs">{log.message}</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
