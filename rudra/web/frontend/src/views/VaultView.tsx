import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Lock, Unlock, Eye, EyeOff, Copy, Check, Trash2, Upload, Plus, X,
  Image, FileText, Film, Key, StickyNote, Download, Shield, RefreshCw,
  ChevronDown, Search, FolderLock
} from 'lucide-react';

interface VaultItem {
  id: string;
  name: string;
  type: 'secret' | 'note' | 'media' | 'document';
  category: string;
  mime_type: string;
  size_bytes: number;
  tags: string[];
  created_at: string;
  updated_at: string;
  preview: string;
}

interface VaultStatus {
  initialized: boolean;
  unlocked: boolean;
  total_items: number;
  storage_mb: number;
  storage_bytes: number;
}

type FilterTab = 'all' | 'media' | 'document' | 'note' | 'secret';

const API = '/api/vault';

async function apiPost(path: string, body: object) {
  const r = await fetch(API + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    const err = await r.json().catch(() => ({ detail: r.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return r.json();
}

async function apiGet(path: string) {
  const r = await fetch(API + path);
  if (!r.ok) throw new Error(r.statusText);
  return r.json();
}

async function apiDelete(path: string) {
  const r = await fetch(API + path, { method: 'DELETE' });
  if (!r.ok) throw new Error(r.statusText);
  return r.json();
}

function formatBytes(b: number) {
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
  return `${(b / (1024 * 1024)).toFixed(2)} MB`;
}

const TYPE_ICONS: Record<string, React.ReactNode> = {
  media: <Image size={14} />,
  document: <FileText size={14} />,
  note: <StickyNote size={14} />,
  secret: <Key size={14} />,
};

const TYPE_COLORS: Record<string, string> = {
  media: 'text-purple-400 bg-purple-400/10',
  document: 'text-blue-400 bg-blue-400/10',
  note: 'text-yellow-400 bg-yellow-400/10',
  secret: 'text-green-400 bg-green-400/10',
};

function LockScreen({ onUnlock, onInit }: { onUnlock: () => void; onInit: () => void }) {
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [mode, setMode] = useState<'unlock' | 'init'>('unlock');
  const [confirm, setConfirm] = useState('');

  useEffect(() => {
    apiGet('/status').then(s => {
      setMode(s.initialized ? 'unlock' : 'init');
    }).catch(() => setMode('init'));
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (mode === 'init') {
        if (password !== confirm) { setError('Passwords do not match.'); setLoading(false); return; }
        if (password.length < 6) { setError('Password must be at least 6 characters.'); setLoading(false); return; }
        await apiPost('/init', { password });
        onInit();
      } else {
        await apiPost('/unlock', { password });
        onUnlock();
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex items-center justify-center h-full min-h-[500px]">
      <div className="w-full max-w-sm">
        <div className="flex justify-center mb-6">
          <div className="w-20 h-20 rounded-full bg-cyan-500/10 border-2 border-cyan-500/30 flex items-center justify-center">
            <FolderLock size={36} className="text-cyan-400" />
          </div>
        </div>
        <h2 className="text-center text-xl font-bold text-white mb-1">
          {mode === 'init' ? '🔐 Initialize Secret Safe' : '🔐 Unlock Secret Safe'}
        </h2>
        <p className="text-center text-xs text-zinc-500 mb-6">
          {mode === 'init'
            ? 'Create a master password to protect your encrypted locker.'
            : 'Enter your master password to access your encrypted safe.'}
        </p>
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="relative">
            <input
              type={showPw ? 'text' : 'password'}
              placeholder="Master Password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              className="w-full bg-zinc-900 border border-zinc-700 text-white rounded-lg px-4 py-3 pr-10 text-sm focus:outline-none focus:border-cyan-500 placeholder-zinc-500"
              autoFocus
            />
            <button type="button" onClick={() => setShowPw(v => !v)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-300">
              {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {mode === 'init' && (
            <input type={showPw ? 'text' : 'password'} placeholder="Confirm Password"
              value={confirm} onChange={e => setConfirm(e.target.value)}
              className="w-full bg-zinc-900 border border-zinc-700 text-white rounded-lg px-4 py-3 text-sm focus:outline-none focus:border-cyan-500 placeholder-zinc-500" />
          )}
          {error && <p className="text-red-400 text-xs text-center">{error}</p>}
          <button type="submit" disabled={loading || !password}
            className="w-full py-3 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-sm font-semibold disabled:opacity-40 transition-colors">
            {loading ? 'Processing…' : mode === 'init' ? 'Initialize & Unlock' : 'Unlock Safe'}
          </button>
        </form>
      </div>
    </div>
  );
}

function MediaViewer({ item, onClose }: { item: VaultItem; onClose: () => void }) {
  const blobUrl = `${API}/blob/${item.id}`;
  const isVideo = item.mime_type.startsWith('video/') || item.mime_type.startsWith('audio/');
  const isImage = item.mime_type.startsWith('image/');
  return (
    <div className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center" onClick={onClose}>
      <button className="absolute top-4 right-4 text-zinc-400 hover:text-white bg-zinc-800 rounded-full p-2" onClick={onClose}>
        <X size={18} />
      </button>
      <div className="max-w-4xl max-h-[85vh] p-2" onClick={e => e.stopPropagation()}>
        <p className="text-zinc-400 text-xs mb-2 text-center">{item.name}</p>
        {isImage && <img src={blobUrl} alt={item.name} className="max-w-full max-h-[80vh] rounded-lg object-contain" />}
        {isVideo && <video src={blobUrl} controls autoPlay className="max-w-full max-h-[80vh] rounded-lg" />}
        {!isImage && !isVideo && (
          <div className="text-center text-zinc-400 p-8">
            <FileText size={48} className="mx-auto mb-3 opacity-40" />
            <p>Preview not available for this file type.</p>
          </div>
        )}
      </div>
    </div>
  );
}

function NoteModal({ item, onClose, onSaved }: { item?: VaultItem | null; onClose: () => void; onSaved: () => void }) {
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (item) {
      setTitle(item.name);
      apiGet(`/note/${item.id}`).then(r => setContent(r.content)).catch(() => {});
    }
  }, [item]);

  const save = async () => {
    if (!title.trim() || !content.trim()) { setError('Title and content required.'); return; }
    setLoading(true); setError('');
    try {
      await apiPost('/note', { title, content, tags: ['note'] });
      onSaved(); onClose();
    } catch (err: any) { setError(err.message); } finally { setLoading(false); }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl w-full max-w-2xl shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-4 border-b border-zinc-800">
          <h3 className="text-white font-semibold flex items-center gap-2">
            <StickyNote size={16} className="text-yellow-400" />
            {item ? 'Edit Note' : 'New Secure Note'}
          </h3>
          <button onClick={onClose} className="text-zinc-500 hover:text-zinc-300"><X size={16} /></button>
        </div>
        <div className="p-5 space-y-3">
          <input type="text" placeholder="Note Title…" value={title} onChange={e => setTitle(e.target.value)}
            className="w-full bg-zinc-800 border border-zinc-700 text-white rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-yellow-500 placeholder-zinc-500" />
          <textarea placeholder="Write your confidential note here…" value={content} onChange={e => setContent(e.target.value)}
            rows={12} className="w-full bg-zinc-800 border border-zinc-700 text-white rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-yellow-500 placeholder-zinc-500 resize-none font-mono" />
          {error && <p className="text-red-400 text-xs">{error}</p>}
          <div className="flex justify-end gap-2">
            <button onClick={onClose} className="px-4 py-2 text-sm text-zinc-400 hover:text-zinc-200">Cancel</button>
            <button onClick={save} disabled={loading}
              className="px-4 py-2 text-sm bg-yellow-600 hover:bg-yellow-500 text-white rounded-lg font-medium disabled:opacity-40">
              {loading ? 'Saving…' : 'Encrypt & Save'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function SecretModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState('');
  const [value, setValue] = useState('');
  const [category, setCategory] = useState('api_key');
  const [showVal, setShowVal] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const save = async () => {
    if (!name.trim() || !value.trim()) { setError('Name and value required.'); return; }
    setLoading(true); setError('');
    try {
      await apiPost('/secret', { name, value, category, tags: [category] });
      onSaved(); onClose();
    } catch (err: any) { setError(err.message); } finally { setLoading(false); }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-zinc-900 border border-zinc-700 rounded-xl w-full max-w-md shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-4 border-b border-zinc-800">
          <h3 className="text-white font-semibold flex items-center gap-2"><Key size={16} className="text-green-400" /> New Secret / Credential</h3>
          <button onClick={onClose} className="text-zinc-500 hover:text-zinc-300"><X size={16} /></button>
        </div>
        <div className="p-5 space-y-3">
          <input type="text" placeholder="Key name (e.g. OPENAI_API_KEY)" value={name} onChange={e => setName(e.target.value)}
            className="w-full bg-zinc-800 border border-zinc-700 text-white rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-green-500 placeholder-zinc-500 font-mono" />
          <div className="relative">
            <input type={showVal ? 'text' : 'password'} placeholder="Secret value…" value={value} onChange={e => setValue(e.target.value)}
              className="w-full bg-zinc-800 border border-zinc-700 text-white rounded-lg px-4 py-2 pr-10 text-sm focus:outline-none focus:border-green-500 placeholder-zinc-500 font-mono" />
            <button type="button" onClick={() => setShowVal(v => !v)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-300">
              {showVal ? <EyeOff size={14} /> : <Eye size={14} />}
            </button>
          </div>
          <select value={category} onChange={e => setCategory(e.target.value)}
            className="w-full bg-zinc-800 border border-zinc-700 text-zinc-300 rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-green-500">
            <option value="api_key">API Key</option>
            <option value="token">Token / Bearer</option>
            <option value="password">Password</option>
            <option value="ssh_key">SSH Private Key</option>
            <option value="database">Database Credentials</option>
            <option value="custom">Custom</option>
          </select>
          {error && <p className="text-red-400 text-xs">{error}</p>}
          <div className="flex justify-end gap-2">
            <button onClick={onClose} className="px-4 py-2 text-sm text-zinc-400 hover:text-zinc-200">Cancel</button>
            <button onClick={save} disabled={loading}
              className="px-4 py-2 text-sm bg-green-700 hover:bg-green-600 text-white rounded-lg font-medium disabled:opacity-40">
              {loading ? 'Saving…' : 'Encrypt & Save'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function ItemCard({ item, onPreview, onDelete }: { item: VaultItem; onPreview: (i: VaultItem) => void; onDelete: (i: VaultItem) => void }) {
  const [copied, setCopied] = useState(false);
  const [revealed, setRevealed] = useState<string | null>(null);
  const colorClass = TYPE_COLORS[item.type] || 'text-zinc-400 bg-zinc-800';
  const canPreview = item.mime_type.startsWith('image/') || item.mime_type.startsWith('video/');

  const handleCopy = async () => {
    try {
      const r = await apiGet(`/secret/${item.id}`);
      await navigator.clipboard.writeText(r.value);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {}
  };

  const handleReveal = async () => {
    if (revealed) { setRevealed(null); return; }
    try {
      const r = await apiGet(`/secret/${item.id}`);
      setRevealed(r.value);
      setTimeout(() => setRevealed(null), 10000);
    } catch {}
  };

  return (
    <div className="group bg-zinc-900 border border-zinc-800 hover:border-zinc-600 rounded-xl p-4 transition-all">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0">
          <div className={`flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center ${colorClass}`}>
            {TYPE_ICONS[item.type]}
          </div>
          <div className="min-w-0">
            <p className="text-white text-sm font-medium truncate">{item.name}</p>
            <p className="text-zinc-500 text-xs mt-0.5">{formatBytes(item.size_bytes)} · {item.created_at}</p>
            {item.type === 'secret' && (
              <p className="text-zinc-600 font-mono text-xs mt-1">
                {revealed ? <span className="text-green-400">{revealed}</span> : '••••••••••••••••'}
              </p>
            )}
            {item.type !== 'secret' && <p className="text-zinc-600 text-xs mt-1 truncate">{item.preview}</p>}
          </div>
        </div>
        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0">
          {(canPreview || item.type === 'note') && (
            <button onClick={() => onPreview(item)} title="Preview"
              className="p-1.5 text-zinc-400 hover:text-cyan-400 hover:bg-cyan-400/10 rounded-lg transition-colors">
              <Eye size={14} />
            </button>
          )}
          {item.type === 'secret' && (
            <>
              <button onClick={handleReveal} title={revealed ? 'Hide' : 'Reveal'}
                className="p-1.5 text-zinc-400 hover:text-green-400 hover:bg-green-400/10 rounded-lg transition-colors">
                {revealed ? <EyeOff size={14} /> : <Eye size={14} />}
              </button>
              <button onClick={handleCopy} title="Copy"
                className="p-1.5 text-zinc-400 hover:text-cyan-400 hover:bg-cyan-400/10 rounded-lg transition-colors">
                {copied ? <Check size={14} className="text-green-400" /> : <Copy size={14} />}
              </button>
            </>
          )}
          {(item.type === 'media' || item.type === 'document') && (
            <a href={`${API}/download/${item.id}`} download={item.name} title="Download"
              className="p-1.5 text-zinc-400 hover:text-blue-400 hover:bg-blue-400/10 rounded-lg transition-colors">
              <Download size={14} />
            </a>
          )}
          <button onClick={() => onDelete(item)} title="Delete"
            className="p-1.5 text-zinc-400 hover:text-red-400 hover:bg-red-400/10 rounded-lg transition-colors">
            <Trash2 size={14} />
          </button>
        </div>
      </div>
    </div>
  );
}

function DropZone({ onUploaded }: { onUploaded: () => void }) {
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  const upload = async (file: File) => {
    setUploading(true); setError('');
    try {
      const fd = new FormData();
      fd.append('file', file);
      const r = await fetch(`${API}/upload`, { method: 'POST', body: fd });
      if (!r.ok) { const err = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(err.detail); }
      onUploaded();
    } catch (err: any) { setError(err.message); } finally { setUploading(false); }
  };

  const onDrop = useCallback(async (e: React.DragEvent) => {
    e.preventDefault(); setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) await upload(file);
  }, []);

  return (
    <div
      onDragEnter={e => { e.preventDefault(); setDragging(true); }}
      onDragOver={e => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      onClick={() => inputRef.current?.click()}
      className={`border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all
        ${dragging ? 'border-cyan-400 bg-cyan-400/5 scale-[1.01]' : 'border-zinc-700 hover:border-zinc-500'}
        ${uploading ? 'opacity-60 pointer-events-none' : ''}`}
    >
      <input ref={inputRef} type="file" className="hidden"
        onChange={async e => { const file = e.target.files?.[0]; if (file) await upload(file); e.target.value = ''; }} />
      <Upload size={24} className={`mx-auto mb-2 ${dragging ? 'text-cyan-400' : 'text-zinc-600'}`} />
      <p className="text-sm text-zinc-400">
        {uploading ? 'Encrypting & uploading…' : 'Drop any file here, or click to browse'}
      </p>
      <p className="text-xs text-zinc-600 mt-1">Images, videos, documents, archives — all encrypted instantly</p>
      {error && <p className="text-red-400 text-xs mt-2">{error}</p>}
    </div>
  );
}

export const VaultView: React.FC = () => {
  const [status, setStatus] = useState<VaultStatus | null>(null);
  const [items, setItems] = useState<VaultItem[]>([]);
  const [filter, setFilter] = useState<FilterTab>('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [previewItem, setPreviewItem] = useState<VaultItem | null>(null);
  const [noteModal, setNoteModal] = useState<{ open: boolean; item?: VaultItem | null }>({ open: false });
  const [secretModal, setSecretModal] = useState(false);
  const [addMenuOpen, setAddMenuOpen] = useState(false);

  const fetchStatus = async () => {
    try { const s = await apiGet('/status'); setStatus(s); } catch {}
  };

  const fetchItems = async () => {
    setLoading(true);
    try {
      const data = await apiGet('/items' + (filter !== 'all' ? `?type=${filter}` : ''));
      setItems(Array.isArray(data) ? data : []);
    } catch { setItems([]); } finally { setLoading(false); }
  };

  useEffect(() => { fetchStatus(); }, []);
  useEffect(() => { if (status?.unlocked) fetchItems(); }, [status, filter]);

  const handleUnlock = () => { setStatus(s => s ? { ...s, unlocked: true } : s); fetchStatus().then(() => fetchItems()); };
  const handleInit = () => { setStatus(s => s ? { ...s, initialized: true, unlocked: true } : s); fetchStatus().then(() => fetchItems()); };
  const handleLock = async () => { await apiPost('/lock', {}); setStatus(s => s ? { ...s, unlocked: false } : s); setItems([]); };
  const handleDelete = async (item: VaultItem) => {
    if (!confirm(`Permanently delete '${item.name}' from the safe?`)) return;
    try { await apiDelete(`/item/${item.id}`); fetchItems(); fetchStatus(); } catch {}
  };
  const handlePreview = (item: VaultItem) => {
    if (item.type === 'note') setNoteModal({ open: true, item });
    else setPreviewItem(item);
  };

  const filtered = items.filter(item =>
    item.name.toLowerCase().includes(search.toLowerCase()) ||
    item.tags.some(t => t.toLowerCase().includes(search.toLowerCase()))
  );

  const countByType = (t: string) => items.filter(i => i.type === t).length;

  if (!status) {
    return (
      <div className="flex items-center justify-center h-full text-zinc-500">
        <RefreshCw size={20} className="animate-spin mr-2" /> Loading vault…
      </div>
    );
  }

  if (!status.unlocked) {
    return <LockScreen onUnlock={handleUnlock} onInit={handleInit} />;
  }

  return (
    <div className="flex flex-col h-full gap-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-cyan-500/15 border border-cyan-500/20 flex items-center justify-center">
            <FolderLock size={18} className="text-cyan-400" />
          </div>
          <div>
            <h2 className="text-white font-semibold text-sm">Secret Safe</h2>
            <p className="text-zinc-500 text-xs">{items.length} items · {status.storage_mb} MB encrypted</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative">
            <button onClick={() => setAddMenuOpen(v => !v)}
              className="flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-cyan-600 hover:bg-cyan-500 text-white rounded-lg transition-colors">
              <Plus size={14} /> Add Item <ChevronDown size={12} />
            </button>
            {addMenuOpen && (
              <div className="absolute right-0 top-full mt-1 z-30 bg-zinc-900 border border-zinc-700 rounded-xl shadow-2xl w-44 py-1">
                {[
                  { icon: <StickyNote size={13} />, label: 'Secure Note', onClick: () => { setNoteModal({ open: true, item: null }); setAddMenuOpen(false); } },
                  { icon: <Key size={13} />, label: 'API Key / Secret', onClick: () => { setSecretModal(true); setAddMenuOpen(false); } },
                ].map((opt, i) => (
                  <button key={i} onClick={opt.onClick}
                    className="w-full flex items-center gap-2 px-3 py-2 text-xs text-zinc-300 hover:bg-zinc-800 hover:text-white transition-colors">
                    <span className="text-zinc-500">{opt.icon}</span>{opt.label}
                  </button>
                ))}
              </div>
            )}
          </div>
          <button onClick={handleLock}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-zinc-400 hover:text-red-400 border border-zinc-700 hover:border-red-500/40 rounded-lg transition-colors">
            <Lock size={14} /> Lock
          </button>
          <button onClick={fetchItems} title="Refresh"
            className="p-2 text-zinc-500 hover:text-zinc-300 border border-zinc-700 hover:border-zinc-600 rounded-lg transition-colors">
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {/* Stats Row */}
      <div className="grid grid-cols-4 gap-2">
        {[
          { label: 'Media', count: countByType('media'), icon: <Image size={14} />, color: 'text-purple-400' },
          { label: 'Docs', count: countByType('document'), icon: <FileText size={14} />, color: 'text-blue-400' },
          { label: 'Notes', count: countByType('note'), icon: <StickyNote size={14} />, color: 'text-yellow-400' },
          { label: 'Secrets', count: countByType('secret'), icon: <Key size={14} />, color: 'text-green-400' },
        ].map(stat => (
          <div key={stat.label} className="bg-zinc-900 border border-zinc-800 rounded-xl p-3 flex items-center gap-2">
            <span className={stat.color}>{stat.icon}</span>
            <div>
              <p className="text-white text-base font-bold leading-none">{stat.count}</p>
              <p className="text-zinc-600 text-xs">{stat.label}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Drop Zone */}
      <DropZone onUploaded={() => { fetchItems(); fetchStatus(); }} />

      {/* Filter Tabs + Search */}
      <div className="flex items-center gap-2 flex-wrap">
        <div className="flex bg-zinc-900 border border-zinc-800 rounded-lg p-0.5 gap-0.5">
          {(['all', 'media', 'document', 'note', 'secret'] as FilterTab[]).map(t => (
            <button key={t} onClick={() => setFilter(t)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md capitalize transition-colors ${
                filter === t ? 'bg-cyan-600 text-white' : 'text-zinc-500 hover:text-zinc-300'}`}>
              {t === 'all' ? '⊞ All' : t === 'media' ? '🖼️ Media' : t === 'document' ? '📄 Docs' : t === 'note' ? '📝 Notes' : '🔑 Secrets'}
            </button>
          ))}
        </div>
        <div className="relative flex-1 min-w-[160px]">
          <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-600" />
          <input type="text" placeholder="Search items…" value={search} onChange={e => setSearch(e.target.value)}
            className="w-full bg-zinc-900 border border-zinc-800 text-zinc-300 rounded-lg pl-8 pr-3 py-2 text-xs focus:outline-none focus:border-cyan-600 placeholder-zinc-600" />
        </div>
      </div>

      {/* Items Grid */}
      <div className="flex-1 overflow-y-auto">
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-40 text-zinc-600">
            <Shield size={32} className="mb-2 opacity-30" />
            <p className="text-sm">{search ? 'No items match your search.' : 'This section is empty. Drop a file above to get started.'}</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {filtered.map(item => (
              <ItemCard key={item.id} item={item} onPreview={handlePreview} onDelete={handleDelete} />
            ))}
          </div>
        )}
      </div>

      {previewItem && <MediaViewer item={previewItem} onClose={() => setPreviewItem(null)} />}
      {noteModal.open && <NoteModal item={noteModal.item} onClose={() => setNoteModal({ open: false })} onSaved={() => { fetchItems(); fetchStatus(); }} />}
      {secretModal && <SecretModal onClose={() => setSecretModal(false)} onSaved={() => { fetchItems(); fetchStatus(); }} />}
      {addMenuOpen && <div className="fixed inset-0 z-20" onClick={() => setAddMenuOpen(false)} />}
    </div>
  );
};
