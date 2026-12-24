import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, Database, RefreshCw } from 'lucide-react';
import { api } from '../../api/client';
import { useProjectStore } from '../../store/stores';
import type { PlcIn2Value } from '../../types';

function clampInt(raw: string, fallback: number): number {
  const n = Number(raw);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(0, Math.min(9999, Math.trunc(n)));
}

export function PlcIn2Panel() {
  const { activeProjectId } = useProjectStore();
  const [start, setStart] = useState(1);
  const [end, setEnd] = useState(248);
  const [values, setValues] = useState<PlcIn2Value[]>([]);
  const [opcuaConnected, setOpcuaConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const requestRef = useRef(false);

  const loadValues = async () => {
    if (!activeProjectId || requestRef.current) return;
    if (end < start) {
      setError('El rango es inválido: el índice final debe ser mayor o igual que el inicial.');
      return;
    }
    if (end - start > 1000) {
      setError('Rango demasiado grande: máximo 1000 elementos.');
      return;
    }
    requestRef.current = true;
    setLoading(true);
    try {
      const res = await api.getPlcIn2Values(activeProjectId, start, end);
      setValues(res.values);
      setOpcuaConnected(res.opcua_connected);
      setError(res.error);
      setUpdatedAt(new Date());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      requestRef.current = false;
      setLoading(false);
    }
  };

  useEffect(() => {
    setValues([]);
    setError(null);
    setOpcuaConnected(false);
    if (!activeProjectId) return;
    void loadValues();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProjectId, start, end]);

  useEffect(() => {
    if (!activeProjectId || !autoRefresh) return;
    const timer = window.setInterval(() => {
      void loadValues();
    }, 2000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProjectId, autoRefresh, start, end]);

  const stats = useMemo(() => {
    const trueCount = values.filter((v) => v.value === true).length;
    const falseCount = values.filter((v) => v.value === false).length;
    const noData = values.filter((v) => v.value === null).length;
    return { trueCount, falseCount, noData };
  }, [values]);

  if (!activeProjectId) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
        Selecciona un proyecto.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-extrabold text-white flex items-center gap-2">
              <Database className="h-5 w-5 text-sky-400" /> Visor PLC.IN2[X]
            </h2>
            <p className="text-xs text-slate-400">
              Valores TRUE/FALSE en vivo de las entradas programadas del PLC. Solo lectura por OPC UA.
            </p>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Desde</label>
              <input
                type="number"
                min={0}
                max={9999}
                value={start}
                onChange={(e) => setStart(clampInt(e.target.value, start))}
                className="w-24 min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs font-mono-ind text-white"
              />
            </div>
            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Hasta</label>
              <input
                type="number"
                min={0}
                max={9999}
                value={end}
                onChange={(e) => setEnd(clampInt(e.target.value, end))}
                className="w-24 min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs font-mono-ind text-white"
              />
            </div>
            <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-300 cursor-pointer min-h-[38px] px-1">
              <input
                type="checkbox"
                checked={autoRefresh}
                onChange={(e) => setAutoRefresh(e.target.checked)}
                className="h-4 w-4 accent-amber-500"
              />
              Auto 2 s
            </label>
            <button
              type="button"
              onClick={() => void loadValues()}
              disabled={loading}
              className="min-h-[38px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5 disabled:opacity-40"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Actualizar
            </button>
          </div>
        </div>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>
              {error} Los valores no disponibles se muestran como «—». Comprueba la conexión OPC UA del PLC.
            </span>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 text-[11px] font-bold">
          <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-emerald-300">{stats.trueCount} TRUE</span>
          <span className="rounded bg-slate-700/60 px-2 py-0.5 text-slate-300">{stats.falseCount} FALSE</span>
          {stats.noData > 0 && (
            <span className="rounded bg-amber-500/20 px-2 py-0.5 text-amber-300">{stats.noData} sin datos</span>
          )}
          <span className={`rounded px-2 py-0.5 ${opcuaConnected ? 'bg-sky-500/15 text-sky-300' : 'bg-slate-800 text-slate-400'}`}>
            {opcuaConnected ? 'OPC UA en vivo' : 'OPC UA sin conexión'}
          </span>
          {updatedAt && <span className="font-normal text-slate-500">Actualizado {updatedAt.toLocaleTimeString('es-ES')}</span>}
        </div>

        {values.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/40 p-6 text-center text-xs text-slate-400">
            Sin datos para el rango seleccionado.
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 2xl:grid-cols-8 gap-1.5">
            {values.map((item) => (
              <div
                key={item.index}
                className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 ${
                  item.value === true
                    ? 'border-emerald-500/40 bg-emerald-500/10'
                    : item.value === false
                      ? 'border-slate-800 bg-slate-950'
                      : 'border-amber-500/30 bg-amber-500/5'
                }`}
                title={`PLC.IN2[${item.index}].ON`}
              >
                <span className="font-mono-ind text-[11px] font-bold text-slate-400">IN2[{item.index}]</span>
                <span
                  className={`font-mono-ind text-xs font-black ${
                    item.value === true
                      ? 'text-emerald-300'
                      : item.value === false
                        ? 'text-slate-400'
                        : 'text-amber-300'
                  }`}
                >
                  {item.value === null ? '—' : item.value ? 'TRUE' : 'FALSE'}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
