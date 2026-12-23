import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, Cable, CheckCircle2, Play, Plus, RefreshCw, Trash2, XCircle } from 'lucide-react';
import { api } from '../../api/client';
import { SearchableSelect } from '../common/SearchableSelect';
import { useLiveStore, useProjectStore, useUiStore } from '../../store/stores';
import { useI18n } from '../../i18n';
import type { Signal, WiringCheckResponse } from '../../types';

interface Pair {
  doId: number;
  diId: number;
}

function normalize(text: string): string {
  return (text || '').toLowerCase().replace(/[^a-z0-9]/g, '');
}

function core(text: string): string {
  const n = normalize(text);
  return n.replace(/^(di|do|in|out|i|o)\d*/, '');
}

export function WiringCheckPanel() {
  const { t } = useI18n();
  const { activeProjectId, signals, projects } = useProjectStore();
  const activeProject = projects.find((p) => p.id === activeProjectId);
  const { readings } = useLiveStore();
  const { showToast } = useUiStore();
  const [pairs, setPairs] = useState<Pair[]>([]);
  const [doId, setDoId] = useState<number | null>(null);
  const [diId, setDiId] = useState<number | null>(null);
  const [pulseMs, setPulseMs] = useState(1200);
  const [stopOnFail, setStopOnFail] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<WiringCheckResponse | null>(null);
  const demoInitRef = useRef<number | null>(null);

  const doSignals = useMemo(() => signals.filter((s) => s.io_type === 'DO' && !s.is_safety), [signals]);
  const diSignals = useMemo(() => signals.filter((s) => s.io_type === 'DI'), [signals]);
  const signalById = useMemo(() => new Map(signals.map((s) => [s.id, s])), [signals]);

  useEffect(() => {
    if (!activeProjectId || !activeProject) return;
    if (demoInitRef.current === activeProjectId) return;
    if (!activeProject.name.toLowerCase().includes('demo')) return;
    const byTag = new Map(signals.map((s) => [s.tag, s.id]));
    // The mock cylinder takes ~1.2 s to extend; give the demo example enough pulse time.
    const examples: Array<[string, string]> = [['DO_Cyl01_Extend', 'DI_Cyl01_Extended']];
    const next: Pair[] = [];
    for (const [doTag, diTag] of examples) {
      const doId = byTag.get(doTag);
      const diId = byTag.get(diTag);
      if (doId && diId) next.push({ doId, diId });
    }
    if (next.length > 0) {
      setPairs((prev) => (prev.length > 0 ? prev : next));
      setPulseMs((prev) => (prev === 1200 ? 2000 : prev));
      demoInitRef.current = activeProjectId;
    }
  }, [activeProjectId, activeProject, signals]);

  const addPair = () => {
    if (!doId || !diId) {
      showToast('Selecciona una salida DO y una entrada DI', 'warn');
      return;
    }
    if (pairs.some((p) => p.doId === doId)) {
      showToast('Esa salida ya está en la lista', 'info');
      return;
    }
    setPairs((prev) => [...prev, { doId, diId }]);
    setDoId(null);
    setDiId(null);
  };

  const autoSuggest = () => {
    const usedDi = new Set(pairs.map((p) => p.diId));
    const usedDo = new Set(pairs.map((p) => p.doId));
    const next: Pair[] = [];
    for (const d of doSignals) {
      if (usedDo.has(d.id)) continue;
      const cDo = core(d.tag);
      const descDo = normalize(d.description || '');
      if (cDo.length < 3 && descDo.length < 4) continue;
      const match = diSignals.find((i) => {
        if (usedDi.has(i.id)) return false;
        const cDi = core(i.tag);
        const descDi = normalize(i.description || '');
        if (cDo.length >= 3 && cDi.length >= 3 && cDo === cDi) return true;
        if (cDo.length >= 4 && descDi.includes(cDo)) return true;
        if (cDi.length >= 4 && descDo.includes(cDi)) return true;
        return false;
      });
      if (match) {
        next.push({ doId: d.id, diId: match.id });
        usedDi.add(match.id);
        usedDo.add(d.id);
      }
    }
    if (next.length === 0) {
      showToast('No se encontraron pares automáticos por nombre/descripción', 'info');
      return;
    }
    setPairs((prev) => [...prev, ...next]);
    showToast(`${next.length} pares sugeridos; revísalos antes de ejecutar`, 'info');
  };

  const run = async () => {
    if (!activeProjectId || pairs.length === 0) return;
    const ok = window.confirm(
      `Se activarán ${pairs.length} salida(s) real(es) durante ${pulseMs} ms usando el Watchdog y se comprobará su DI emparejada.\n\n` +
        'Las salidas de seguridad (F-DO) están bloqueadas. Verifica que la máquina está en condiciones seguras.\n\n¿Continuar?',
    );
    if (!ok) return;
    setBusy(true);
    try {
      const res = await api.runWiringCheck(activeProjectId, {
        pairs: pairs.map((p) => ({ do_signal_id: p.doId, di_signal_id: p.diId })),
        pulse_ms: pulseMs,
        stop_on_fail: stopOnFail,
      });
      setResult(res);
      showToast(`Auto-chequeo: ${res.ok_count} OK, ${res.nok_count} NOK`, res.nok_count > 0 ? 'warn' : 'ok');
    } catch (e) {
      showToast(`Error en auto-chequeo: ${(e as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  if (!activeProjectId) {
    return <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">Selecciona un proyecto.</div>;
  }

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div>
          <h2 className="text-base font-extrabold text-white flex items-center gap-2">
            <Cable className="h-5 w-5 text-emerald-400" /> {t('wiring.title')}
          </h2>
          <p className="text-xs text-slate-400">
            Pulsa cada salida con el Watchdog y comprueba que la entrada emparejada se activa y responde. Se bloquean las salidas de seguridad.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2.5">
          <div className="w-full sm:w-[260px]">
            <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Salida DO</label>
            <SearchableSelect
              value={doId ? String(doId) : ''}
              onChange={(v) => setDoId(v ? Number(v) : null)}
              options={[
                { value: '', label: 'Selecciona DO...' },
                ...doSignals.map((s) => ({
                  value: String(s.id),
                  label: `${s.tag} · ${s.address}`,
                  sublabel: s.description || s.plc_ref || undefined,
                  keywords: `${s.tag} ${s.address} ${s.description} ${s.plc_ref}`,
                })),
              ]}
              searchPlaceholder="Buscar salida..."
              buttonClassName="min-h-[42px] text-xs"
              ariaLabel="Salida DO para auto-chequeo"
            />
          </div>
          <div className="w-full sm:w-[260px]">
            <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Entrada DI esperada</label>
            <SearchableSelect
              value={diId ? String(diId) : ''}
              onChange={(v) => setDiId(v ? Number(v) : null)}
              options={[
                { value: '', label: 'Selecciona DI...' },
                ...diSignals.map((s) => ({
                  value: String(s.id),
                  label: `${s.tag} · ${s.address}`,
                  sublabel: s.description || s.plc_ref || undefined,
                  keywords: `${s.tag} ${s.address} ${s.description} ${s.plc_ref}`,
                })),
              ]}
              searchPlaceholder="Buscar entrada..."
              buttonClassName="min-h-[42px] text-xs"
              ariaLabel="Entrada DI para auto-chequeo"
            />
          </div>
          <button
            type="button"
            onClick={addPair}
            className="min-h-[42px] px-3 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 text-xs font-extrabold flex items-center gap-1.5"
          >
            <Plus className="h-4 w-4" /> Añadir par
          </button>
          <button
            type="button"
            onClick={autoSuggest}
            className="min-h-[42px] px-3 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-200 text-xs font-bold"
          >
            Autosugerir pares
          </button>
        </div>

        {pairs.length > 0 ? (
          <div className="rounded-xl border border-slate-800 overflow-x-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-slate-950 text-[10px] uppercase text-slate-400">
                <tr>
                  <th className="px-2.5 py-2">#</th>
                  <th className="px-2.5 py-2">Salida DO (pulso)</th>
                  <th className="px-2.5 py-2">Entrada DI esperada</th>
                  <th className="px-2.5 py-2">DI ahora</th>
                  <th className="px-2.5 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {pairs.map((p, idx) => {
                  const doSig = signalById.get(p.doId);
                  const diSig = signalById.get(p.diId);
                  const diVal = readings[p.diId]?.bool_value;
                  return (
                    <tr key={`${p.doId}-${p.diId}`}>
                      <td className="px-2.5 py-1.5 text-slate-500">{idx + 1}</td>
                      <td className="px-2.5 py-1.5">
                        <div className="text-slate-100 font-bold">
                          {doSig?.tag}
                          <span className="ml-1 font-mono-ind text-sky-300">{doSig?.address}</span>
                        </div>
                        {doSig?.description && (
                          <div className="text-[10px] font-normal text-slate-500 truncate max-w-[320px]" title={doSig.description}>
                            {doSig.description}
                          </div>
                        )}
                      </td>
                      <td className="px-2.5 py-1.5">
                        <div className="text-slate-100 font-bold">
                          {diSig?.tag}
                          <span className="ml-1 font-mono-ind text-sky-300">{diSig?.address}</span>
                        </div>
                        {diSig?.description && (
                          <div className="text-[10px] font-normal text-slate-500 truncate max-w-[320px]" title={diSig.description}>
                            {diSig.description}
                          </div>
                        )}
                      </td>
                      <td className={`px-2.5 py-1.5 font-mono-ind font-bold ${diVal ? 'text-emerald-300' : 'text-slate-400'}`}>
                        {diVal === undefined ? '—' : diVal ? 'ON' : 'OFF'}
                      </td>
                      <td className="px-2.5 py-1.5">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => setPairs((prev) => prev.filter((_x, i) => i !== idx))}
                          className="min-h-[30px] min-w-[30px] rounded border border-rose-500/30 bg-rose-500/10 text-rose-300 disabled:opacity-40"
                          title="Quitar par"
                        >
                          <Trash2 className="h-3.5 w-3.5 mx-auto" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/40 p-5 text-center text-xs text-slate-400">
            Sin pares. Añade manualmente DO → DI o pulsa «Autosugerir pares».
          </div>
        )}

        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Duración del pulso (ms)</label>
            <input
              type="number"
              min={300}
              max={5000}
              step={100}
              value={pulseMs}
              onChange={(e) => setPulseMs(Math.max(300, Math.min(5000, Number(e.target.value) || 1200)))}
              className="min-h-[40px] w-[130px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
            />
          </div>
          <label className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer pb-2.5">
            <input type="checkbox" checked={stopOnFail} onChange={(e) => setStopOnFail(e.target.checked)} className="h-4 w-4 accent-amber-500" />
            Detener al primer NOK
          </label>
          <button
            type="button"
            onClick={() => void run()}
            disabled={busy || pairs.length === 0}
            className="min-h-[42px] px-4 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white text-xs font-extrabold flex items-center gap-2"
          >
            {busy ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {busy ? 'Ejecutando...' : 'Ejecutar auto-chequeo'}
          </button>
          {pairs.length > 0 && (
            <button
              type="button"
              disabled={busy}
              onClick={() => setPairs([])}
              className="min-h-[42px] px-3 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-300 text-xs font-bold disabled:opacity-40"
            >
              Vaciar lista
            </button>
          )}
        </div>
        <div className="text-[11px] text-amber-300/90 flex items-start gap-1.5">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          Solo para puesta en marcha con la máquina en estado seguro. El pulso se emite mediante el Watchdog y se fuerza a 0 al terminar cada par.
        </div>
      </div>

      {result && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-extrabold text-white">Resultados del auto-chequeo</h3>
            <div className="flex items-center gap-2 text-xs font-bold">
              <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-emerald-300">{result.ok_count} OK</span>
              <span className="rounded bg-rose-500/20 px-2 py-0.5 text-rose-300">{result.nok_count} NOK</span>
              <span className="text-slate-500">pulso {result.pulse_ms} ms</span>
            </div>
          </div>
          <div className="overflow-x-auto rounded-xl border border-slate-800">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-slate-950 text-[10px] uppercase text-slate-400">
                <tr>
                  <th className="px-2.5 py-2">DO</th>
                  <th className="px-2.5 py-2">DI</th>
                  <th className="px-2.5 py-2">Estado</th>
                  <th className="px-2.5 py-2">Respuesta</th>
                  <th className="px-2.5 py-2">Detalle</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {result.results.map((r, i) => (
                  <tr key={`${r.do_signal_id}-${r.di_signal_id}-${i}`}>
                    <td className="px-2.5 py-1.5">
                      <div className="font-bold text-slate-100">
                        {r.do_tag} <span className="font-mono-ind text-sky-300">{r.do_address}</span>
                      </div>
                      {signalById.get(r.do_signal_id)?.description && (
                        <div
                          className="text-[10px] font-normal text-slate-500 truncate max-w-[320px]"
                          title={signalById.get(r.do_signal_id)?.description}
                        >
                          {signalById.get(r.do_signal_id)?.description}
                        </div>
                      )}
                    </td>
                    <td className="px-2.5 py-1.5">
                      <div className="font-bold text-slate-100">
                        {r.di_tag} <span className="font-mono-ind text-sky-300">{r.di_address}</span>
                      </div>
                      {signalById.get(r.di_signal_id)?.description && (
                        <div
                          className="text-[10px] font-normal text-slate-500 truncate max-w-[320px]"
                          title={signalById.get(r.di_signal_id)?.description}
                        >
                          {signalById.get(r.di_signal_id)?.description}
                        </div>
                      )}
                    </td>
                    <td className="px-2.5 py-1.5">
                      <span
                        className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-extrabold ${
                          r.status === 'OK'
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : r.status === 'NOK'
                              ? 'bg-rose-500/20 text-rose-300'
                              : r.status === 'ALREADY_ON'
                                ? 'bg-amber-500/20 text-amber-300'
                                : 'bg-slate-700 text-slate-300'
                        }`}
                      >
                        {r.status === 'OK' ? <CheckCircle2 className="h-3 w-3" /> : r.status === 'NOK' ? <XCircle className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
                        {r.status}
                      </span>
                    </td>
                    <td className="px-2.5 py-1.5 font-mono-ind text-slate-300">
                      {r.response_ms !== null ? `${r.response_ms} ms` : '—'}
                    </td>
                    <td className="px-2.5 py-1.5 text-slate-400">{r.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
