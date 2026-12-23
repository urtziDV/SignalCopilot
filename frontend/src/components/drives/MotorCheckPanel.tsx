import { useEffect, useState } from 'react';
import {
  Check,
  Cog,
  FileText,
  RefreshCw,
  RotateCcw,
  RotateCw,
  Search,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { api } from '../../api/client';
import { useProjectStore, useUiStore } from '../../store/stores';
import type { DriveAsset, DriveDetection, DriveDetectionFeature, DriveDetectionResponse } from '../../types';

type RotFilter = 'ALL' | 'PENDING' | 'OK' | 'INVERTED';

// Module-level cache: switching tabs should not re-run PDF analysis every time.
const detectionCache = new Map<number, DriveDetectionResponse>();

function detectionTitle(label: string, feature: DriveDetectionFeature): string {
  const source = feature.sources[0];
  if (source?.type === 'schematic') {
    return `${label} detectado en ${source.filename || 'esquema'} pág. ${source.page}: ${source.evidence}`;
  }
  if (source?.type === 'signal') {
    return `${label} detectado por la señal ${source.tag}: ${source.evidence}`;
  }
  return feature.hints.length > 0 ? `${label}: ${feature.hints.join(' ')}` : `${label}: sin indicios automáticos`;
}

export function MotorCheckPanel() {
  const { activeProjectId } = useProjectStore();
  const { showToast, openSchematicViewer } = useUiStore();

  const [drives, setDrives] = useState<DriveAsset[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<RotFilter>('ALL');
  const [detections, setDetections] = useState<Record<number, DriveDetection>>({});
  const [detecting, setDetecting] = useState(false);
  const [pendingClear, setPendingClear] = useState<{
    driveId: number;
    field: 'brake_ok' | 'thermal_ok';
    tag: string;
  } | null>(null);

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

  const loadDetection = async (force = false) => {
    if (!activeProjectId) return;
    const cached = detectionCache.get(activeProjectId);
    if (!force && cached) {
      setDetections(Object.fromEntries(cached.drives.map((d) => [d.drive_id, d])));
      return;
    }
    setDetecting(true);
    try {
      const res = await api.getDriveDetection(activeProjectId);
      detectionCache.set(activeProjectId, res);
      setDetections(Object.fromEntries(res.drives.map((d) => [d.drive_id, d])));
      if (force) {
        const brakeCount = res.drives.filter((d) => d.brake.detected).length;
        const thermalCount = res.drives.filter((d) => d.thermal.detected).length;
        showToast(`Autodetección: ${brakeCount} freno(s), ${thermalCount} térmico(s)`, 'info');
      }
    } catch (e) {
      if (force) showToast(`Error en autodetección: ${(e as Error).message}`, 'error');
    } finally {
      setDetecting(false);
    }
  };

  useEffect(() => {
    load();
    if (!activeProjectId) {
      setDetections({});
      return;
    }
    void loadDetection();
    // eslint-disable-next-line react-hooks/exhaustive-deps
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

  const confirmClearFlag = async () => {
    if (!pendingClear) return;
    const payload = pendingClear.field === 'brake_ok' ? { brake_ok: null } : { thermal_ok: null };
    const label = pendingClear.field === 'brake_ok' ? 'Freno' : 'Térmico';
    await patchDrive(pendingClear.driveId, payload, `${pendingClear.tag}: ${label} en pendiente`);
    setPendingClear(null);
  };

  if (!activeProjectId) return null;

  const total = drives.length;
  const okCount = drives.filter((d) => d.rotation_status === 'OK').length;
  const invCount = drives.filter((d) => d.rotation_status === 'INVERTED').length;
  const placaCount = drives.filter(
    (d) => d.motor_power_kw > 0 && d.rated_rpm > 0 && d.rated_current_a != null,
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
        <div className={`rounded-xl border p-3 ${placaCount === total && total > 0 ? 'border-emerald-500/40 bg-slate-900' : 'border-amber-500/40 bg-slate-900'}`}>
          <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Con datos de placa</div>
          <div className={`text-2xl font-black font-mono-ind mt-0.5 ${placaCount === total && total > 0 ? 'text-emerald-400' : 'text-amber-300'}`}>
            {placaCount}/{total}
          </div>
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
            onClick={() => void loadDetection(true)}
            disabled={detecting}
            title="Analizar los esquemas PDF y las señales del proyecto para detectar freno y térmico"
            className="min-h-[36px] px-3 rounded-xl border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-xs font-bold text-sky-200 flex items-center gap-1.5 disabled:opacity-50"
          >
            <Sparkles className={`h-3.5 w-3.5 ${detecting ? 'animate-pulse' : ''}`} />
            {detecting ? 'Analizando...' : 'Autodetectar'}
          </button>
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
              <th className="px-3.5 py-2.5">
                <div>Placa motor</div>
                <div className="text-[9px] font-normal normal-case tracking-normal text-slate-500">kW · RPM · A</div>
              </th>
              <th className="px-3.5 py-2.5">Freno / Térmico</th>
              <th className="px-3.5 py-2.5">Notas de campo</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  <Cog className="h-7 w-7 mx-auto mb-2 opacity-40" />
                  Sin motores ni variadores en este proyecto. Añádelos en <b>Servos & Variadores</b> o importa un <b>RESUMEN.xlsm</b>.
                </td>
              </tr>
            ) : (
              filtered.map((d) => {
                const rot = d.rotation_status || 'PENDING';
                const isServo = d.drive_category === 'servo';
                const det = detections[d.id];
                const detSchematic = det?.schematic;
                return (
                  <tr
                    key={d.id}
                    className={
                      rot === 'INVERTED'
                        ? 'bg-rose-950/20'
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
                      {detSchematic && (
                        <button
                          type="button"
                          onClick={() =>
                            openSchematicViewer({
                              docId: detSchematic.doc_id,
                              page: detSchematic.page,
                            })
                          }
                          title={`Abrir ${detSchematic.filename} · página ${detSchematic.page}${detSchematic.title ? ` · ${detSchematic.title}` : ''}`}
                          className="mt-1 inline-flex items-center gap-1 text-[10px] font-bold text-amber-300 hover:text-amber-200 hover:underline"
                        >
                          <FileText className="h-3 w-3" /> Esquema PDF · pág. {detSchematic.page}
                        </button>
                      )}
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
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          defaultValue={d.motor_power_kw > 0 ? d.motor_power_kw : ''}
                          placeholder="kW"
                          title="Potencia nominal de placa (kW)"
                          onBlur={(e) => {
                            const v = e.target.value.trim();
                            const next = v === '' ? 0 : Number(v);
                            if (Number.isFinite(next) && next !== d.motor_power_kw) {
                              patchDrive(d.id, { motor_power_kw: next });
                            }
                          }}
                          className="w-16 min-h-[32px] rounded-lg border border-slate-700 bg-slate-950 px-2 font-mono-ind text-xs text-white"
                        />
                        <input
                          type="number"
                          step="1"
                          min="0"
                          defaultValue={d.rated_rpm > 0 ? d.rated_rpm : ''}
                          placeholder="RPM"
                          title="Velocidad nominal de placa (RPM)"
                          onBlur={(e) => {
                            const v = e.target.value.trim();
                            const next = v === '' ? 0 : Number(v);
                            if (Number.isFinite(next) && next !== d.rated_rpm) {
                              patchDrive(d.id, { rated_rpm: next });
                            }
                          }}
                          className="w-20 min-h-[32px] rounded-lg border border-slate-700 bg-slate-950 px-2 font-mono-ind text-xs text-white"
                        />
                        <input
                          type="number"
                          step="0.1"
                          min="0"
                          defaultValue={d.rated_current_a ?? ''}
                          placeholder="A"
                          title="Corriente nominal de placa (A)"
                          onBlur={(e) => {
                            const v = e.target.value.trim();
                            const next = v === '' ? null : Number(v);
                            if (next !== (d.rated_current_a ?? null)) {
                              patchDrive(d.id, { rated_current_a: next });
                            }
                          }}
                          className="w-16 min-h-[32px] rounded-lg border border-slate-700 bg-slate-950 px-2 font-mono-ind text-xs text-white"
                        />
                      </div>
                    </td>

                    <td className="px-3.5 py-2.5 whitespace-nowrap">
                      <div className="inline-flex flex-wrap items-center gap-1.5">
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
                        {d.brake_ok !== null && (
                          <button
                            type="button"
                            onClick={() => setPendingClear({ driveId: d.id, field: 'brake_ok', tag: d.tag })}
                            title="Dejar Freno en pendiente (pide confirmación)"
                            className="min-h-[30px] min-w-[28px] inline-flex items-center justify-center rounded-lg border border-amber-500/40 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20"
                          >
                            <RotateCcw className="h-3 w-3" />
                          </button>
                        )}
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
                        {d.thermal_ok !== null && (
                          <button
                            type="button"
                            onClick={() => setPendingClear({ driveId: d.id, field: 'thermal_ok', tag: d.tag })}
                            title="Dejar Térmico en pendiente (pide confirmación)"
                            className="min-h-[30px] min-w-[28px] inline-flex items-center justify-center rounded-lg border border-amber-500/40 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20"
                          >
                            <RotateCcw className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                      {det && (det.brake.detected || det.thermal.detected) && (
                        <div className="flex flex-wrap gap-1 mt-1.5">
                          {det.brake.detected && (
                            <span
                              title={detectionTitle('Freno', det.brake)}
                              className="rounded border border-sky-500/35 bg-sky-500/10 px-1.5 py-0.5 text-[9px] font-bold text-sky-300"
                            >
                              Auto: freno{det.brake.sources[0]?.page ? ` p.${det.brake.sources[0].page}` : ''}
                            </span>
                          )}
                          {det.thermal.detected && (
                            <span
                              title={detectionTitle('Térmico', det.thermal)}
                              className="rounded border border-sky-500/35 bg-sky-500/10 px-1.5 py-0.5 text-[9px] font-bold text-sky-300"
                            >
                              Auto: térmico{det.thermal.sources[0]?.page ? ` p.${det.thermal.sources[0].page}` : ''}
                            </span>
                          )}
                        </div>
                      )}
                      {det && !det.brake.detected && det.brake.hints.length > 0 && (
                        <div
                          title={det.brake.hints.join(' ')}
                          className="mt-1 text-[9px] font-bold text-amber-400/80"
                        >
                          Auto: revisar freno (eje vertical)
                        </div>
                      )}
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

      {pendingClear && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
          onClick={() => setPendingClear(null)}
        >
          <div
            className="w-full max-w-md rounded-2xl border border-amber-500/40 bg-slate-900 p-5 space-y-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
              <RotateCcw className="h-5 w-5 text-amber-400" /> Dejar en pendiente
            </h2>
            <p className="text-sm text-slate-300">
              ¿Seguro que quieres dejar{' '}
              <b className="text-white">
                {pendingClear.field === 'brake_ok' ? 'Freno' : 'Térmico'}
              </b>{' '}
              de <b className="text-white">{pendingClear.tag}</b> en pendiente?
            </p>
            <p className="text-xs text-slate-400">
              Se borrará la selección actual (OK/NOK) y quedará sin verificar.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPendingClear(null)}
                className="min-h-[42px] px-3 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={() => void confirmClearFlag()}
                className="min-h-[42px] px-4 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-extrabold flex items-center gap-1.5"
              >
                <RotateCcw className="h-4 w-4" /> Dejar en pendiente
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
