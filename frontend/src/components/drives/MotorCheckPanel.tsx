import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  Cog,
  RefreshCw,
  RotateCcw,
  RotateCw,
  Search,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../../api/client';
import { useProjectStore, useUiStore } from '../../store/stores';
import type { DriveAsset } from '../../types';

type RotFilter = 'ALL' | 'PENDING' | 'OK' | 'INVERTED';

export function MotorCheckPanel() {
  const { activeProjectId } = useProjectStore();
  const { showToast } = useUiStore();

  const [drives, setDrives] = useState<DriveAsset[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<RotFilter>('ALL');

  const load = async () => {
    if (!activeProjectId) return;
    setLoading(true);
    try {
      setDrives(await api.listDrives(activeProjectId));
    } catch (e) {
      showToast(`Error cargando motores: ${(e as Error).message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [activeProjectId]);

  const patchDrive = async (
    id: number,
    payload: Parameters<typeof api.updateDrive>[1],
    toastMsg?: string,
  ) => {
    try {
      const updated = await api.updateDrive(id, payload);
      setDrives((prev) => prev.map((d) => (d.id === updated.id ? updated : d)));
      if (toastMsg) showToast(toastMsg, 'ok');
    } catch (e) {
      showToast(`Error guardando verificación: ${(e as Error).message}`, 'error');
    }
  };

  if (!activeProjectId) return null;

  const total = drives.length;
  const okCount = drives.filter((d) => d.rotation_status === 'OK').length;
  const invCount = drives.filter((d) => d.rotation_status === 'INVERTED').length;
  const overCount = drives.filter(
    (d) =>
      d.rated_current_a != null &&
      d.measured_current_a != null &&
      d.measured_current_a > d.rated_current_a * 1.05,
  ).length;

  const filtered = drives.filter((d) => {
    const rot = d.rotation_status || 'PENDING';
    if (filter !== 'ALL' && rot !== filter) return false;
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      d.tag.toLowerCase().includes(q) ||
      (d.plc_ref || '').toLowerCase().includes(q) ||
      d.name.toLowerCase().includes(q) ||
      d.vendor.toLowerCase().includes(q) ||
      d.model.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-4">
      {/* KPI strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
        <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Total Motores / Ejes</div>
          <div className="text-2xl font-black font-mono-ind text-white mt-0.5">{total}</div>
        </div>
        <div className="rounded-xl border border-emerald-500/40 bg-slate-900 p-3">
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Giro OK</div>
          <div className="text-2xl font-black font-mono-ind text-emerald-400 mt-0.5">{okCount}</div>
        </div>
        <div className={`rounded-xl border p-3 ${invCount > 0 ? 'border-rose-500 bg-rose-950/35' : 'border-slate-700 bg-slate-900'}`}>
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Invertidos</div>
          <div className={`text-2xl font-black font-mono-ind mt-0.5 ${invCount > 0 ? 'text-rose-400' : 'text-slate-300'}`}>{invCount}</div>
        </div>
        <div className={`rounded-xl border p-3 ${overCount > 0 ? 'border-amber-500/60 bg-amber-950/25' : 'border-slate-700 bg-slate-900'}`}>
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Sobrecorriente</div>
          <div className={`text-2xl font-black font-mono-ind mt-0.5 ${overCount > 0 ? 'text-amber-300' : 'text-emerald-400'}`}>{overCount}</div>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-2xl border border-slate-800 bg-slate-900 p-3">
        <div className="inline-flex flex-wrap rounded-xl border border-slate-800 bg-slate-950 p-1 gap-1">
          {(
            [
              { id: 'ALL', label: `Todos (${total})` },
              { id: 'PENDING', label: `Pend. (${total - okCount - invCount})` },
              { id: 'OK', label: `Giro OK (${okCount})` },
              { id: 'INVERTED', label: `Invertidos (${invCount})` },
            ] as Array<{ id: RotFilter; label: string }>
          ).map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`min-h-[34px] px-3 rounded-lg text-xs font-bold transition ${
                filter === f.id
                  ? f.id === 'OK'
                    ? 'bg-emerald-500 text-slate-950'
                    : f.id === 'INVERTED'
                      ? 'bg-rose-600 text-white'
                      : 'bg-amber-500 text-slate-950'
                  : 'text-slate-400 hover:text-slate-100'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 flex-1 sm:flex-none">
          <div className="relative flex-1 sm:w-64">
            <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar motor, PLC.MOT[X]..."
              className="w-full min-h-[36px] rounded-xl border border-slate-700 bg-slate-950 pl-9 pr-3 text-xs text-white"
            />
          </div>
          <button
            type="button"
            onClick={load}
            className="min-h-[36px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Table */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-950 text-slate-400 uppercase text-[10px]">
            <tr>
              <th className="px-3.5 py-2.5">Motor / Eje</th>
              <th className="px-3.5 py-2.5">Sentido de giro</th>
              <th className="px-3.5 py-2.5">In placa (A)</th>
              <th className="px-3.5 py-2.5">I medida (A)</th>
              <th className="px-3.5 py-2.5">Freno / Térmico</th>
              <th className="px-3.5 py-2.5">Notas de campo</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                  <Cog className="h-7 w-7 mx-auto mb-2 opacity-40" />
                  Sin motores ni variadores en este proyecto. Añádelos en <b>Servos & Variadores</b> o importa un <b>RESUMEN.xlsm</b>.
                </td>
              </tr>
            ) : (
              filtered.map((d) => {
                const rot = d.rotation_status || 'PENDING';
                const isServo = d.drive_category === 'servo';
                const overcurrent =
                  d.rated_current_a != null &&
                  d.measured_current_a != null &&
                  d.measured_current_a > d.rated_current_a * 1.05;
                return (
                  <tr
                    key={d.id}
                    className={
                      rot === 'INVERTED'
                        ? 'bg-rose-950/20'
                        : overcurrent
                          ? 'bg-amber-950/20'
                          : isServo
                            ? 'bg-violet-950/15 hover:bg-violet-950/25'
                            : 'hover:bg-slate-800/40'
                    }
                  >
                    <td className="px-3.5 py-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono-ind font-black text-white">{d.tag}</span>
                        {d.plc_ref && (
                          <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
                            {d.plc_ref}
                          </span>
                        )}
                        <span
                          className={
                            isServo
                              ? 'rounded border border-violet-500/50 bg-violet-500/20 px-1.5 py-0.5 text-[9px] font-extrabold uppercase text-violet-200'
                              : 'rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-bold uppercase text-sky-300'
                          }
                        >
                          {isServo ? 'SERVO' : 'VFD'}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-400 truncate max-w-[240px]">{d.name}</div>
                    </td>

                    <td className="px-3.5 py-2.5 whitespace-nowrap">
                      <div className="inline-flex gap-1">
                        <button
                          type="button"
                          onClick={() => patchDrive(d.id, { rotation_status: 'PENDING' })}
                          className={`min-h-[30px] px-2 rounded-lg border text-[10px] font-bold ${
                            rot === 'PENDING'
                              ? 'border-slate-500 bg-slate-700 text-white'
                              : 'border-slate-700 bg-slate-950 text-slate-400 hover:text-white'
                          }`}
                        >
                          Pend.
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            patchDrive(d.id, { rotation_status: 'OK' }, `${d.tag}: Giro OK`)
                          }
                          className={`min-h-[30px] px-2.5 rounded-lg border text-[10px] font-bold inline-flex items-center gap-1 ${
                            rot === 'OK'
                              ? 'border-emerald-400 bg-emerald-600 text-white'
                              : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300 hover:bg-emerald-600 hover:text-white'
                          }`}
                        >
                          <RotateCw className="h-3 w-3" /> OK
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            patchDrive(
                              d.id,
                              { rotation_status: 'INVERTED' },
                              `${d.tag}: Giro INVERTIDO registrado`,
                            )
                          }
                          className={`min-h-[30px] px-2.5 rounded-lg border text-[10px] font-bold inline-flex items-center gap-1 ${
                            rot === 'INVERTED'
                              ? 'border-rose-400 bg-rose-600 text-white'
                              : 'border-rose-500/40 bg-rose-500/15 text-rose-300 hover:bg-rose-600 hover:text-white'
                          }`}
                        >
                          <RotateCcw className="h-3 w-3" /> Invertido
                        </button>
                      </div>
                    </td>

                    <td className="px-3.5 py-2.5">
                      <input
                        type="number"
                        step="0.1"
                        defaultValue={d.rated_current_a ?? ''}
                        placeholder="ej. 1.8"
                        onBlur={(e) => {
                          const v = e.target.value.trim();
                          const next = v === '' ? null : Number(v);
                          if (next !== (d.rated_current_a ?? null)) {
                            patchDrive(d.id, { rated_current_a: next });
                          }
                        }}
                        className="w-20 min-h-[32px] rounded-lg border border-slate-700 bg-slate-950 px-2 font-mono-ind text-xs text-white"
                      />
                    </td>

                    <td className="px-3.5 py-2.5">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          step="0.1"
                          defaultValue={d.measured_current_a ?? ''}
                          placeholder="ej. 1.4"
                          onBlur={(e) => {
                            const v = e.target.value.trim();
                            const next = v === '' ? null : Number(v);
                            if (next !== (d.measured_current_a ?? null)) {
                              patchDrive(d.id, { measured_current_a: next });
                            }
                          }}
                          className={`w-20 min-h-[32px] rounded-lg border px-2 font-mono-ind text-xs text-white ${
                            overcurrent
                              ? 'border-amber-400 bg-amber-950/40'
                              : 'border-slate-700 bg-slate-950'
                          }`}
                        />
                        {overcurrent && (
                          <span title="Corriente medida superior al 105% de placa" className="inline-flex shrink-0">
                            <AlertTriangle className="h-4 w-4 text-amber-400" />
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="px-3.5 py-2.5 whitespace-nowrap">
                      <div className="inline-flex gap-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            patchDrive(d.id, {
                              brake_ok: d.brake_ok === true ? false : true,
                            })
                          }
                          className={`min-h-[30px] px-2 rounded-lg border text-[10px] font-bold inline-flex items-center gap-1 ${
                            d.brake_ok === true
                              ? 'border-emerald-500/50 bg-emerald-500/20 text-emerald-300'
                              : d.brake_ok === false
                                ? 'border-rose-500/50 bg-rose-500/20 text-rose-300'
                                : 'border-slate-700 bg-slate-950 text-slate-400'
                          }`}
                        >
                          <ShieldCheck className="h-3 w-3" />
                          Freno {d.brake_ok === true ? 'OK' : d.brake_ok === false ? 'NOK' : '?'}
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            patchDrive(d.id, {
                              thermal_ok: d.thermal_ok === true ? false : true,
                            })
                          }
                          className={`min-h-[30px] px-2 rounded-lg border text-[10px] font-bold inline-flex items-center gap-1 ${
                            d.thermal_ok === true
                              ? 'border-emerald-500/50 bg-emerald-500/20 text-emerald-300'
                              : d.thermal_ok === false
                                ? 'border-rose-500/50 bg-rose-500/20 text-rose-300'
                                : 'border-slate-700 bg-slate-950 text-slate-400'
                          }`}
                        >
                          <Check className="h-3 w-3" />
                          Térm. {d.thermal_ok === true ? 'OK' : d.thermal_ok === false ? 'NOK' : '?'}
                        </button>
                      </div>
                    </td>

                    <td className="px-3.5 py-2.5 min-w-[200px]">
                      <input
                        defaultValue={d.motor_notes || ''}
                        placeholder="Ej. Invertir fases U/V, rampa 1.5 s..."
                        onBlur={(e) => {
                          if (e.target.value !== (d.motor_notes || '')) {
                            patchDrive(d.id, { motor_notes: e.target.value });
                          }
                        }}
                        className="w-full min-h-[32px] rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs text-white"
                      />
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
