import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronDown, Search, X } from 'lucide-react';
import type { Signal } from '../../types';
import { BusBadge, NormalStateBadge, StatusBadge } from './StatusBadge';

export function ExpectedSignalPicker({
  signals,
  value,
  onChange,
}: {
  signals: Signal[];
  value: number | null;
  onChange: (id: number | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const containerRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const selected = useMemo(
    () => (value !== null ? signals.find((s) => s.id === value) ?? null : null),
    [signals, value],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return signals;
    return signals.filter((s) => {
      const hay = [
        s.tag,
        s.plc_ref,
        s.description,
        s.address,
        s.wire_number,
        s.cabinet,
        s.module,
        s.channel,
        s.bus_node_address,
        s.normal_state,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
  }, [signals, query]);

  useEffect(() => {
    if (!open) return;
    const t = window.setTimeout(() => inputRef.current?.focus(), 20);
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      window.clearTimeout(t);
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const handleSelect = (id: number | null) => {
    onChange(id);
    setOpen(false);
    setQuery('');
  };

  return (
    <div ref={containerRef} className="relative flex-1 min-w-[240px]">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-left text-sm text-slate-100 hover:border-sky-500/60 focus:border-amber-500 focus:outline-none flex items-center justify-between gap-2 transition"
      >
        <div className="min-w-0 flex-1 truncate">
          {selected ? (
            <div className="flex flex-wrap items-center gap-2 truncate">
              <span className="font-bold text-white">{selected.tag}</span>
              {selected.plc_ref && (
                <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
                  {selected.plc_ref}
                </span>
              )}
              <span className="font-mono-ind text-xs text-sky-300">{selected.address || '-'}</span>
              <NormalStateBadge state={selected.normal_state} />
              <span className="text-xs text-slate-300 truncate">
                {selected.description || 'Sin comentario'}
              </span>
            </div>
          ) : (
            <span className="text-slate-300">— Modo libre (mostrar cualquier señal que cambie) —</span>
          )}
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {selected && (
            <span
              role="button"
              tabIndex={0}
              title="Volver a modo libre"
              onClick={(e) => {
                e.stopPropagation();
                handleSelect(null);
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.stopPropagation();
                  handleSelect(null);
                }
              }}
              className="p-1 rounded hover:bg-slate-800 text-slate-400 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </span>
          )}
          <ChevronDown className={`h-4 w-4 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`} />
        </div>
      </button>

      {open && (
        <div className="absolute left-0 right-0 mt-1.5 z-40 rounded-xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden">
          <div className="p-2 border-b border-slate-800 bg-slate-950/60 space-y-1.5">
            <div className="relative">
              <Search className="h-4 w-4 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Buscar por PLC.IN[X], comentario, tag, %I, hilo, ASi..."
                className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-900 pl-8 pr-8 text-xs text-white focus:border-amber-500 focus:outline-none"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery('')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                  title="Limpiar búsqueda"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
            <div className="flex items-center justify-between px-1 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              <span>Mostrando {filtered.length} de {signals.length} entradas</span>
              <span>ESC para cerrar</span>
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto divide-y divide-slate-800/70">
            <button
              type="button"
              onClick={() => handleSelect(null)}
              className={`w-full text-left px-3 py-2.5 text-xs font-semibold transition ${
                value === null
                  ? 'bg-sky-500/20 text-sky-200'
                  : 'text-slate-300 hover:bg-slate-800/50'
              }`}
            >
              — Modo libre (mostrar cualquier señal que cambie) —
            </button>

            {filtered.length === 0 ? (
              <div className="px-3 py-5 text-center text-xs text-slate-500">
                No hay entradas que coincidan con «{query}».
              </div>
            ) : (
              filtered.map((s) => {
                const isSel = s.id === value;
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => handleSelect(s.id)}
                    className={`w-full text-left px-3 py-2.5 transition space-y-0.5 ${
                      isSel
                        ? 'bg-amber-500/20 border-l-4 border-amber-400'
                        : 'hover:bg-slate-800/50'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-xs font-extrabold text-white">{s.tag}</span>
                        {s.plc_ref && (
                          <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
                            {s.plc_ref}
                          </span>
                        )}
                        <span className="font-mono-ind text-[11px] text-sky-300">{s.address || '-'}</span>
                        <NormalStateBadge state={s.normal_state} />
                        <BusBadge busType={s.bus_type} node={s.bus_node_address} />
                      </div>
                      <StatusBadge status={s.check_status} />
                    </div>
                    <div className="text-xs font-medium text-slate-200">
                      {s.description || <span className="italic text-slate-500">Sin comentario</span>}
                      {s.wire_number ? (
                        <span className="ml-2 text-[11px] font-mono-ind text-slate-400">
                          · Hilo {s.wire_number}
                        </span>
                      ) : null}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
