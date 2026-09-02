import React, { useState, useEffect } from 'react';
import { Fingerprint, Search, FileText, Calendar, HardDrive, Play, RefreshCw, Eye } from 'lucide-react';
import { OsintReport } from '../types/schema';

interface OsintViewProps {
  onExecute: (tokens: string[]) => void;
}

export const OsintView: React.FC<OsintViewProps> = ({ onExecute }) => {
  const [reports, setReports] = useState<OsintReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [target, setTarget] = useState('');
  const [mode, setMode] = useState<'--basic' | '--legal-deep'>('--basic');
  const [selectedReport, setSelectedReport] = useState<OsintReport | null>(null);

  const fetchReports = () => {
    setLoading(true);
    fetch('/api/osint')
      .then((r) => r.json())
      .then((data) => {
        setReports(Array.isArray(data) ? data : []);
        setLoading(false);
      })
      .catch((err) => {
        console.error(err);
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchReports();
  }, []);

  const handleLaunchScan = (e: React.FormEvent) => {
    e.preventDefault();
    if (!target.trim()) return;
    onExecute(['rudra', 'osint', target.trim(), mode]);
    setTarget('');
    setTimeout(fetchReports, 3000);
  };

  return (
    <div className="flex-1 p-6 md:p-8 overflow-y-auto space-y-6 max-w-7xl mx-auto w-full">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-5">
        <div>
          <h1 className="text-xl font-bold text-white flex items-center gap-2.5">
            <Fingerprint className="w-5 h-5 text-cyan-400" />
            <span>OSINT Dossiers &amp; Intelligence</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Target footprinting, DNS/TLS reconnaissance, domain forensics, and automated dossier compilation.
          </p>
        </div>

        <button
          onClick={fetchReports}
          disabled={loading}
          className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-cyan-400 transition-colors self-start sm:self-auto"
          title="Refresh Dossiers"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* Target Launchpad Box */}
      <div className="p-6 rounded-2xl bg-slate-900/50 border border-slate-800/80 backdrop-blur-md">
        <h2 className="text-sm font-bold text-white uppercase tracking-wider mb-3">
          Launch Target Investigation
        </h2>
        <form onSubmit={handleLaunchScan} className="flex flex-col sm:flex-row gap-3">
          <input
            type="text"
            placeholder="Target domain or IP (e.g. example.com, 1.1.1.1)..."
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            className="flex-1 px-4 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono"
          />
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value as any)}
            className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-300 focus:outline-none focus:border-cyan-500"
          >
            <option value="--basic">Passive Basic Recon</option>
            <option value="--legal-deep">Deep Legal Passive (CT/Wayback)</option>
          </select>
          <button
            type="submit"
            className="px-5 py-2 bg-gradient-to-r from-emerald-500 to-cyan-600 hover:from-emerald-400 hover:to-cyan-500 text-slate-950 font-extrabold rounded-xl text-xs transition-all flex items-center justify-center gap-2 shadow-lg shadow-emerald-500/20 shrink-0"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            <span>Investigate Target</span>
          </button>
        </form>
      </div>

      {/* Dossier Reports Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Reports Catalog */}
        <div className="lg:col-span-1 space-y-3">
          <h2 className="text-sm font-bold text-slate-300 uppercase tracking-wider flex items-center gap-2">
            <FileText className="w-4 h-4 text-cyan-400" />
            <span>Saved Dossiers ({reports.length})</span>
          </h2>

          <div className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
            {loading ? (
              <div className="p-6 text-center text-xs text-slate-500 rounded-xl border border-slate-800 bg-slate-900/40">
                Loading dossiers...
              </div>
            ) : reports.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500 rounded-xl border border-slate-800 bg-slate-900/40">
                No reports found in ~/.rudra/osint/reports. Run an investigation to generate your first dossier.
              </div>
            ) : (
              reports.map((r, idx) => (
                <div
                  key={idx}
                  onClick={() => setSelectedReport(r)}
                  className={`p-3.5 rounded-xl border cursor-pointer transition-all ${
                    selectedReport?.filename === r.filename
                      ? 'bg-cyan-500/10 border-cyan-500/40 shadow-sm'
                      : 'bg-slate-900/60 border-slate-800/80 hover:border-slate-700'
                  }`}
                >
                  <div className="font-mono font-bold text-xs text-white truncate">{r.filename}</div>
                  <div className="flex items-center justify-between text-[11px] text-slate-400 mt-2">
                    <span className="flex items-center gap-1">
                      <Calendar className="w-3 h-3" />
                      <span>{r.modified}</span>
                    </span>
                    <span className="flex items-center gap-1 font-mono text-cyan-400">
                      <HardDrive className="w-3 h-3" />
                      <span>{r.size_kb} KB</span>
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Dossier Previewer */}
        <div className="lg:col-span-2 rounded-2xl bg-slate-900/50 border border-slate-800/80 p-5 backdrop-blur-md flex flex-col h-[560px]">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3 mb-4 shrink-0">
            <span className="text-xs font-bold text-slate-300 flex items-center gap-2">
              <Eye className="w-4 h-4 text-cyan-400" />
              <span>{selectedReport ? selectedReport.filename : 'Dossier Preview'}</span>
            </span>
            {selectedReport && (
              <span className="text-[11px] font-mono text-slate-400">
                {selectedReport.size_kb} KB
              </span>
            )}
          </div>

          <div className="flex-1 overflow-y-auto bg-slate-950/80 rounded-xl p-4 border border-slate-800 font-mono text-xs text-slate-300 leading-relaxed whitespace-pre-wrap select-text">
            {selectedReport
              ? selectedReport.preview
              : 'Select any investigation report on the left to read its dossier intel.'}
          </div>
        </div>
      </div>
    </div>
  );
};
