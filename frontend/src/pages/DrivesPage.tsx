import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  ClipboardCheck,
  Cog,
  FileText,
  Plus,
  Search,
  Trash2,
  Wrench,
} from 'lucide-react';
import { api } from '../api/client';
import { SearchableSelect } from '../components/common/SearchableSelect';
import { useProjectStore, useUiStore } from '../store/stores';
import type {
  DriveAsset,
  DriveCategory,
  DriveFaultEntry,
  DrivePlaybook,
  DriveSizingResult,
  DriveStatus,
  DriveVendor,
} from '../types';

type SubTab = 'assets' | 'sizing' | 'playbook' | 'faults';

const STATUS_BADGE: Record<DriveStatus, string> = {
  PENDING: 'bg-slate-800 text-slate-300 border-slate-600',
  WIRING_OK: 'bg-sky-500/20 text-sky-300 border-sky-500/40',
  TUNED: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/50',
  FAULT: 'bg-rose-500/20 text-rose-300 border-rose-500/50',
};

const SIZING_BADGE: Record<string, string> = {
  OK: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/50',
  WARNING: 'bg-amber-500/20 text-amber-300 border-amber-500/50',
  CRITICAL: 'bg-rose-600 text-white border-rose-400',
};

export function DrivesPage() {
  const { activeProjectId, schematics } = useProjectStore();
  const hasSchematics = schematics.length > 0;
  const { showToast, openSchematicViewer } = useUiStore();

  const [tab, setTab] = useState<SubTab>('assets');
  const [categoryFilter, setCategoryFilter] = useState<'all' | 'servo' | 'vfd'>('all');
  const [drives, setDrives] = useState<DriveAsset[]>([]);
  const [selectedDriveId, setSelectedDriveId] = useState<number | null>(null);
  const [showAdd, setShowAdd] = useState(false);

  // Add form
  const [newTag, setNewTag] = useState('');
  const [newName, setNewName] = useState('');
  const [newCat, setNewCat] = useState<DriveCategory>('servo');
  const [newVendor, setNewVendor] = useState<DriveVendor>('siemens');
  const [newModel, setNewModel] = useState('S200');
  const [newRef, setNewRef] = useState('');

  // Sizing calculator state
  const [szPower, setSzPower] = useState(0.75);
  const [szRatedT, setSzRatedT] = useState(2.39);
  const [szPeakT, setSzPeakT] = useState(7.16);
  const [szRpm, setSzRpm] = useState(3000);
  const [szJm, setSzJm] = useState(0.88);
  const [szJl, setSzJl] = useState(22);
  const [szRatio, setSzRatio] = useState(5);
  const [szLoadT, setSzLoadT] = useState(1.5);
  const [szAccel, setSzAccel] = useState(0.25);
  const [szVert, setSzVert] = useState(false);
  const [sizingRes, setSizingRes] = useState<DriveSizingResult | null>(null);

  // Playbook state
  const [pbCat, setPbCat] = useState<DriveCategory>('servo');
  const [pbVendor, setPbVendor] = useState<DriveVendor>('siemens');
  const [playbook, setPlaybook] = useState<DrivePlaybook | null>(null);

  // Fault search state
  const [faultQ, setFaultQ] = useState('');
  const [faultVendor, setFaultVendor] = useState('');
  const [faultCat, setFaultCat] = useState('');
  const [faults, setFaults] = useState<DriveFaultEntry[]>([]);

  const selectedDrive = drives.find((d) => d.id === selectedDriveId) ?? null;

  const loadDrives = async () => {
    if (!activeProjectId) return;
    const list = await api.listDrives(activeProjectId);
    setDrives(list);
    if (!selectedDriveId && list.length > 0) setSelectedDriveId(list[0].id);
  };

  useEffect(() => {
    loadDrives();
  }, [activeProjectId]);

  useEffect(() => {
    if (!selectedDrive) return;
    setSzPower(selectedDrive.motor_power_kw);
    setSzRatedT(selectedDrive.rated_torque_nm);
    setSzPeakT(selectedDrive.peak_torque_nm);
    setSzRpm(selectedDrive.rated_rpm);
    setSzJm(selectedDrive.motor_inertia_kgcm2);
    setSzJl(selectedDrive.load_inertia_kgcm2);
    setSzRatio(selectedDrive.gear_ratio);
    setSzLoadT(selectedDrive.load_torque_nm);
    setSzAccel(selectedDrive.accel_time_sec);
    setSzVert(selectedDrive.vertical_axis);
    setPbCat(selectedDrive.drive_category);
    setPbVendor(selectedDrive.vendor);
  }, [selectedDriveId]);

  useEffect(() => {
    api
      .evaluateSizing({
        motor_power_kw: szPower,
        rated_torque_nm: szRatedT,
        peak_torque_nm: szPeakT,
        rated_rpm: szRpm,
        motor_inertia_kgcm2: szJm,
        load_inertia_kgcm2: szJl,
        gear_ratio: szRatio,
        load_torque_nm: szLoadT,
        accel_time_sec: szAccel,
        vertical_axis: szVert,
      })
      .then(setSizingRes)
      .catch(() => undefined);
  }, [szPower, szRatedT, szPeakT, szRpm, szJm, szJl, szRatio, szLoadT, szAccel, szVert]);

  useEffect(() => {
    api.getDrivePlaybook(pbCat, pbVendor).then(setPlaybook).catch(() => undefined);
  }, [pbCat, pbVendor]);

  useEffect(() => {
    api.searchDriveFaults(faultQ, faultVendor, faultCat).then(setFaults).catch(() => undefined);
  }, [faultQ, faultVendor, faultCat]);

  const handleAddDrive = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !newTag.trim()) return;
    const created = await api.createDrive(activeProjectId, {
      tag: newTag.trim(),
      name: newName.trim() || newTag.trim(),
      drive_category: newCat,
      vendor: newVendor,
      model: newModel.trim(),
      reference: newRef.trim(),
    });
    setDrives((p) => [...p, created]);
    setSelectedDriveId(created.id);
    setNewTag('');
    setNewName('');
    setNewRef('');
    setShowAdd(false);
    showToast(`Equipo ${created.tag} añadido`, 'ok');
  };

  const handleSaveSizingToDrive = async () => {
    if (!selectedDrive) return;
    const updated = await api.updateDrive(selectedDrive.id, {
      motor_power_kw: szPower,
      rated_torque_nm: szRatedT,
      peak_torque_nm: szPeakT,
      rated_rpm: szRpm,
      motor_inertia_kgcm2: szJm,
      load_inertia_kgcm2: szJl,
      gear_ratio: szRatio,
      load_torque_nm: szLoadT,
      accel_time_sec: szAccel,
      vertical_axis: szVert,
    });
    setDrives((p) => p.map((d) => (d.id === updated.id ? updated : d)));
    showToast(`Dimensionado guardado en ${updated.tag}`, 'ok');
  };

  const handleToggleChecklist = async (stepId: string) => {
    if (!selectedDrive) return;
    const next = { ...selectedDrive.checklist, [stepId]: !selectedDrive.checklist[stepId] };
    const updated = await api.updateDrive(selectedDrive.id, { checklist: next });
    setDrives((p) => p.map((d) => (d.id === updated.id ? updated : d)));
  };

  const handleStatusChange = async (drive: DriveAsset, st: DriveStatus) => {
    const updated = await api.updateDrive(drive.id, { commissioning_status: st });
    setDrives((p) => p.map((d) => (d.id === updated.id ? updated : d)));
    showToast(`${drive.tag} → ${st}`, st === 'TUNED' ? 'ok' : 'info');
  };

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 lg:py-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-white">
            Servos & Variadores — Asistente de Puesta en Marcha
          </h1>
          <p className="text-sm text-slate-400">
            Siemens (<b>S200/S210, G120C</b>), Omron (<b>1S/G5, MX2</b>) y Lenze (<b>i550/Motec</b>):
            dimensionado de inercia/par, checklist de conexionado, autotune y diagnóstico de fallos.
          </p>
        </div>
        {selectedDrive && (
          <div className="rounded-xl border border-amber-500/40 bg-amber-950/20 px-3 py-2 text-xs">
            <span className="text-slate-400">Equipo activo: </span>
            <span className="font-mono-ind font-bold text-amber-300">
              {selectedDrive.tag} · {selectedDrive.vendor.toUpperCase()} {selectedDrive.model}
            </span>
          </div>
        )}
      </div>

      {/* Sub-tabs */}
      <div className="flex overflow-x-auto rounded-xl border border-slate-800 bg-slate-900 p-1 gap-1">
        {[
          { id: 'assets' as SubTab, label: 'Equipos del Proyecto', icon: Cog },
          { id: 'sizing' as SubTab, label: 'Dimensionado (Inercia / Par)', icon: Calculator },
          { id: 'playbook' as SubTab, label: 'Conexionado & Autotune', icon: ClipboardCheck },
          { id: 'faults' as SubTab, label: 'Fallos y Síntomas', icon: Wrench },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`min-h-[44px] shrink-0 px-3.5 rounded-lg flex items-center gap-2 text-xs sm:text-sm font-bold transition ${
                active ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <Icon className="h-4 w-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* ================== ASSETS ================== */}
      {tab === 'assets' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex rounded-xl border border-slate-800 bg-slate-900 p-1 gap-1">
              {[
                {
                  id: 'all' as const,
                  label: `Todos (${drives.length})`,
                  activeCls: 'bg-slate-700 text-white',
                },
                {
                  id: 'servo' as const,
                  label: `Servos (${drives.filter((x) => x.drive_category === 'servo').length})`,
                  activeCls: 'bg-violet-600 text-white',
                },
                {
                  id: 'vfd' as const,
                  label: `Variadores (${drives.filter((x) => x.drive_category !== 'servo').length})`,
                  activeCls: 'bg-sky-500 text-slate-950',
                },
              ].map((f) => {
                const active = categoryFilter === f.id;
                return (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setCategoryFilter(f.id)}
                    className={`min-h-[34px] px-3 rounded-lg text-xs font-bold transition ${
                      active ? f.activeCls : 'text-slate-400 hover:text-slate-100'
                    }`}
                  >
                    {f.label}
                  </button>
                );
              })}
            </div>
            <button
              onClick={() => setShowAdd(!showAdd)}
              disabled={!activeProjectId}
              className="min-h-[42px] px-4 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs font-bold text-slate-100 flex items-center gap-1.5 disabled:opacity-40"
            >
              <Plus className="h-4 w-4 text-sky-400" /> Añadir Servo / Variador
            </button>
          </div>

          {showAdd && (
            <form onSubmit={handleAddDrive} className="rounded-2xl border border-slate-700 bg-slate-900 p-4 grid grid-cols-1 sm:grid-cols-6 gap-2.5">
              <input
                required
                value={newTag}
                onChange={(e) => setNewTag(e.target.value)}
                placeholder="Tag (ej. 316M1)"
                className="min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
              />
              <input
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Descripción"
                className="min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <SearchableSelect
                value={newCat}
                onChange={(val) => setNewCat(val as DriveCategory)}
                options={[
                  { value: 'servo', label: 'Servo' },
                  { value: 'vfd', label: 'Variador (VFD)' },
                ]}
                searchPlaceholder="Tipo..."
                buttonClassName="min-h-[40px] px-2 text-xs"
                ariaLabel="Tipo de accionamiento"
              />
              <SearchableSelect
                value={newVendor}
                onChange={(val) => setNewVendor(val as DriveVendor)}
                options={[
                  { value: 'siemens', label: 'Siemens' },
                  { value: 'omron', label: 'Omron' },
                  { value: 'lenze', label: 'Lenze' },
                ]}
                searchPlaceholder="Fabricante..."
                buttonClassName="min-h-[40px] px-2 text-xs"
                ariaLabel="Fabricante"
              />
              <input
                value={newModel}
                onChange={(e) => setNewModel(e.target.value)}
                placeholder="Modelo (S200/1S/G120C/i550)"
                className="min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <button type="submit" className="min-h-[40px] rounded-lg bg-sky-500 text-slate-950 font-extrabold text-xs">
                Guardar
              </button>
            </form>
          )}

          {drives.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">
              No hay servos ni variadores en este proyecto. Carga el <b>Proyecto Demo</b> o importa un libro <b>RESUMEN.xlsm</b> con hojas de servos/variadores.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
              {drives
                .filter((d) =>
                  categoryFilter === 'all'
                    ? true
                    : categoryFilter === 'servo'
                      ? d.drive_category === 'servo'
                      : d.drive_category !== 'servo',
                )
                .map((d) => {
                  const isSel = d.id === selectedDriveId;
                  const isServo = d.drive_category === 'servo';
                  return (
                    <div
                      key={d.id}
                      onClick={() => setSelectedDriveId(d.id)}
                      className={`cursor-pointer rounded-2xl border border-l-4 p-5 space-y-3 transition ${
                        isServo
                          ? isSel
                            ? 'border-amber-500 border-l-violet-500 ring-1 ring-amber-400/50 bg-violet-950/25 shadow-lg shadow-amber-500/10'
                            : 'border-violet-500/45 border-l-violet-500 bg-violet-950/25 hover:border-violet-400'
                          : isSel
                            ? 'border-amber-500 border-l-sky-500/70 bg-slate-900 shadow-lg shadow-amber-500/10'
                            : 'border-slate-800 border-l-sky-500/70 bg-slate-900/70 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono-ind text-base font-black text-white">{d.tag}</span>
                            {d.plc_ref && (
                              <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
                                {d.plc_ref}
                              </span>
                            )}
                            <span
                              className={
                                isServo
                                  ? 'rounded border border-violet-500/50 bg-violet-500/20 px-2 py-0.5 text-[10px] font-extrabold uppercase text-violet-200'
                                  : 'rounded border border-sky-500/35 bg-sky-500/15 px-2 py-0.5 text-[10px] font-bold uppercase text-sky-300'
                              }
                            >
                              {isServo ? 'SERVO' : 'VFD'} · {d.vendor} {d.model}
                            </span>
                          {d.vertical_axis && (
                            <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-bold text-amber-300">
                              VERTICAL
                            </span>
                          )}
                        </div>
                        <div className="text-sm text-slate-300 mt-0.5">{d.name}</div>
                        <div className="text-[11px] font-mono-ind text-slate-500">
                          {d.reference || '-'} {d.ip_address ? `· ${d.ip_address}` : ''}
                        </div>
                      </div>
                      <button
                        onClick={async (e) => {
                          e.stopPropagation();
                          await api.deleteDrive(d.id);
                          setDrives((p) => p.filter((x) => x.id !== d.id));
                        }}
                        className="p-2 text-slate-500 hover:text-rose-400"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-xs font-mono-ind">
                      <span className={`rounded border px-2 py-0.5 font-bold ${SIZING_BADGE[d.sizing.inertia_status]}`}>
                        Inercia {d.sizing.inertia_ratio}:1
                      </span>
                      <span className={`rounded border px-2 py-0.5 font-bold ${SIZING_BADGE[d.sizing.torque_status]}`}>
                        Pico {d.sizing.peak_torque_pct}%
                      </span>
                      <span className={`rounded border px-2 py-0.5 font-bold ${STATUS_BADGE[d.commissioning_status]}`}>
                        {d.commissioning_status}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {(['PENDING', 'WIRING_OK', 'TUNED', 'FAULT'] as DriveStatus[]).map((st) => (
                        <button
                          key={st}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleStatusChange(d, st);
                          }}
                          className={`min-h-[32px] px-2.5 rounded-lg border text-[10px] font-bold ${
                            d.commissioning_status === st
                              ? STATUS_BADGE[st]
                              : 'border-slate-700 bg-slate-950 text-slate-400 hover:text-white'
                          }`}
                        >
                          {st}
                        </button>
                      ))}
                      {hasSchematics && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            openSchematicViewer({ query: d.tag });
                          }}
                          className="min-h-[32px] px-2.5 flex items-center gap-1 rounded-lg border border-amber-500/35 bg-amber-500/10 hover:bg-amber-500/25 text-amber-300 text-[10px] font-bold ml-auto"
                          title="Ver en esquema PDF"
                        >
                          <FileText className="h-3 w-3" /> Esquema
                        </button>
                      )}
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedDriveId(d.id);
                          setTab('sizing');
                        }}
                        className={`min-h-[32px] px-2.5 rounded-lg bg-amber-500/20 text-amber-300 border border-amber-500/40 text-[10px] font-bold ${hasSchematics ? '' : 'ml-auto'}`}
                      >
                        Dimensionar
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ================== SIZING CALCULATOR ================== */}
      {tab === 'sizing' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-4">
            <h2 className="text-base font-extrabold text-white">Datos de motor y carga</h2>
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/40 bg-amber-950/30 p-3 text-xs text-amber-200">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
              <p>
                <b>Importante:</b> obtén los datos directamente de la{' '}
                <b>chapa de características del propio motor</b>. Los datos que figuran en el
                esquema eléctrico no son válidos para el dimensionado ni la parametrización.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              {[
                { label: 'Potencia motor (kW)', val: szPower, set: setSzPower, step: 0.1 },
                { label: 'Velocidad nominal (RPM)', val: szRpm, set: setSzRpm, step: 100 },
                { label: 'Par nominal (Nm)', val: szRatedT, set: setSzRatedT, step: 0.1 },
                { label: 'Par pico (Nm)', val: szPeakT, set: setSzPeakT, step: 0.1 },
                { label: 'Inercia motor Jm (kg·cm²)', val: szJm, set: setSzJm, step: 0.05 },
                { label: 'Inercia carga JL (kg·cm²)', val: szJl, set: setSzJl, step: 0.5 },
                { label: 'Reductora (i : 1)', val: szRatio, set: setSzRatio, step: 0.5 },
                { label: 'Par carga continuo (Nm)', val: szLoadT, set: setSzLoadT, step: 0.5 },
                { label: 'Tiempo aceleración (s)', val: szAccel, set: setSzAccel, step: 0.05 },
              ].map((f) => (
                <div key={f.label}>
                  <label className="block text-[11px] font-semibold text-slate-400 mb-1">{f.label}</label>
                  <input
                    type="number"
                    step={f.step}
                    value={f.val}
                    onChange={(e) => f.set(Number(e.target.value))}
                    className="w-full min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 px-3 font-mono-ind text-white"
                  />
                </div>
              ))}
              <div className="flex items-end">
                <label className="flex items-center gap-2 text-xs text-slate-200 cursor-pointer pb-2.5">
                  <input
                    type="checkbox"
                    checked={szVert}
                    onChange={(e) => setSzVert(e.target.checked)}
                    className="h-4 w-4 accent-amber-500"
                  />
                  Eje vertical (gravedad / freno)
                </label>
              </div>
            </div>
            {selectedDrive && (
              <button
                onClick={handleSaveSizingToDrive}
                className="w-full min-h-[46px] rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-extrabold text-sm"
              >
                Guardar parámetros en {selectedDrive.tag}
              </button>
            )}
          </div>

          {sizingRes && (
            <div className="space-y-4">
              <div
                className={`rounded-2xl border-2 p-4 flex items-center gap-3 ${
                  sizingRes.overall_status === 'OK'
                    ? 'border-emerald-500 bg-emerald-950/30 text-emerald-200'
                    : sizingRes.overall_status === 'WARNING'
                      ? 'border-amber-400 bg-amber-950/30 text-amber-200'
                      : 'border-rose-500 bg-rose-950/40 text-rose-200'
                }`}
              >
                {sizingRes.overall_status === 'OK' ? (
                  <CheckCircle2 className="h-8 w-8 text-emerald-400 shrink-0" />
                ) : (
                  <AlertTriangle className="h-8 w-8 shrink-0" />
                )}
                <div>
                  <div className="text-lg font-extrabold">Veredicto: {sizingRes.overall_status}</div>
                  <div className="text-xs opacity-90">
                    Inercia reflejada: {sizingRes.reflected_inertia_kgcm2} kg·cm² · Reductora mín. recomendada:{' '}
                    <b>{sizingRes.recommended_min_gear_ratio}:1</b>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 font-mono-ind">
                <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
                  <div className="text-[10px] uppercase text-slate-400">Relación de inercias (JL/i²Jm)</div>
                  <div className={`text-3xl font-black mt-1 ${sizingRes.inertia_status === 'OK' ? 'text-emerald-400' : sizingRes.inertia_status === 'WARNING' ? 'text-amber-400' : 'text-rose-400'}`}>
                    {sizingRes.inertia_ratio}:1
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1">Ideal ≤ 5:1 · Máx. 10:1</div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900 p-4">
                  <div className="text-[10px] uppercase text-slate-400">Par pico requerido</div>
                  <div className={`text-3xl font-black mt-1 ${sizingRes.torque_status === 'OK' ? 'text-emerald-400' : sizingRes.torque_status === 'WARNING' ? 'text-amber-400' : 'text-rose-400'}`}>
                    {sizingRes.peak_torque_pct}%
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1">
                    {sizingRes.peak_required_torque_nm} Nm (Acel: {sizingRes.accel_torque_nm} Nm)
                  </div>
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2">
                <div className="text-xs font-bold uppercase tracking-wider text-slate-400">Recomendaciones</div>
                {sizingRes.recommendations.map((rec, i) => (
                  <div key={i} className="text-sm text-slate-200 flex items-start gap-2">
                    <span className="text-amber-400 font-bold">•</span>
                    <span>{rec}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ================== PLAYBOOK: WIRING & AUTOTUNE ================== */}
      {tab === 'playbook' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {[
              { cat: 'servo' as DriveCategory, ven: 'siemens' as DriveVendor, label: 'Siemens Servo S200/S210' },
              { cat: 'servo' as DriveCategory, ven: 'omron' as DriveVendor, label: 'Omron Servo 1S/G5' },
              { cat: 'vfd' as DriveCategory, ven: 'siemens' as DriveVendor, label: 'Siemens VFD G120C' },
              { cat: 'vfd' as DriveCategory, ven: 'omron' as DriveVendor, label: 'Omron VFD MX2' },
              { cat: 'vfd' as DriveCategory, ven: 'lenze' as DriveVendor, label: 'Lenze VFD i550/Motec' },
            ].map((opt) => (
              <button
                key={`${opt.cat}-${opt.ven}`}
                onClick={() => {
                  setPbCat(opt.cat);
                  setPbVendor(opt.ven);
                }}
                className={`min-h-[40px] px-3 rounded-lg border text-xs font-bold ${
                  pbCat === opt.cat && pbVendor === opt.ven
                    ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                    : 'border-slate-700 bg-slate-900 text-slate-300'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {playbook && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-3">
                <h2 className="text-base font-extrabold text-white">Checklist de conexionado — {playbook.title}</h2>
                <div className="space-y-2">
                  {playbook.wiring_steps.map((st) => {
                    const checked = Boolean(selectedDrive?.checklist?.[st.id]);
                    return (
                      <label
                        key={st.id}
                        className={`flex items-start gap-3 rounded-xl border p-3 text-sm cursor-pointer transition ${
                          checked
                            ? 'border-emerald-500/50 bg-emerald-950/20 text-emerald-200'
                            : 'border-slate-800 bg-slate-950 text-slate-200 hover:border-slate-700'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => handleToggleChecklist(st.id)}
                          disabled={!selectedDrive}
                          className="mt-0.5 h-5 w-5 accent-emerald-500 shrink-0"
                        />
                        <span>{st.label}</span>
                      </label>
                    );
                  })}
                </div>
                {!selectedDrive && (
                  <p className="text-xs text-amber-300">Selecciona un equipo en "Equipos del Proyecto" para guardar el checklist.</p>
                )}
              </div>

              <div className="space-y-4">
                <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-3">
                  <h2 className="text-base font-extrabold text-amber-300">Guía paso a paso de Autotune</h2>
                  <ol className="space-y-2 text-sm text-slate-200 list-decimal list-inside">
                    {playbook.autotune_steps.map((step, i) => (
                      <li key={i} className="leading-snug">{step}</li>
                    ))}
                  </ol>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-2">
                  <h3 className="text-sm font-extrabold text-white">Parámetros clave</h3>
                  <div className="divide-y divide-slate-800 text-xs">
                    {playbook.key_params.map((kp) => (
                      <div key={kp.param} className="py-2 flex gap-3">
                        <span className="font-mono-ind font-bold text-sky-300 shrink-0 w-40">{kp.param}</span>
                        <span className="text-slate-300">{kp.desc}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ================== FAULTS & SYMPTOMS ================== */}
      {tab === 'faults' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={faultQ}
                onChange={(e) => setFaultQ(e.target.value)}
                placeholder="Buscar código (F07900, Err 16.0, 0x3210) o síntoma (vibra, STO, eje cae)..."
                className="w-full min-h-[44px] rounded-xl border border-slate-700 bg-slate-900 pl-9 pr-3 text-sm text-white"
              />
            </div>
            <SearchableSelect
              value={faultVendor}
              onChange={(val) => setFaultVendor(val)}
              options={[
                { value: '', label: 'Todos fabricantes' },
                { value: 'siemens', label: 'Siemens' },
                { value: 'omron', label: 'Omron' },
                { value: 'lenze', label: 'Lenze' },
              ]}
              searchPlaceholder="Fabricante..."
              className="min-w-[165px]"
              buttonClassName="min-h-[44px] rounded-xl bg-slate-900 px-3 text-xs font-bold"
              ariaLabel="Filtrar fallos por fabricante"
            />
            <SearchableSelect
              value={faultCat}
              onChange={(val) => setFaultCat(val)}
              options={[
                { value: '', label: 'Servos y Variadores' },
                { value: 'servo', label: 'Solo Servos' },
                { value: 'vfd', label: 'Solo Variadores' },
              ]}
              searchPlaceholder="Categoría..."
              className="min-w-[175px]"
              buttonClassName="min-h-[44px] rounded-xl bg-slate-900 px-3 text-xs font-bold"
              menuAlign="right"
              ariaLabel="Filtrar fallos por categoría"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {faults.map((f, i) => (
              <div key={`${f.code}-${i}`} className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono-ind text-sm font-black text-rose-400">{f.code}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-300">
                    {f.vendor} · {f.category}
                  </span>
                </div>
                <div className="text-sm font-bold text-white">{f.title}</div>
                <div className="text-xs text-slate-400">
                  <b className="text-slate-300">Causa:</b> {f.cause}
                </div>
                <div className="text-xs text-emerald-300 bg-emerald-950/25 border border-emerald-500/30 rounded-lg p-2">
                  <b>Acción:</b> {f.action}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
