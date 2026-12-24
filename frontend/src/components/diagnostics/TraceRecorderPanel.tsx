import { useEffect, useRef, useState } from 'react';
import { Activity, Download, Pause, Play, Plus, Trash2 } from 'lucide-react';
import { useLiveStore, useProjectStore, useUiStore } from '../../store/stores';
import type { Signal } from '../../types';
import { SearchableSelect } from '../common/SearchableSelect';

const TRACE_COLORS = [
  '#38bdf8', // sky
  '#34d399', // emerald
  '#fbbf24', // amber
  '#f43f5e', // rose
  '#a78bfa', // violet
  '#fb923c', // orange
  '#22d3ee', // cyan
  '#e879f9', // fuchsia
];

interface SamplePoint {
  t: number; // ms since start
  values: Record<number, number>;
}

const MAX_SAMPLES = 300; // 30s at 10 Hz

export function TraceRecorderPanel() {
  const { signals } = useProjectStore();
  const { readings } = useLiveStore();
  const { showToast } = useUiStore();

  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [pickId, setPickId] = useState('');
  const [recording, setRecording] = useState(false);
  const [samples, setSamples] = useState<SamplePoint[]>([]);
  const startTsRef = useRef<number>(0);
  const readingsRef = useRef(readings);
  readingsRef.current = readings;

  useEffect(() => {
    if (!recording || selectedIds.length === 0) return;
    if (startTsRef.current === 0) startTsRef.current = Date.now();
    const id = window.setInterval(() => {
      const t = Date.now() - startTsRef.current;
      const vals: Record<number, number> = {};
      for (const sid of selectedIds) {
        const r = readingsRef.current[sid];
        if (!r) continue;
        if (r.io_type === 'AI' || r.io_type === 'AO') {
          vals[sid] = r.eng_value ?? r.raw_value ?? 0;
        } else {
          vals[sid] = r.bool_value ? 1 : 0;
        }
      }
      setSamples((prev) => {
        const next = [...prev, { t, values: vals }];
        return next.length > MAX_SAMPLES ? next.slice(next.length - MAX_SAMPLES) : next;
      });
    }, 100);
    return () => window.clearInterval(id);
  }, [recording, selectedIds]);

  const activeSignals: Signal[] = selectedIds
    .map((id) => signals.find((s) => s.id === id))
    .filter((s): s is Signal => Boolean(s));

  const handleAdd = () => {
    const id = Number(pickId);
    if (!id) return;
    if (selectedIds.includes(id)) {
      setPickId('');
      return;
    }
    if (selectedIds.length >= 8) {
      showToast('Máximo 8 canales simultáneos en el osciloscopio', 'warn');
      return;
    }
    setSelectedIds((prev) => [...prev, id]);
    setPickId('');
  };

  const handleRemove = (id: number) => {
    setSelectedIds((prev) => prev.filter((x) => x !== id));
  };

  const handleClear = () => {
    setSamples([]);
    startTsRef.current = Date.now();
  };

  const handleExportCsv = () => {
    if (samples.length === 0) return;
    const headers = ['time_ms', ...activeSignals.map((s) => s.tag)];
    const lines = [headers.join(',')];
    for (const pt of samples) {
      lines.push([pt.t, ...activeSignals.map((s) => pt.values[s.id] ?? '')].join(','));
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `SignalCopilot_Trace_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('Traza CSV exportada', 'ok');
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-extrabold text-white flex items-center gap-2">
              <Activity className="h-4 w-4 text-sky-400" />
              Osciloscopio / Grabador de señales (Trace · 10 Hz · hasta 30 s)
            </div>
            <div className="text-xs text-slate-400">
              Selecciona hasta 8 señales digitales o analógicas para capturar microcortes, secuencias y picos en vivo.
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={selectedIds.length === 0}
              onClick={() => {
                if (!recording && samples.length === 0) startTsRef.current = Date.now();
                setRecording((r) => !r);
              }}
              className={`min-h-[38px] px-4 rounded-xl text-xs font-extrabold flex items-center gap-1.5 disabled:opacity-40 ${
                recording
                  ? 'bg-rose-600 hover:bg-rose-500 text-white'
                  : 'bg-amber-500 hover:bg-amber-400 text-slate-950'
              }`}
            >
              {recording ? (
                <>
                  <Pause className="h-4 w-4" /> Pausar ({samples.length} pts)
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" /> Grabar
                </>
              )}
            </button>
            <button
              type="button"
              onClick={handleClear}
              className="min-h-[38px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5"
            >
              <Trash2 className="h-3.5 w-3.5" /> Limpiar
            </button>
            <button
              type="button"
              disabled={samples.length === 0}
              onClick={handleExportCsv}
              className="hidden md:flex min-h-[38px] px-3 rounded-xl border border-sky-500/40 bg-sky-500/15 hover:bg-sky-500/25 disabled:opacity-40 text-xs font-bold text-sky-300 items-center gap-1.5"
            >
              <Download className="h-3.5 w-3.5" /> Exportar CSV
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2 max-w-xl">
          <SearchableSelect
            value={pickId}
            onChange={(val) => setPickId(val)}
            options={[
              { value: '', label: 'Añadir canal al osciloscopio...' },
              ...signals
                .filter((s) => !selectedIds.includes(s.id))
                .map((s) => ({
                  value: String(s.id),
                  label: `${s.tag} ${s.plc_ref ? `[${s.plc_ref}]` : ''} (${s.io_type} · ${s.address})`,
                  sublabel: s.description || undefined,
                  keywords: [s.tag, s.plc_ref, s.address, s.description].filter(Boolean).join(' '),
                })),
            ]}
            searchPlaceholder="Buscar tag, PLC.IN[X], %I, %IW..."
            className="flex-1 min-w-0"
            buttonClassName="min-h-[40px] px-3 text-xs font-bold"
            ariaLabel="Añadir canal al trace"
          />
          <button
            type="button"
            disabled={!pickId}
            onClick={handleAdd}
            className="min-h-[40px] px-3 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-40 text-slate-950 text-xs font-extrabold flex items-center gap-1"
          >
            <Plus className="h-4 w-4" /> Añadir
          </button>
        </div>
      </div>

      {/* Tracks */}
      {activeSignals.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">
          Añade una o más señales arriba y pulsa <b>Grabar</b> para iniciar la captura en tiempo real.
        </div>
      ) : (
        <div className="space-y-2.5">
          {activeSignals.map((sig, idx) => {
            const color = TRACE_COLORS[idx % TRACE_COLORS.length];
            const isAnalog = sig.io_type === 'AI' || sig.io_type === 'AO';
            const series = samples.map((pt) => pt.values[sig.id]).filter((v): v is number => v !== undefined);
            const curVal = series.length > 0 ? series[series.length - 1] : null;
            const minV = isAnalog ? Math.min(sig.eng_min, ...(series.length ? series : [0])) : 0;
            const maxV = isAnalog ? Math.max(sig.eng_max, ...(series.length ? series : [100]), minV + 1) : 1;

            const w = 900;
            const h = 64;
            const padY = 8;
            let dPath = '';
            if (samples.length > 1) {
              samples.forEach((pt, i) => {
                const v = pt.values[sig.id];
                if (v === undefined) return;
                const x = (i / Math.max(1, samples.length - 1)) * w;
                const norm = isAnalog ? (v - minV) / (maxV - minV) : v ? 1 : 0;
                const y = h - padY - Math.max(0, Math.min(1, norm)) * (h - padY * 2);
                if (!dPath) {
                  dPath = `M ${x.toFixed(1)} ${y.toFixed(1)}`;
                } else if (!isAnalog) {
                  // Step waveform for digital signals
                  const prevYMatch = dPath.match(/(-?\d+(?:\.\d+)?)$/);
                  const prevY = prevYMatch ? prevYMatch[1] : y.toFixed(1);
                  dPath += ` L ${x.toFixed(1)} ${prevY} L ${x.toFixed(1)} ${y.toFixed(1)}`;
                } else {
                  dPath += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
                }
              });
            }

            return (
              <div key={sig.id} className="rounded-xl border border-slate-800 bg-slate-900 p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="h-3 w-3 rounded-full shrink-0" style={{ backgroundColor: color }} />
                    <span className="font-mono-ind font-extrabold text-white">{sig.tag}</span>
                    {sig.plc_ref && (
                      <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0 font-mono-ind text-[10px] font-extrabold text-violet-300">
                        {sig.plc_ref}
                      </span>
                    )}
                    <span className="font-mono-ind text-sky-300">{sig.address}</span>
                    <span className="text-slate-400 truncate">{sig.description}</span>
                  </div>
                  <div className="flex items-center gap-2 font-mono-ind">
                    <span className="font-bold text-slate-200">
                      {curVal === null
                        ? '—'
                        : isAnalog
                          ? `${curVal.toFixed(2)} ${sig.eng_unit}`
                          : curVal
                            ? '1 (ON)'
                            : '0 (OFF)'}
                    </span>
                    <button
                      type="button"
                      onClick={() => handleRemove(sig.id)}
                      className="p-1 text-slate-500 hover:text-rose-400"
                      title="Quitar canal"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-1">
                  <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-[56px]" preserveAspectRatio="none">
                    <line x1="0" y1={h / 2} x2={w} y2={h / 2} stroke="#334155" strokeDasharray="4 4" strokeWidth="1" />
                    {dPath && (
                      <path
                        d={dPath}
                        fill="none"
                        stroke={color}
                        strokeWidth="2.5"
                        strokeLinejoin="round"
                      />
                    )}
                  </svg>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
