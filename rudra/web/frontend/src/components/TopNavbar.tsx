import React from 'react';
import {
  Zap,
  LayoutDashboard,
  Terminal,
  Sliders,
  Shield,
  FlaskConical,
  Fingerprint,
  Wrench,
  Sparkles,
  History,
  Command,
  SunMoon,
  FolderLock,
} from 'lucide-react';
import { SystemStatus, SystemStats, ThemeMode } from '../types/schema';

export type ActiveTab =
  | 'overview'
  | 'terminal'
  | 'services'
  | 'security'
  | 'labs'
  | 'osint'
  | 'vault'
  | 'studio'
  | 'oracle'
  | 'history';

interface TopNavbarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  status: SystemStatus | null;
  stats: SystemStats | null;
  theme: ThemeMode;
  onCycleTheme: () => void;
  onOpenPalette: () => void;
  onOpenSudo: () => void;
  onQuickOptimize: () => void;
}

export const TopNavbar: React.FC<TopNavbarProps> = ({
  activeTab,
  onTabChange,
  status,
  stats,
  onCycleTheme,
  onOpenPalette,
  onOpenSudo,
  onQuickOptimize,
}) => {
  const primaryTabs: { id: ActiveTab; label: string; icon: React.ReactNode }[] = [
    { id: 'overview', label: 'Overview', icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: 'terminal', label: 'Terminal & Run', icon: <Terminal className="w-4 h-4" /> },
    { id: 'services', label: 'Services', icon: <Sliders className="w-4 h-4" /> },
    { id: 'security', label: 'Security', icon: <Shield className="w-4 h-4" /> },
    { id: 'labs', label: 'Rudra Lab', icon: <FlaskConical className="w-4 h-4" /> },
    { id: 'osint', label: 'OSINT Dossiers', icon: <Fingerprint className="w-4 h-4" /> },
    { id: 'vault', label: '🔐 Vault', icon: <FolderLock className="w-4 h-4" /> },
  ];

  const secondaryTabs: { id: ActiveTab; label: string; icon: React.ReactNode }[] = [
    { id: 'studio', label: 'Studio', icon: <Wrench className="w-3.5 h-3.5" /> },
    { id: 'oracle', label: 'AI Oracle', icon: <Sparkles className="w-3.5 h-3.5" /> },
    { id: 'history', label: 'History', icon: <History className="w-3.5 h-3.5" /> },
  ];

  const hostname = stats?.hostname || 'blackrudra';
  const osName = stats?.os || status?.os || 'Linux';


  return (
    <div className="w-full shrink-0 z-40 bg-[#080d1a] border-b border-white/[0.08] backdrop-blur-xl select-none">
      {/* ── Top Header Bar ────────────────────────────────────────────── */}
      <header className="px-6 py-3.5 flex items-center justify-between border-b border-white/[0.06]">
        {/* Left: Brand Icon + Title */}
        <div
          onClick={() => onTabChange('overview')}
          className="flex items-center gap-3.5 cursor-pointer group"
        >
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-cyan-500 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-500/25 text-white transition-transform group-hover:scale-105">
            <Zap className="w-5 h-5 fill-current" />
          </div>
          <div>
            <h1 className="text-lg font-extrabold tracking-wider text-white font-mono leading-none">
              RUDRA
            </h1>
            <p className="text-[11px] text-slate-400 font-medium mt-1">
              System Command &amp; Intelligence Suite
            </p>
          </div>
        </div>

        {/* Right: Quick Optimize + Host Status + Utilities */}
        <div className="flex items-center gap-3">
          {/* Quick Optimize Button */}
          <button
            onClick={onQuickOptimize}
            className="px-4 py-2 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white rounded-xl text-xs font-bold transition-all shadow-lg shadow-cyan-500/20 flex items-center gap-2 cursor-pointer active:scale-95"
          >
            <Zap className="w-3.5 h-3.5 fill-current" />
            <span>Quick Optimize</span>
          </button>

          {/* Hostname & OS Pill */}
          <div className="px-3.5 py-1.5 bg-slate-900/90 border border-slate-800 rounded-full text-xs font-mono text-cyan-400 flex items-center gap-2 shadow-inner">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse shadow-[0_0_8px_#34d399]" />
            <span>
              {hostname} ({osName})
            </span>
          </div>

          {/* Sudo Unlock */}
          <button
            onClick={onOpenSudo}
            className={`p-2 rounded-xl border text-xs font-medium transition-all cursor-pointer ${
              status?.has_nopasswd_sudo
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                : 'bg-slate-900 border-slate-800 text-amber-400 hover:border-amber-500/50'
            }`}
            title={status?.has_nopasswd_sudo ? 'Sudo active (NOPASSWD)' : 'Unlock Sudo'}
          >
            <Shield className="w-4 h-4" />
          </button>

          {/* Palette (Ctrl+K) */}
          <button
            onClick={onOpenPalette}
            className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-400 hover:text-cyan-400 transition-all cursor-pointer"
            title="Command Palette (Ctrl+K)"
          >
            <Command className="w-4 h-4" />
          </button>

          {/* Theme switcher */}
          <button
            onClick={onCycleTheme}
            className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-400 hover:text-cyan-400 transition-all cursor-pointer"
            title="Cycle Theme"
          >
            <SunMoon className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* ── Horizontal Navigation Tabs ─────────────────────────────────── */}
      <nav className="px-6 py-2.5 flex items-center justify-between gap-4 overflow-x-auto">
        <div className="flex items-center gap-2">
          {primaryTabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => onTabChange(tab.id)}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-medium flex items-center gap-2 transition-all shrink-0 cursor-pointer ${
                  isActive
                    ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/40 shadow-sm shadow-cyan-500/10'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-white/[0.04] border border-transparent'
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* Secondary tabs (Studio, Oracle, History) */}
        <div className="flex items-center gap-1.5 border-l border-white/[0.08] pl-3 shrink-0">
          {secondaryTabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => onTabChange(tab.id)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-all cursor-pointer ${
                  isActive
                    ? 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/40'
                    : 'text-slate-500 hover:text-slate-300 hover:bg-white/[0.04]'
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
};
