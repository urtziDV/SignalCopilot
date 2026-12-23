import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Play,
  Plus,
  RefreshCw,
  Square,
  Timer,
  Trash2,
  XCircle,
} from 'lucide-react';
import { SearchableSelect } from '../common/SearchableSelect';
import { useLiveStore, useProjectStore, useUiStore } from '../../store/stores';
import { useI18n } from '../../i18n';

type HandshakeStatus = 'OK' | 'OUT_OF_ORDER' | 'EXTRA' | 'TIMEOUT';

interface HandshakeEvent {
  id: number;
  ts: number;
  signalId: number;
  tag: string;
  status: HandshakeStatus;
  deltaMs: number;
  message: string;
}

const TYPICAL_KEYWORDS = [
  'handshake',
  'robot',
  'ready',
  'cycle',
  'start',
  'enable',
  'motor',
  'error',
  'fault',
  'sync',
  'home',
  'busy',
  'listo',
  'marcha',
  'arranque',
  'permiso',
];

function statusStyle(status: HandshakeStatus): string {
  if (status === 'OK') return 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300';
  if (status === 'TIMEOUT') return 'border-rose-500/50 bg-rose-500/10 text-rose-300';
  return 'border-amber-500/50 bg-amber-500/10 text-amber-300';
}

export function HandshakeMonitorPanel() {
  const { t } = useI18n();
  const { activeProjectId, signals, projects } = useProjectStore();
  const activeProject = projects.find((p) => p.id === activeProjectId);
  const { readings } = useLiveStore();
  const { showToast } = useUiStore();
  const [watchIds, setWatchIds] = useState<number[]>([]);
  const [pendingId, setPendingId] = useState<number | null>(null);
  const [timeoutMs, setTimeoutMs] = useState(3000);
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState<HandshakeEvent[]>([]);
  const [progress, setProgress] = useState({ expected: 0, lastStepAt: 0, startedAt: 0 });
  const demoInitRef = useRef<number | null>(null);
  const monitorRef = useRef({
    prev: {} as Record<number, boolean | null | undefined>,
    expected: 0,
    lastStep: 0,
    timeoutLogged: false,
    startedAt: 0,
    seq: 0,
  });

  const signalById = useMemo(() => new Map(signals.map((s) => [s.id, s])), [signals]);
  const ioSignals = useMemo(
    () => signals.filter((s) => s.io_type === 'DI' || s.io_type === 'DO'),
    [signals],
  );

  useEffect(() => {
    if (activeProjectId) {
      setWatchIds([]);
      setEvents([]);
      setRunning(false);
      setPendingId(null);
    }
  }, [activeProjectId]);

  useEffect(() => {
    if (!activeProjectId || !activeProject) return;
    if (demoInitRef.current === activeProjectId) return;
    if (!activeProject.name.toLowerCase().includes('demo')) return;
    const byTag = new Map(signals.map((s) => [s.tag, s.id]));
    const tags = ['DO_Robot_Enable', 'DI_Robot_Ready', 'DO_Robot_Start', 'DI_Robot_CycleDone'];
    const ids = tags.map((tag) => byTag.get(tag)).filter((id): id is number => typeof id === 'number');
    if (ids.length === tags.length) {
      setWatchIds((prev) => (prev.length > 0 ? prev : ids));
      demoInitRef.current = activeProjectId;
    }
  }, [activeProjectId, activeProject, signals]);

  const addWatch = (id: number) => {
    if (!id) return;
    if (watchIds.includes(id)) {
      showToast('Esa señal ya está en la secuencia', 'info');
      return;
    }
    if (watchIds.length >= 16) {
      showToast('Máximo 16 señales por secuencia', 'warn');
      return;
    }
    setWatchIds((prev) => [...prev, id]);
    setPendingId(null);
  };

  const removeWatch = (id: number) => {
    if (running) return;
    setWatchIds((prev) => prev.filter((x) => x !== id));
  };

  const moveWatch = (idx: number, dir: -1 | 1) => {
    if (running) return;
    setWatchIds((prev) => {
      const next = [...prev];
      const j = idx + dir;
      if (j < 0 || j >= next.length) return prev;
      [next[idx], next[j]] = [next[j], next[idx]];
      return next;
    });
  };

  const addTypical = () => {
    if (running) return;
    const found = ioSignals
      .filter((s) => {
        const text = `${s.tag} ${s.description}`.toLowerCase();
        return TYPICAL_KEYWORDS.some((k) => text.includes(k));
      })
      .filter((s) => !watchIds.includes(s.id))
      .sort((a, b) => (a.plc_ref || '').localeCompare(b.plc_ref || '', undefined, { numeric: true }))
      .slice(0, 8);
    if (found.length === 0) {
      showToast('No se encontraron señales típicas de handshake', 'info');
      return;
    }
    setWatchIds((prev) => [...prev, ...found.map((s) => s.id)]);
    showToast(`${found.length} señales añadidas; reordénalas según la secuencia esperada`, 'info');
  };

  const start = () => {
    if (watchIds.length === 0) {
      showToast('Añade al menos una señal a la secuencia', 'warn');
      return;
    }
    const now = Date.now();
    const prev: Record<number, boolean | null | undefined> = {};
    watchIds.forEach((id) => {
      prev[id] = readings[id]?.bool_value ?? undefined;
    });
    monitorRef.current = {
      prev,
      expected: 0,
      lastStep: now,
      timeoutLogged: false,
      startedAt: now,
      seq: now,
    };
    setEvents([]);
    setProgress({ expected: 0, lastStepAt: now, startedAt: now });
    setRunning(true);
    showToast('Monitor de handshake iniciado', 'info');
  };

  const stop = () => setRunning(false);

  useEffect(() => {
    if (!running) return;
    const m = monitorRef.current;
    const now = Date.now();
    const added: HandshakeEvent[] = [];
    watchIds.forEach((id, idx) => {
      const val = readings[id]?.bool_value;
      if (val === undefined || val === null) return;
      const prev = m.prev[id];
      if (prev === false && val === true) {
        const delta = now - m.lastStep;
        const tag = signalById.get(id)?.tag ?? String(id);
        let status: HandshakeStatus;
        let message: string;
        if (m.expected < watchIds.length && idx === m.expected) {
          status = 'OK';
          message = `Paso ${m.expected + 1}/${watchIds.length} correcto (${delta} ms)`;
          m.expected += 1;
        } else if (m.expected < watchIds.length && idx > m.expected) {
          status = 'OUT_OF_ORDER';
          const expectedTag = signalById.get(watchIds[m.expected])?.tag ?? '?';
          message = `Llegó ${tag} antes que ${expectedTag}`;
        } else {
          status = 'EXTRA';
          message = `${tag} se activó fuera de la secuencia o repetida`;
        }
        m.seq += 1;
        added.push({
          id: m.seq,
          ts: now,
          signalId: id,
          tag,
          status,
          deltaMs: delta,
          message,
        });
        m.lastStep = now;
        m.timeoutLogged = false;
        setProgress({ expected: m.expected, lastStepAt: now, startedAt: m.startedAt });
      }
      m.prev[id] = val;
    });
    if (added.length > 0) {
      setEvents((prev) => [...added.reverse(), ...prev].slice(0, 200));
    }
  }, [readings, running, watchIds, signalById]);

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => {
      const m = monitorRef.current;
      const now = Date.now();
      if (m.expected < watchIds.length && !m.timeoutLogged && now - m.lastStep > timeoutMs) {
        m.timeoutLogged = true;
        const nextId = watchIds[m.expected];
        const tag = signalById.get(nextId)?.tag ?? String(nextId);
        m.seq += 1;
        const event: HandshakeEvent = {
          id: m.seq,
          ts: now,
          signalId: nextId,
          tag,
          status: 'TIMEOUT',
          deltaMs: now - m.lastStep,
          message: `Timeout de ${timeoutMs} ms esperando ${tag}`,
        };
        setEvents((prev) => [event, ...prev].slice(0, 200));
      }
    }, 150);
    return () => window.clearInterval(timer);
  }, [running, watchIds, timeoutMs, signalById]);

  const nextExpected =
    running && progress.expected < watchIds.length
      ? signalById.get(watchIds[progress.expected])?.tag ?? '?'
      : null;
  const complete = running && watchIds.length > 0 && progress.expected >= watchIds.length;

  if (!activeProjectId) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
        Selecciona un proyecto para monitorizar el handshake.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div>
          <h2 className="text-base font-extrabold text-white flex items-center gap-2">
            <Activity className="h-5 w-5 text-amber-400" /> {t('handshake.title')}
          </h2>
          <p className="text-xs text-slate-400">
            Define la secuencia esperada de señales (orden de la lista) y la app marcará cada paso, los flancos fuera de orden y los timeouts.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2.5">
          <div className="w-full sm:w-[320px]">
            <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Añadir señal DI/DO</label>
            <SearchableSelect
              value={pendingId ? String(pendingId) : ''}
              onChange={(v) => setPendingId(v ? Number(v) : null)}
              options={[
                { value: '', label: 'Buscar señal...' },
                ...ioSignals.map((s) => ({
                  value: String(s.id),
                  label: `${s.tag} · ${s.address}`,
                  sublabel: s.description || s.plc_ref || undefined,
                  keywords: `${s.tag} ${s.address} ${s.description} ${s.plc_ref}`,
                })),
              ]}
              searchPlaceholder="Buscar por tag, dirección, descripción..."
              buttonClassName="min-h-[42px] text-xs"
              ariaLabel="Señal para monitor de handshake"
            />
          </div>
          <button
            type="button"
            onClick={() => pendingId && addWatch(pendingId)}
            disabled={running}
            className="min-h-[42px] px-3 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-40 text-slate-950 text-xs font-extrabold flex items-center gap-1.5"
          >
            <Plus className="h-4 w-4" /> Añadir
          </button>
          <button
            type="button"
            onClick={addTypical}
            disabled={running}
            className="min-h-[42px] px-3 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 disabled:opacity-40 text-slate-200 text-xs font-bold"
          >
            Añadir handshake típico
          </button>
          <div className="flex items-end gap-2">
            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Timeout por paso (ms)</label>
              <input
                type="number"
                min={300}
                max={60000}
                step={100}
                value={timeoutMs}
                onChange={(e) => setTimeoutMs(Math.max(300, Math.min(60000, Number(e.target.value) || 3000)))}
                className="min-h-[42px] w-[130px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
              />
            </div>
            {!running ? (
              <button
                type="button"
                onClick={start}
                disabled={watchIds.length === 0}
                className="min-h-[42px] px-4 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white text-xs font-extrabold flex items-center gap-2"
              >
                <Play className="h-4 w-4" /> Iniciar
              </button>
            ) : (
              <button
                type="button"
                onClick={stop}
                className="min-h-[42px] px-4 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-xs font-extrabold flex items-center gap-2"
              >
                <Square className="h-4 w-4" /> Detener
              </button>
            )}
          </div>
        </div>

        {watchIds.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/40 p-5 text-center text-xs text-slate-400">
            Sin señales en la secuencia. Añádelas en el orden esperado o pulsa «Añadir handshake típico».
          </div>
        ) : (
          <div className="rounded-xl border border-slate-800 overflow-x-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-slate-950 text-[10px] uppercase text-slate-400">
                <tr>
                  <th className="px-2.5 py-2">Paso</th>
                  <th className="px-2.5 py-2">Señal</th>
                  <th className="px-2.5 py-2">Tipo</th>
                  <th className="px-2.5 py-2">Estado actual</th>
                  <th className="px-2.5 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {watchIds.map((id, idx) => {
                  const sig = signalById.get(id);
                  const val = readings[id]?.bool_value;
                  const isNext = running && idx === progress.expected;
                  return (
                    <tr key={id} className={isNext ? 'bg-amber-500/10' : ''}>
                      <td className="px-2.5 py-1.5 font-mono-ind text-slate-300">{idx + 1}</td>
                      <td className="px-2.5 py-1.5">
                        <div>
                          <span className="font-bold text-slate-100">{sig?.tag ?? id}</span>
                          <span className="ml-1.5 font-mono-ind text-sky-300">{sig?.address}</span>
                          {isNext && <span className="ml-2 rounded bg-amber-500/20 px-1.5 py-0.5 text-[9px] font-extrabold text-amber-300">SIGUIENTE</span>}
                        </div>
                        {sig?.description && (
                          <div className="text-[10px] font-normal text-slate-500 truncate max-w-[320px]" title={sig.description}>
                            {sig.description}
                          </div>
                        )}
                      </td>
                      <td className="px-2.5 py-1.5 text-slate-400">{sig?.io_type ?? '—'}</td>
                      <td className={`px-2.5 py-1.5 font-mono-ind font-bold ${val ? 'text-emerald-300' : 'text-slate-500'}`}>
                        {val === undefined ? '—' : val ? 'ON' : 'OFF'}
                      </td>
                      <td className="px-2.5 py-1.5">
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            disabled={running || idx === 0}
                            onClick={() => moveWatch(idx, -1)}
                            className="min-h-[28px] min-w-[28px] rounded border border-slate-700 bg-slate-950 text-slate-300 disabled:opacity-30"
                            title="Subir"
                          >
                            <ArrowUp className="h-3 w-3 mx-auto" />
                          </button>
                          <button
                            type="button"
                            disabled={running || idx === watchIds.length - 1}
                            onClick={() => moveWatch(idx, 1)}
                            className="min-h-[28px] min-w-[28px] rounded border border-slate-700 bg-slate-950 text-slate-300 disabled:opacity-30"
                            title="Bajar"
                          >
                            <ArrowDown className="h-3 w-3 mx-auto" />
                          </button>
                          <button
                            type="button"
                            disabled={running}
                            onClick={() => removeWatch(id)}
                            className="min-h-[28px] min-w-[28px] rounded border border-rose-500/30 bg-rose-500/10 text-rose-300 disabled:opacity-30"
                            title="Quitar"
                          >
                            <Trash2 className="h-3 w-3 mx-auto" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {running && (
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-bold text-slate-200 flex items-center gap-2">
                {complete ? (
                  <>
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" /> Secuencia completada ({watchIds.length}/{watchIds.length})
                  </>
                ) : (
                  <>
                    <RefreshCw className="h-4 w-4 text-amber-400 animate-pulse" /> Paso {progress.expected + 1}/{watchIds.length} · esperando{' '}
                    <span className="font-mono-ind text-amber-300">{nextExpected}</span>
                  </>
                )}
              </span>
              <span className="font-mono-ind text-slate-400">
                {progress.lastStepAt > 0 ? `último flanco hace ${Math.max(0, Math.round((Date.now() - progress.lastStepAt) / 1000))} s` : ''}
              </span>
            </div>
            <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
              <div
                className={`h-full transition-all ${complete ? 'bg-emerald-500' : 'bg-amber-500'}`}
                style={{ width: `${Math.round((progress.expected / watchIds.length) * 100)}%` }}
              />
            </div>
          </div>
        )}

        {events.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-extrabold uppercase tracking-wide text-slate-400 flex items-center gap-1.5">
                <Timer className="h-3.5 w-3.5" /> Línea temporal
              </h3>
              <button
                type="button"
                onClick={() => setEvents([])}
                className="text-[11px] font-bold text-slate-400 hover:text-white"
              >
                Limpiar
              </button>
            </div>
            <div className="max-h-80 overflow-auto space-y-1.5">
              {events.map((ev) => (
                <div key={ev.id} className={`rounded-lg border px-3 py-2 text-[11px] ${statusStyle(ev.status)}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono-ind text-slate-400">
                      {new Date(ev.ts).toLocaleTimeString('es-ES', { hour12: false })}.{String(ev.ts % 1000).padStart(3, '0')}
                    </span>
                    <span className="font-extrabold">{ev.tag}</span>
                    <span className="rounded bg-black/20 px-1.5 py-0.5 text-[10px] font-extrabold">{ev.status}</span>
                    <span className="font-mono-ind text-slate-400">Δ {ev.deltaMs} ms</span>
                    {ev.status === 'TIMEOUT' && <AlertTriangle className="h-3.5 w-3.5" />}
                    {ev.status === 'OUT_OF_ORDER' && <XCircle className="h-3.5 w-3.5" />}
                  </div>
                  <div className="text-slate-300 mt-0.5">{ev.message}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
