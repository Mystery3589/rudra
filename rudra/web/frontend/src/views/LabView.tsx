import React, { useState, useEffect } from 'react';
import { FlaskConical, Plus, Trash2, Box, RefreshCw, Terminal, ArrowRight } from 'lucide-react';
import { LabEnvironment } from '../types/schema';

interface LabViewProps {
  onExecute: (tokens: string[]) => void;
}

export const LabView: React.FC<LabViewProps> = ({ onExecute }) => {
  const [labs, setLabs] = useState<LabEnvironment[]>([]);
  const [loading, setLoading] = useState(true);
  const [labName, setLabName] = useState('');

  const fetchLabs = () => {
    setLoading(true);
    fetch('/api/labs')
      .then((r) => r.json())
      .then((data) => {
        setLabs(Array.isArray(data) ? data : []);
        setLoading(false);
      })
      .catch((err) => {
        console.error(err);
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchLabs();
  }, []);

  const handleCreateLab = (e: React.FormEvent) => {
    e.preventDefault();
    if (!labName.trim()) return;
    onExecute(['rudra', 'lab', 'create', labName.trim()]);
    setLabName('');
    setTimeout(fetchLabs, 1500);
  };

  return (
    <div className="flex-1 p-6 md:p-8 overflow-y-auto space-y-6 max-w-7xl mx-auto w-full">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-5">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2.5">
            <FlaskConical className="w-5 h-5 text-cyan-400" />
            <span>Rudra Lab</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Disposable sandbox laboratories for isolated experiments and testing unverified packages safely.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => onExecute(['rudra', 'lab', 'cleanup'])}
            className="px-3.5 py-1.5 rounded-xl bg-slate-900 hover:bg-rose-500/20 text-slate-300 hover:text-rose-400 border border-slate-800 hover:border-rose-500/40 text-xs font-semibold flex items-center gap-1.5 transition-all"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Cleanup Inactive</span>
          </button>
          <button
            onClick={fetchLabs}
            disabled={loading}
            className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-cyan-400 transition-colors"
            title="Refresh Labs"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Create Lab Box */}
      <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800/80 backdrop-blur-md">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-3">
          Spawn New Sandbox Environment
        </h2>
        <form onSubmit={handleCreateLab} className="flex gap-3">
          <input
            type="text"
            placeholder="Environment name (e.g. mal-analysis-01, test-env)..."
            value={labName}
            onChange={(e) => setLabName(e.target.value)}
            className="flex-1 px-4 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono"
          />
          <button
            type="submit"
            className="px-4 py-2 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white rounded-xl text-xs font-bold transition-all flex items-center gap-2 shadow-lg shadow-cyan-500/20 shrink-0"
          >
            <Plus className="w-4 h-4" />
            <span>Create Sandbox</span>
          </button>
        </form>
      </div>

      {/* Labs List */}
      <div className="space-y-3">
        <h2 className="text-sm font-bold text-slate-300 uppercase tracking-wider flex items-center gap-2">
          <Box className="w-4 h-4 text-purple-400" />
          <span>Active Sandboxes ({labs.length})</span>
        </h2>

        {loading ? (
          <div className="p-8 text-center text-xs text-slate-500 rounded-2xl border border-slate-800 bg-slate-900/30">
            Checking lab environments...
          </div>
        ) : labs.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500 rounded-2xl border border-slate-800 bg-slate-900/30">
            No active sandboxes created yet. Use the form above to spin up an isolated environment.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {labs.map((lab, idx) => (
              <div
                key={idx}
                className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-md flex flex-col justify-between gap-4"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-sm text-cyan-400">{lab.name}</span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                      Tier: {lab.tier}
                    </span>
                  </div>
                  <div className="text-[11px] font-mono text-slate-500 mt-1 truncate">
                    {lab.path}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-2">
                    Created: {lab.created_at}
                  </div>
                </div>

                <div className="flex items-center justify-between pt-3 border-t border-slate-800/80">
                  <button
                    onClick={() => onExecute(['rudra', 'lab', 'enter', lab.name])}
                    className="px-3 py-1.5 rounded-lg bg-indigo-500/20 text-indigo-300 hover:bg-indigo-500/30 border border-indigo-500/30 text-xs font-semibold flex items-center gap-1.5 transition-all"
                  >
                    <Terminal className="w-3.5 h-3.5" />
                    <span>Enter Shell</span>
                  </button>
                  <button
                    onClick={() => {
                      onExecute(['rudra', 'lab', 'destroy', lab.name]);
                      setTimeout(fetchLabs, 1000);
                    }}
                    className="px-3 py-1.5 rounded-lg bg-rose-500/10 text-rose-400 hover:bg-rose-500/20 border border-rose-500/30 text-xs font-semibold flex items-center gap-1.5 transition-all"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Destroy</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
