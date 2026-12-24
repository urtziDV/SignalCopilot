import { useEffect } from 'react';
import { Camera, ExternalLink, X } from 'lucide-react';
import type { Signal } from '../../types';

export function PhotoEvidenceModal({
  signal,
  onClose,
}: {
  signal: Signal | null;
  onClose: () => void;
}) {
  useEffect(() => {
    if (!signal) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = previousOverflow;
    };
  }, [signal, onClose]);

  if (!signal?.photo_path) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Evidencia fotográfica de ${signal.tag}`}
      className="fixed inset-0 z-[70] flex items-center justify-center bg-black/80 p-3 sm:p-6"
      onClick={onClose}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 bg-slate-950 px-4 py-3 sm:px-5">
          <div className="flex min-w-0 items-start gap-2.5">
            <Camera className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-extrabold text-white">Evidencia fotográfica</h2>
                <span className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-extrabold text-emerald-300">
                  Foto subida
                </span>
              </div>
              <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-400">
                <span className="font-bold text-slate-200">{signal.tag}</span>
                <span className="font-mono-ind text-sky-300">{signal.address}</span>
                {signal.description && <span>{signal.description}</span>}
                {signal.checked_by && <span>· {signal.checked_by}</span>}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar evidencia"
            className="flex min-h-[40px] min-w-[40px] shrink-0 items-center justify-center rounded-lg text-slate-300 hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex min-h-0 flex-1 items-center justify-center overflow-auto bg-black/40 p-3 sm:p-5">
          <img
            src={signal.photo_path}
            alt={`Evidencia fotográfica de ${signal.tag}${signal.description ? `: ${signal.description}` : ''}`}
            className="max-h-[70vh] max-w-full rounded-lg object-contain shadow-2xl"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 bg-slate-950 px-4 py-3 text-[11px] text-slate-400 sm:px-5">
          <span>Pulsa fuera del visor o Esc para cerrar.</span>
          <a
            href={signal.photo_path}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 font-bold text-sky-300 hover:bg-sky-500/20"
          >
            <ExternalLink className="h-3.5 w-3.5" /> Abrir original
          </a>
        </div>
      </div>
    </div>
  );
}
