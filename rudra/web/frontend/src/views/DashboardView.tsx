import React from 'react';
import { Cpu, Layers, HardDrive, Clock, Sliders, Zap, Terminal, Fingerprint } from 'lucide-react';
import { SystemStatus, SystemStats } from '../types/schema';

interface DashboardViewProps {
  status: SystemStatus | null;
  stats: SystemStats | null;
  onExecute: (tokens: string[]) => void;
  onNavigateTab: (tab: any) => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  status,
  stats,
  onExecute,
  onNavigateTab,
}) => {
  // Defaults based on live stats or fallback
  const cpu1m = stats?.cpu_load?.[0] !== undefined ? stats.cpu_load[0].toFixed(2) : '1.46';
  const cpu5m = stats?.cpu_load?.[1] !== undefined ? stats.cpu_load[1].toFixed(2) : '1.23';
  const cpu15m = stats?.cpu_load?.[2] !== undefined ? stats.cpu_load[2].toFixed(2) : '1.28';
  const cpuCores = stats?.cpu_count || 4;

  const ramPct = stats?.ram?.pct ?? 72;
  const ramUsed = stats?.ram?.used_mb ?? 5426;
  const ramTotal = stats?.ram?.total_mb ?? 7490;

  const diskPct = stats?.disk?.pct ?? 39;
  const diskUsed = stats?.disk?.used_gb ?? 146;
  const diskTotal = stats?.disk?.total_gb ?? 367;

  const uptime = stats?.uptime || '10h 39m';
  const kernel = stats?.kernel || status?.platform_release || '7.2.2-1-cachyos';

  return (
    <div className="flex-1 p-6 md:p-8 overflow-y-auto space-y-6 max-w-7xl mx-auto w-full">
      {/* ── 4 Telemetry Stat Cards Grid ───────────────────────────────── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* CPU Load Card */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-md hover:border-slate-700/80 transition-all flex flex-col justify-between h-36 shadow-lg shadow-black/20">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              CPU LOAD
            </span>
            <div className="w-7 h-7 rounded-lg bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400">
              <Cpu className="w-4 h-4" />
            </div>
          </div>
          <div className="text-3xl font-mono font-extrabold text-white tracking-tight">
            {cpu1m}
          </div>
          <div className="text-[11px] font-mono text-slate-400">
            1m: {cpu1m} | 5m: {cpu5m} | 15m: {cpu15m} ({cpuCores} cores)
          </div>
        </div>

        {/* Memory (RAM) Card */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-md hover:border-slate-700/80 transition-all flex flex-col justify-between h-36 shadow-lg shadow-black/20">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              MEMORY (RAM)
            </span>
            <div className="w-7 h-7 rounded-lg bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400">
              <Layers className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-3xl font-mono font-extrabold text-white tracking-tight">
              {ramPct}%
            </div>
            {/* Horizontal Progress Bar */}
            <div className="w-full bg-slate-800/90 rounded-full h-1.5 mt-2.5 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-purple-500 to-indigo-500 rounded-full transition-all duration-500"
                style={{ width: `${Math.min(100, Math.max(0, ramPct))}%` }}
              />
            </div>
          </div>
          <div className="text-[11px] font-mono text-slate-400">
            {ramUsed} MB / {ramTotal} MB
          </div>
        </div>

        {/* Root Disk Storage Card */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-md hover:border-slate-700/80 transition-all flex flex-col justify-between h-36 shadow-lg shadow-black/20">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              ROOT DISK STORAGE
            </span>
            <div className="w-7 h-7 rounded-lg bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
              <HardDrive className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-3xl font-mono font-extrabold text-white tracking-tight">
              {diskPct}%
            </div>
            {/* Horizontal Progress Bar */}
            <div className="w-full bg-slate-800/90 rounded-full h-1.5 mt-2.5 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-emerald-400 to-teal-500 rounded-full transition-all duration-500"
                style={{ width: `${Math.min(100, Math.max(0, diskPct))}%` }}
              />
            </div>
          </div>
          <div className="text-[11px] font-mono text-slate-400">
            {diskUsed} GB / {diskTotal} GB
          </div>
        </div>

        {/* System Uptime Card */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-md hover:border-slate-700/80 transition-all flex flex-col justify-between h-36 shadow-lg shadow-black/20">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              SYSTEM UPTIME
            </span>
            <div className="w-7 h-7 rounded-lg bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400">
              <Clock className="w-4 h-4" />
            </div>
          </div>
          <div className="text-3xl font-mono font-extrabold text-white tracking-tight">
            {uptime}
          </div>
          <div className="text-[11px] font-mono text-slate-400 truncate" title={`Kernel ${kernel}`}>
            Kernel {kernel}
          </div>
        </div>
      </div>

      {/* ── System Maintenance & Actions Section ──────────────────────── */}
      <div className="p-6 rounded-2xl bg-slate-900/40 border border-slate-800/80 backdrop-blur-md shadow-lg shadow-black/20">
        <div className="flex items-center gap-2.5 mb-5">
          <Sliders className="w-4 h-4 text-cyan-400" />
          <h2 className="text-sm font-bold text-white uppercase tracking-wider">
            System Maintenance &amp; Actions
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* Card 1: Full System Optimize */}
          <div
            onClick={() => onExecute(['rudra', 'system', 'optimize', '--dry-run'])}
            className="p-4 rounded-xl bg-slate-800/40 hover:bg-slate-800/80 border border-slate-700/50 hover:border-cyan-500/40 transition-all flex items-center gap-4 cursor-pointer group shadow-sm"
          >
            <div className="w-11 h-11 rounded-xl bg-cyan-500/10 border border-cyan-500/20 text-cyan-400 flex items-center justify-center shrink-0 group-hover:scale-105 group-hover:bg-cyan-500/20 transition-all">
              <Zap className="w-5 h-5 fill-current" />
            </div>
            <div>
              <div className="text-sm font-bold text-white group-hover:text-cyan-400 transition-colors">
                Full System Optimize
              </div>
              <div className="text-xs text-slate-400 mt-0.5">
                Clean caches, trim logs, SSD TRIM
              </div>
            </div>
          </div>

          {/* Card 2: Command Console */}
          <div
            onClick={() => onNavigateTab('terminal')}
            className="p-4 rounded-xl bg-slate-800/40 hover:bg-slate-800/80 border border-slate-700/50 hover:border-indigo-500/40 transition-all flex items-center gap-4 cursor-pointer group shadow-sm"
          >
            <div className="w-11 h-11 rounded-xl bg-indigo-500/10 border border-indigo-500/20 text-indigo-400 flex items-center justify-center shrink-0 group-hover:scale-105 group-hover:bg-indigo-500/20 transition-all">
              <Terminal className="w-5 h-5" />
            </div>
            <div>
              <div className="text-sm font-bold text-white group-hover:text-indigo-400 transition-colors">
                Command Console
              </div>
              <div className="text-xs text-slate-400 mt-0.5">
                Run Rudra and bash commands
              </div>
            </div>
          </div>

          {/* Card 3: OSINT Intelligence */}
          <div
            onClick={() => onNavigateTab('osint')}
            className="p-4 rounded-xl bg-slate-800/40 hover:bg-slate-800/80 border border-slate-700/50 hover:border-emerald-500/40 transition-all flex items-center gap-4 cursor-pointer group shadow-sm"
          >
            <div className="w-11 h-11 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 flex items-center justify-center shrink-0 group-hover:scale-105 group-hover:bg-emerald-500/20 transition-all">
              <Fingerprint className="w-5 h-5" />
            </div>
            <div>
              <div className="text-sm font-bold text-white group-hover:text-emerald-400 transition-colors">
                OSINT Intelligence
              </div>
              <div className="text-xs text-slate-400 mt-0.5">
                Target footprinting and reports
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
