import { useEffect, useState } from 'react';
import { Eye, Plus, RefreshCw, ShieldAlert, Trash2, Zap } from 'lucide-react';
import { api } from '../../api/client';
import { useLiveStore, useProjectStore, useUiStore } from '../../store/stores';
import type { WatchItem } from '../../types';
import { SearchableSelect } from '../common/SearchableSelect';

export function WatchtablePanel() {
  const { activeProjectId, signals } = useProjectStore();
  const { readings } = useLiveStore();
  const { showToast } = useUiStore();

  const [items, setItems] = useState<WatchItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedSignalId, setSelectedSignalId] = useState<string>('');
  const [customLabel, setCustomLabel] = useState('');
  const [customAddr, setCustomAddr] = useState('');
  const [customType, setCustomType] = useState('BOOL');
  const [writeDrafts, setWriteDrafts] = useState<Record<number, string>>({});

  const loadItems = async () => {
    if (!activeProjectId) return;
    setLoading(true);
    try {
      setItems(await api.listWatchItems(activeProjectId));
    } catch {
      // ignore transient poll errors
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!activeProjectId) return;
    loadItems();
    const id = window.setInterval(loadItems, 1500);
    return () => window.clearInterval(id);
  }, [activeProjectId]);

  if (!activeProjectId) return null;

  const handleAddSignal = async () => {
    const sid = Number(selectedSignalId);
    if (!sid) return;
    try {
      const created = await api.createWatchItem(activeProjectId, { signal_id: sid });
      setItems((prev) => [...prev, created]);
      setSelectedSignalId('');
      showToast(`${created.label} añadida a Watchtable`, 'ok');
    } catch (e) {
      showToast(`Error añadiendo variable: ${(e as Error).message}`, 'error');
    }
  };

  const handleAddCustom = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!customLabel.trim()) return;
    try {
      const created = await api.createWatchItem(activeProjectId, {
        label: customLabel.trim(),
        address: customAddr.trim(),
        data_type: customType,
      });
      setItems((prev) => [...prev, created]);
      setCustomLabel('');
      setCustomAddr('');
      showToast(`${created.label} añadida a Watchtable`, 'ok');
    } catch (e) {
      showToast(`Error añadiendo variable: ${(e as Error).message}`, 'error');
    }
  };

  const handleWrite = async (item: WatchItem, val: boolean | number) => {
    try {
      await api.writeWatchItem(activeProjectId, item.id, val);
      showToast(`Escrito ${String(val)} en ${item.label}`, 'ok');
      loadItems();
    } catch (e) {
      showToast(`Error escribiendo: ${(e as Error).message}`, 'error');
    }
  };

  const handleDelete = async (item: WatchItem) => {
    try {
      await api.deleteWatchItem(activeProjectId, item.id);
      setItems((prev) => prev.filter((x) => x.id !== item.id));
    } catch (e) {
      showToast(`Error eliminando: ${(e as Error).message}`, 'error');
    }
  };

  return (
    <div className="space-y-4">
      {/* Add Bar */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-sm font-extrabold text-white flex items-center gap-2">
            <Eye className="h-4 w-4 text-sky-400" />
            Watchtable — Tabla de observación libre
          </div>
          <button
            type="button"
            onClick={loadItems}
            className="min-h-[34px] px-3 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refrescar
          </button>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          {/* Add from project signals */}
          <div className="flex items-center gap-2">
            <SearchableSelect
              value={selectedSignalId}
              onChange={(val) => setSelectedSignalId(val)}
              options={[
                { value: '', label: 'Seleccionar señal del proyecto...' },
                ...signals.map((s) => ({
                  value: String(s.id),
                  label: `${s.tag} ${s.plc_ref ? `[${s.plc_ref}]` : ''} (${s.address})`,
                  sublabel: s.description || undefined,
                  keywords: [s.tag, s.plc_ref, s.address, s.description].filter(Boolean).join(' '),
                })),
              ]}
              searchPlaceholder="Buscar tag, PLC.IN[X], %I, %Q..."
              className="flex-1 min-w-0"
              buttonClassName="min-h-[40px] px-3 text-xs font-bold"
              ariaLabel="Añadir señal a watchtable"
            />
            <button
              type="button"
              disabled={!selectedSignalId}
              onClick={handleAddSignal}
              className="min-h-[40px] px-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-40 text-slate-950 text-xs font-extrabold flex items-center gap-1.5 shrink-0"
            >
              <Plus className="h-4 w-4" /> Vigilar
            </button>
          </div>

          {/* Add custom note/address */}
          <form onSubmit={handleAddCustom} className="flex flex-wrap sm:flex-nowrap items-center gap-2">
            <input
              value={customLabel}
              onChange={(e) => setCustomLabel(e.target.value)}
              placeholder="Variable libre (ej. DB10.Step)"
              className="flex-1 min-w-[140px] min-h-[40px] rounded-xl border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
            />
            <input
              value={customAddr}
              onChange={(e) => setCustomAddr(e.target.value)}
              placeholder="%MD20 / DB10.DBW4"
              className="w-36 min-h-[40px] rounded-xl border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
            />
            <SearchableSelect
              value={customType}
              onChange={(val) => setCustomType(val)}
              options={[
                { value: 'BOOL', label: 'BOOL' },
                { value: 'INT', label: 'INT' },
                { value: 'WORD', label: 'WORD' },
                { value: 'REAL', label: 'REAL' },
              ]}
              searchPlaceholder="Tipo..."
              className="w-24 shrink-0"
              buttonClassName="min-h-[40px] px-2 text-xs font-mono-ind"
              ariaLabel="Tipo de dato"
            />
            <button
              type="submit"
              className="min-h-[40px] px-3 rounded-xl border border-sky-500/40 bg-sky-500/15 hover:bg-sky-500/25 text-sky-300 text-xs font-bold shrink-0"
            >
              + Libre
            </button>
          </form>
        </div>
      </div>

      {/* Table */}
      {items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">
          Sin variables en observación. Añade señales del proyecto (o apuntes libres) para vigilar y escribir en vivo.
        </div>
      ) : (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950 text-slate-400 uppercase text-[10px]">
              <tr>
                <th className="px-3.5 py-2.5">Variable / Tag</th>
                <th className="px-3.5 py-2.5">Ref. PLC</th>
                <th className="px-3.5 py-2.5">Dirección</th>
                <th className="px-3.5 py-2.5">Tipo</th>
                <th className="px-3.5 py-2.5">Valor en vivo</th>
                <th className="px-3.5 py-2.5">Escribir / Forzar</th>
                <th className="px-3.5 py-2.5 text-right">Quitar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {items.map((w) => {
                const live = w.signal_id ? readings[w.signal_id] : undefined;
                const boolVal = live?.bool_value ?? w.bool_value;
                const rawVal = live?.raw_value ?? w.raw_value;
                const engVal = live?.eng_value ?? w.eng_value;
                const isBool = w.data_type === 'BOOL';

                return (
                  <tr key={w.id} className="hover:bg-slate-800/40">
                    <td className="px-3.5 py-2.5">
                      <div className="font-mono-ind font-bold text-white flex items-center gap-1.5">
                        {w.label}
                        {w.is_safety && (
                          <span className="rounded bg-yellow-400 px-1 py-0 text-[9px] font-black text-slate-950">
                            F-SAFE
                          </span>
                        )}
                      </div>
                      {w.description && <div className="text-[11px] text-slate-400">{w.description}</div>}
                    </td>
                    <td className="px-3.5 py-2.5 whitespace-nowrap">
                      {w.plc_ref ? (
                        <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
                          {w.plc_ref}
                        </span>
                      ) : (
                        <span className="text-slate-500">-</span>
                      )}
                    </td>
                    <td className="px-3.5 py-2.5 font-mono-ind text-sky-300 whitespace-nowrap">
                      {w.address || '-'}
                    </td>
                    <td className="px-3.5 py-2.5 font-mono-ind text-slate-300">{w.data_type}</td>
                    <td className="px-3.5 py-2.5 font-mono-ind whitespace-nowrap">
                      {w.signal_id === null ? (
                        <span className="text-slate-500 italic">Referencia</span>
                      ) : isBool ? (
                        <span
                          className={`inline-flex items-center gap-1.5 font-black ${
                            boolVal ? 'text-emerald-400' : 'text-slate-400'
                          }`}
                        >
                          <span
                            className={`h-2.5 w-2.5 rounded-full ${
                              boolVal ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : 'bg-slate-600'
                            }`}
                          />
                          {boolVal ? 'TRUE (1)' : 'FALSE (0)'}
                        </span>
                      ) : (
                        <span className="font-bold text-violet-300">
                          {engVal !== null && engVal !== undefined
                            ? `${engVal.toFixed(2)} ${w.eng_unit}`
                            : rawVal !== null && rawVal !== undefined
                              ? String(rawVal)
                              : '-'}
                        </span>
                      )}
                    </td>
                    <td className="px-3.5 py-2.5 whitespace-nowrap">
                      {!w.signal_id ? (
                        <span className="text-[11px] text-slate-500">Solo lectura</span>
                      ) : w.is_safety && w.io_type === 'DO' ? (
                        <span className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-300">
                          <ShieldAlert className="h-3.5 w-3.5" /> Bloqueado (F-DO)
                        </span>
                      ) : isBool ? (
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleWrite(w, true)}
                            className="min-h-[30px] px-2.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 text-[11px] font-extrabold"
                          >
                            1
                          </button>
                          <button
                            type="button"
                            onClick={() => handleWrite(w, false)}
                            className="min-h-[30px] px-2.5 rounded-lg border border-slate-600 bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-extrabold"
                          >
                            0
                          </button>
                        </div>
                      ) : (
                        <div className="inline-flex items-center gap-1.5">
                          <input
                            type="number"
                            value={writeDrafts[w.id] ?? ''}
                            onChange={(e) => setWriteDrafts((p) => ({ ...p, [w.id]: e.target.value }))}
                            placeholder="Valor"
                            className="w-20 min-h-[30px] rounded-lg border border-slate-700 bg-slate-950 px-2 font-mono-ind text-xs text-white"
                          />
                          <button
                            type="button"
                            onClick={() => {
                              const num = Number(writeDrafts[w.id]);
                              if (!Number.isNaN(num)) handleWrite(w, num);
                            }}
                            className="min-h-[30px] px-2 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 text-[11px] font-bold inline-flex items-center gap-1"
                          >
                            <Zap className="h-3 w-3" /> Set
                          </button>
                        </div>
                      )}
                    </td>
                    <td className="px-3.5 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => handleDelete(w)}
                        className="p-1.5 text-slate-500 hover:text-rose-400"
                        title="Eliminar de Watchtable"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
