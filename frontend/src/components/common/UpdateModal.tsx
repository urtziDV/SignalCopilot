import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  CheckCircle2,
  Download,
  ExternalLink,
  RefreshCw,
  Rocket,
  X,
} from 'lucide-react';
import { api } from '../../api/client';
import type { UpdateStatus } from '../../types';

export function UpdateModal({
  open,
  status,
  onStatusChange,
  onClose,
}: {
  open: boolean;
  status: UpdateStatus | null;
  onStatusChange: (next: UpdateStatus) => void;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [restarting, setRestarting] = useState(false);

  // Poll backend progress while downloading
  useEffect(() => {
    if (!status || status.state !== 'downloading') return;
    const t = window.setInterval(async () => {
      try {
        const next = await api.getUpdateStatus();
        onStatusChange(next);
      } catch {
        // Ignore transient errors during polling
      }
    }, 500);
    return () => window.clearInterval(t);
  }, [status?.state, onStatusChange]);

  // Wait for server restart after applying update and auto-reload browser
  useEffect(() => {
    if (!restarting) return;
    let cancelled = false;
    const poll = window.setInterval(async () => {
      try {
        const res = await fetch('/api/health', { cache: 'no-store' });
        if (res.ok && !cancelled) {
          window.clearInterval(poll);
          window.location.reload();
        }
      } catch {
        // Still restarting
      }
    }, 800);
    return () => {
      cancelled = true;
      window.clearInterval(poll);
    };
  }, [restarting]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !restarting) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, restarting, onClose]);

  if (!open || !status) return null;

  const handleCheck = async () => {
    setBusy(true);
    try {
      onStatusChange(await api.checkUpdates(true));
    } finally {
      setBusy(false);
    }
  };

  const handleDownload = async () => {
    setBusy(true);
    try {
      onStatusChange(await api.downloadUpdate());
    } finally {
      setBusy(false);
    }
  };

  const handleApply = async () => {
    setBusy(true);
    try {
      const next = await api.applyUpdate();
      onStatusChange(next);
      setRestarting(true);
    } finally {
      setBusy(false);
    }
  };

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/75 p-4"
      onClick={restarting ? undefined : onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Actualizaciones de SignalCopilot"
    >
      <div
        className="w-full max-w-lg max-h-[calc(100vh-2rem)] overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 p-6 space-y-4 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
              <Rocket className="h-5 w-5 text-emerald-400" />
              Actualizaciones de SignalCopilot
            </h2>
            <p className="text-xs text-slate-400 font-mono-ind">
              Versión instalada: <b className="text-slate-200">v{status.current_version}</b> · Última en GitHub:{' '}
              <b className={status.update_available ? 'text-emerald-300' : 'text-slate-200'}>
                v{status.latest_version}
              </b>
            </p>
          </div>
          {!restarting && (
            <button
              onClick={onClose}
              aria-label="Cerrar actualizaciones"
              title="Cerrar (Esc)"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Status banner */}
        <div
          className={`rounded-xl border p-3 text-xs ${
            status.state === 'error'
              ? 'border-rose-500/40 bg-rose-950/30 text-rose-200'
              : status.state === 'ready' || status.update_available
                ? 'border-emerald-500/40 bg-emerald-950/30 text-emerald-200'
                : 'border-slate-700 bg-slate-950 text-slate-300'
          }`}
        >
          <div className="flex items-center gap-2 font-bold">
            {status.state === 'ready' ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
            ) : status.state === 'downloading' || restarting ? (
              <RefreshCw className="h-4 w-4 text-sky-400 animate-spin shrink-0" />
            ) : null}
            <span>{restarting ? 'Reiniciando SignalCopilot con la nueva versión...' : status.message || 'Listo.'}</span>
          </div>

          {status.state === 'downloading' && (
            <div className="mt-2.5 space-y-1">
              <div className="h-2.5 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-sky-400 transition-all duration-200"
                  style={{ width: `${status.progress_pct}%` }}
                />
              </div>
              <div className="text-[10px] font-mono-ind text-right text-sky-300">
                {status.progress_pct}%
              </div>
            </div>
          )}
        </div>

        {/* Release notes */}
        {status.release_notes && status.update_available && (
          <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 max-h-44 overflow-y-auto">
            <div className="text-[10px] font-bold uppercase text-slate-400 mb-1">
              Novedades — {status.release_name || `v${status.latest_version}`}
            </div>
            <pre className="whitespace-pre-wrap text-xs text-slate-200 font-sans">
              {status.release_notes}
            </pre>
          </div>
        )}

        <div className="text-[11px] text-slate-400">
          Tus proyectos, base de datos (<span className="font-mono-ind">signalcopilot.db</span>), fotos y esquemas PDF se conservan intactos al actualizar.
        </div>

        {/* Actions */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-800">
          <div className="flex items-center gap-2">
            <button
              onClick={handleCheck}
              disabled={busy || status.state === 'downloading' || restarting}
              className="min-h-[38px] px-3 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${status.state === 'checking' ? 'animate-spin' : ''}`} />
              Comprobar ahora
            </button>
            <a
              href={status.release_url}
              target="_blank"
              rel="noreferrer"
              className="min-h-[38px] px-3 flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-semibold text-sky-300"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              GitHub
            </a>
          </div>

          {status.state === 'ready' ? (
            <button
              onClick={handleApply}
              disabled={busy || restarting}
              className="min-h-[40px] px-4 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-extrabold text-xs flex items-center gap-1.5 disabled:opacity-50"
            >
              <Rocket className="h-4 w-4" />
              Instalar y reiniciar
            </button>
          ) : status.update_available ? (
            <button
              onClick={handleDownload}
              disabled={busy || status.state === 'downloading'}
              className="min-h-[40px] px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-extrabold text-xs flex items-center gap-1.5 disabled:opacity-50"
            >
              <Download className="h-4 w-4" />
              {status.state === 'downloading'
                ? `Descargando (${status.progress_pct}%)`
                : 'Descargar en segundo plano'}
            </button>
          ) : null}
        </div>
      </div>
    </div>,
    document.body,
  );
}
