import React, { useState, useEffect } from 'react';
import { Shield, ShieldAlert, ShieldCheck, Lock, Play, RefreshCw, AlertTriangle } from 'lucide-react';
import { SecurityOverview } from '../types/schema';

interface SecurityViewProps {
  onExecute: (tokens: string[]) => void;
}

export const SecurityView: React.FC<SecurityViewProps> = ({ onExecute }) => {
  const [security, setSecurity] = useState<SecurityOverview | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchSecurity = () => {
    setLoading(true);
    fetch('/api/security')
      .then((r) => r.json())
      .then((data) => {
        setSecurity(data);
        setLoading(false);
      })
      .catch((err) => {
        console.error(err);
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchSecurity();
  }, []);

  return (
    <div className="flex-1 p-6 md:p-8 overflow-y-auto space-y-6 max-w-7xl mx-auto w-full">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-white/[0.08] pb-5">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2.5">
            <Shield className="w-5 h-5 text-cyan-400" />
            <span>Security Posture</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Host hardening, firewall enforcement, intrusion prevention, and vulnerability diagnostics.
          </p>
        </div>

        <button
          onClick={fetchSecurity}
          disabled={loading}
          className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-cyan-400 transition-colors"
          title="Refresh Security Status"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* Security Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Firewall Card */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-md flex flex-col justify-between h-44 shadow-lg shadow-black/20">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              FIREWALL
            </span>
            <div className="w-8 h-8 rounded-lg bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center text-cyan-400">
              <ShieldCheck className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-xl font-mono font-bold text-white">
              {security?.firewall || 'Loading...'}
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Network packet filtering &amp; ingress access control
            </p>
          </div>
          <button
            onClick={() => onExecute(['rudra', 'security', 'firewall', 'status'])}
            className="w-full py-1.5 rounded-lg bg-slate-800 hover:bg-cyan-500/20 text-slate-300 hover:text-cyan-400 border border-slate-700/60 hover:border-cyan-500/40 text-xs font-semibold flex items-center justify-center gap-1.5 transition-all"
          >
            <Play className="w-3 h-3" />
            <span>Check Firewall Rules</span>
          </button>
        </div>

        {/* Fail2Ban Card */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-md flex flex-col justify-between h-44 shadow-lg shadow-black/20">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              FAIL2BAN INTRUSION
            </span>
            <div className="w-8 h-8 rounded-lg bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400">
              <Lock className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-xl font-mono font-bold text-white">
              {security?.fail2ban || 'Loading...'}
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Automated ban jail for brute-force attacks
            </p>
          </div>
          <button
            onClick={() => onExecute(['rudra', 'security', 'fail2ban', 'status'])}
            className="w-full py-1.5 rounded-lg bg-slate-800 hover:bg-purple-500/20 text-slate-300 hover:text-purple-400 border border-slate-700/60 hover:border-purple-500/40 text-xs font-semibold flex items-center justify-center gap-1.5 transition-all"
          >
            <Play className="w-3 h-3" />
            <span>View Jail Status</span>
          </button>
        </div>

        {/* AppArmor Card */}
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-md flex flex-col justify-between h-44 shadow-lg shadow-black/20">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              APPARMOR CONFINEMENT
            </span>
            <div className="w-8 h-8 rounded-lg bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400">
              <ShieldAlert className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-xl font-mono font-bold text-white">
              {security?.apparmor || 'Loading...'}
            </div>
            <p className="text-xs text-slate-400 mt-1">
              Kernel Mandatory Access Control (MAC) policies
            </p>
          </div>
          <button
            onClick={() => onExecute(['rudra', 'security', 'apparmor', 'status'])}
            className="w-full py-1.5 rounded-lg bg-slate-800 hover:bg-emerald-500/20 text-slate-300 hover:text-emerald-400 border border-slate-700/60 hover:border-emerald-500/40 text-xs font-semibold flex items-center justify-center gap-1.5 transition-all"
          >
            <Play className="w-3 h-3" />
            <span>Audit Profiles</span>
          </button>
        </div>
      </div>

      {/* Security Audit Tools */}
      <div className="p-6 rounded-2xl bg-slate-900/40 border border-slate-800/80 backdrop-blur-md">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-4 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-cyan-400" />
          <span>Security Hardening Workflows</span>
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-700/50 flex items-center justify-between">
            <div>
              <div className="text-sm font-bold text-white">Lynis Full Security Audit</div>
              <div className="text-xs text-slate-400 mt-0.5">
                Run deep compliance scan and hardening score check.
              </div>
            </div>
            <button
              onClick={() => onExecute(['rudra', 'security', 'audit'])}
              className="px-3.5 py-1.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-bold transition-all shrink-0"
            >
              Run Audit
            </button>
          </div>

          <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-700/50 flex items-center justify-between">
            <div>
              <div className="text-sm font-bold text-white">Full Posture Assessment</div>
              <div className="text-xs text-slate-400 mt-0.5">
                Inspect firewall, services, open sockets, and sudo logs.
              </div>
            </div>
            <button
              onClick={() => onExecute(['rudra', 'security', 'status'])}
              className="px-3.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-cyan-400 border border-cyan-500/30 text-xs font-bold transition-all shrink-0"
            >
              Inspect
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
