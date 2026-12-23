import { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cylinder,
  FileText,
  GitBranch,
  Network,
  Play,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  XCircle,
} from 'lucide-react';
import { api } from '../api/client';
import { BusBadge } from '../components/common/StatusBadge';
import { SearchableSelect } from '../components/common/SearchableSelect';
import { useProjectStore, useUiStore } from '../store/stores';
import type {
  ActuatorItem,
  ChatteringReport,
  FieldbusDiagnostics,
  InterlockEvalNode,
  InterlockEvalResult,
  InterlockTreeItem,
  NCRestReport,
} from '../types';

type DiagTab = 'nc' | 'fieldbus' | 'chatter' | 'actuators' | 'interlocks';

export function DiagnosticsPage() {
  const { activeProjectId, signals, schematics } = useProjectStore();
  const hasSchematics = schematics.length > 0;
  const { showToast, setMockDrawerOpen, openSchematicViewer } = useUiStore();

  const [tab, setTab] = useState<DiagTab>('fieldbus');
  const [ncReport, setNcReport] = useState<NCRestReport | null>(null);
  const [chatter, setChatter] = useState<ChatteringReport | null>(null);
  const [fieldbus, setFieldbus] = useState<FieldbusDiagnostics | null>(null);
  const [actuators, setActuators] = useState<ActuatorItem[]>([]);
  const [interlocks, setInterlocks] = useState<InterlockTreeItem[]>([]);
  const [activeEval, setActiveEval] = useState<InterlockEvalResult | null>(null);
  const [selectedTreeId, setSelectedTreeId] = useState<number | null>(null);
  const [testingActId, setTestingActId] = useState<number | null>(null);

  // Add actuator form
  const [showActForm, setShowActForm] = useState(false);
  const [actName, setActName] = useState('');
  const [actDoExt, setActDoExt] = useState<number>(0);
  const [actDiRet, setActDiRet] = useState<number>(0);
  const [actDiExt, setActDiExt] = useState<number>(0);

  const diSignals = signals.filter((s) => s.io_type === 'DI');
  const doSignals = signals.filter((s) => s.io_type === 'DO');

  const loadTabData = async (pid: number, activeT: DiagTab) => {
    try {
      if (activeT === 'nc') setNcReport(await api.getNCRest(pid));
      if (activeT === 'chatter') setChatter(await api.getChattering(pid));
      if (activeT === 'fieldbus') setFieldbus(await api.getFieldbusDiag(pid));
      if (activeT === 'actuators') setActuators(await api.listActuators(pid));
      if (activeT === 'interlocks') {
        const trees = await api.listInterlocks(pid);
        setInterlocks(trees);
        const tid = selectedTreeId && trees.some((t) => t.id === selectedTreeId) ? selectedTreeId : trees[0]?.id ?? null;
        setSelectedTreeId(tid);
        if (tid) setActiveEval(await api.evaluateInterlock(pid, tid));
        else setActiveEval(null);
      }
    } catch {
      // ignore transient errors during polling
    }
  };

  useEffect(() => {
    if (!activeProjectId) return;
    loadTabData(activeProjectId, tab);
    if (tab === 'chatter' || tab === 'fieldbus' || tab === 'interlocks' || tab === 'nc') {
      const id = window.setInterval(() => loadTabData(activeProjectId, tab), 1200);
      return () => window.clearInterval(id);
    }
  }, [activeProjectId, tab, selectedTreeId]);

  if (!activeProjectId) {
    return (
      <div className="mx-auto max-w-3xl p-8 text-center text-slate-400">
        Selecciona o carga un proyecto en <b>Proyectos</b> para acceder al diagnóstico online.
      </div>
    );
  }

  const handleTestActuator = async (act: ActuatorItem) => {
    setTestingActId(act.id);
    try {
      const updated = await api.testActuator(activeProjectId, act.id);
      setActuators((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      showToast(
        `${updated.name}: ${updated.last_result}`,
        updated.last_result === 'OK' ? 'ok' : 'warn',
      );
    } catch (e) {
      showToast(`Error probando actuador: ${(e as Error).message}`, 'error');
    } finally {
      setTestingActId(null);
    }
  };

  const handleCreateActuator = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!actName.trim() || !actDoExt) return;
    await api.createActuator(activeProjectId, {
      name: actName.trim(),
      actuator_type: 'cylinder_single',
      do_extend_id: actDoExt,
      di_retracted_id: actDiRet || null,
      di_extended_id: actDiExt || null,
      timeout_sec: 4.0,
    });
    setActName('');
    setShowActForm(false);
    setActuators(await api.listActuators(activeProjectId));
    showToast('Actuador creado', 'ok');
  };

  return (
    <div className="mx-auto max-w-6xl p-4 lg:p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-white">Diagnóstico Online & Redes de Campo</h1>
          <p className="text-sm text-slate-400">
            Seguridad NC, redes <b>AS-Interface (ASi)</b> e <b>IO-Link</b>, rebotes, banco de cilindros y enclavamientos.
          </p>
        </div>
        <button
          onClick={() => setMockDrawerOpen(true)}
          className="min-h-[42px] px-3 rounded-xl border border-amber-500/40 bg-amber-500/10 text-amber-300 text-xs font-bold hover:bg-amber-500/20"
        >
          Abrir Simulador (Inyectar fallos)
        </button>
      </div>

      {/* Tabs */}
      <div className="flex overflow-x-auto rounded-xl border border-slate-800 bg-slate-900 p-1 gap-1">
        {[
          { id: 'fieldbus' as DiagTab, label: 'ASi / IO-Link', icon: Network },
          { id: 'nc' as DiagTab, label: 'Chequeo NC', icon: ShieldCheck },
          { id: 'chatter' as DiagTab, label: 'Rebotes', icon: Activity },
          { id: 'actuators' as DiagTab, label: 'Cilindros', icon: Cylinder },
          { id: 'interlocks' as DiagTab, label: '¿Por qué no arranca?', icon: GitBranch },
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

      {/* ================== FIELDBUS: ASi & IO-Link ================== */}
      {tab === 'fieldbus' && fieldbus && (
        <div className="space-y-5">
          {/* ASi Section */}
          <section className="rounded-2xl border border-yellow-500/30 bg-slate-900 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg font-extrabold text-yellow-300 flex items-center gap-2">
                  <Network className="h-5 w-5" /> Red AS-Interface (ASi)
                </h2>
                <p className="text-xs text-slate-400">
                  {fieldbus.asi.total_slaves} esclavos detectados ·{' '}
                  <span className={fieldbus.asi.fault_count > 0 ? 'text-rose-400 font-bold' : 'text-emerald-400 font-bold'}>
                    {fieldbus.asi.fault_count} incidencias
                  </span>
                </p>
              </div>
              <button
                onClick={() => loadTabData(activeProjectId, 'fieldbus')}
                className="min-h-[38px] px-3 rounded-lg border border-slate-700 bg-slate-950 text-xs font-bold text-slate-200 flex items-center gap-1.5"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Refrescar
              </button>
            </div>

            {fieldbus.asi.address_zero_detected && (
              <div className="rounded-xl border-2 border-yellow-400 bg-yellow-950/40 p-3 flex items-center gap-3 text-yellow-200 text-sm font-bold">
                <AlertTriangle className="h-6 w-6 text-yellow-400 shrink-0" />
                ALERTA ASi: Esclavo nuevo sin direccionar detectado en <b>Dirección 0</b>. Asigna dirección A/B antes de pasar a automático.
              </div>
            )}

            {fieldbus.asi.slaves.length === 0 ? (
              <div className="text-sm text-slate-500">Sin señales asignadas a bus ASi en este proyecto.</div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {fieldbus.asi.slaves.map((sl) => {
                  const isOk = sl.status === 'OK';
                  return (
                    <div
                      key={`${sl.master}|${sl.node}`}
                      className={`rounded-xl border p-3.5 space-y-2 ${
                        isOk ? 'border-slate-700 bg-slate-950' : 'border-rose-500 bg-rose-950/25'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono-ind font-black text-base text-yellow-300">
                          Esclavo {sl.node}
                        </span>
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-extrabold uppercase ${
                            isOk
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : 'bg-rose-600 text-white'
                          }`}
                        >
                          {sl.status}
                        </span>
                      </div>
                      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-400">
                        <span className="truncate">{sl.master} · {sl.device_model || 'Módulo ASi'}</span>
                        {hasSchematics && (
                          <button
                            onClick={() => openSchematicViewer({ query: sl.master, busType: 'ASI', busNode: sl.node })}
                            className="shrink-0 inline-flex items-center gap-1 px-2 py-0.5 rounded border border-amber-500/35 bg-amber-500/10 hover:bg-amber-500/25 text-amber-300 text-[10px] font-bold"
                          >
                            <FileText className="h-3 w-3" /> Esquema
                          </button>
                        )}
                      </div>
                      <div className="space-y-1 pt-1 border-t border-slate-800">
                        {sl.signals.map((s) => (
                          <div key={s.signal_id} className="flex items-center justify-between text-xs gap-2">
                            <span className="truncate text-slate-200">
                              <span className="font-mono-ind text-slate-500 mr-1">{s.bus_port_bit || s.io_type}</span>
                              {s.tag}
                            </span>
                            <span
                              className={`h-2.5 w-2.5 rounded-full shrink-0 ${
                                s.bool_value ? 'bg-emerald-400 shadow-[0_0_6px_#34d399]' : 'bg-slate-600'
                              }`}
                            />
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* IO-Link Section */}
          <section className="rounded-2xl border border-cyan-500/30 bg-slate-900 p-5 space-y-4">
            <div>
              <h2 className="text-lg font-extrabold text-cyan-300 flex items-center gap-2">
                <Network className="h-5 w-5" /> Maestro y Puertos IO-Link
              </h2>
              <p className="text-xs text-slate-400">
                {fieldbus.iolink.total_ports} puertos configurados ·{' '}
                <span className={fieldbus.iolink.fault_count > 0 ? 'text-rose-400 font-bold' : 'text-emerald-400 font-bold'}>
                  {fieldbus.iolink.fault_count} incidencias
                </span>
              </p>
            </div>

            {fieldbus.iolink.ports.length === 0 ? (
              <div className="text-sm text-slate-500">Sin dispositivos IO-Link asignados en este proyecto.</div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {fieldbus.iolink.ports.map((p) => {
                  const isOk = p.status === 'OPERATE';
                  const isWarn = p.status === 'EVENT_WARNING';
                  return (
                    <div
                      key={`${p.master}|${p.port}`}
                      className={`rounded-xl border p-4 space-y-2 ${
                        isOk
                          ? 'border-slate-700 bg-slate-950'
                          : isWarn
                            ? 'border-amber-400 bg-amber-950/20'
                            : 'border-rose-500 bg-rose-950/25'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <span className="font-mono-ind font-black text-base text-cyan-300">
                            Puerto {p.port}
                          </span>
                          <span className="ml-2 text-xs text-slate-400">{p.master}</span>
                        </div>
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-extrabold uppercase ${
                            isOk
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : isWarn
                                ? 'bg-amber-500 text-slate-950'
                                : 'bg-rose-600 text-white'
                          }`}
                        >
                          {p.status}
                        </span>
                      </div>
                      <div className="flex items-center justify-between gap-2 text-xs font-semibold text-slate-200">
                        <span className="truncate">{p.device_model || 'Dispositivo IO-Link'}</span>
                        {hasSchematics && (
                          <button
                            onClick={() => openSchematicViewer({ query: p.master, busType: 'IOLINK', busNode: p.port })}
                            className="shrink-0 inline-flex items-center gap-1 px-2 py-0.5 rounded border border-amber-500/35 bg-amber-500/10 hover:bg-amber-500/25 text-amber-300 text-[10px] font-bold"
                          >
                            <FileText className="h-3 w-3" /> Esquema
                          </button>
                        )}
                      </div>
                      {p.event_text && (
                        <div className="rounded-lg bg-black/30 px-2.5 py-1.5 text-[11px] font-mono-ind text-amber-200">
                          [{p.event_code}] {p.event_text}
                        </div>
                      )}
                      <div className="space-y-1 pt-1 border-t border-slate-800">
                        {p.signals.map((s) => (
                          <div key={s.signal_id} className="flex items-center justify-between text-xs gap-2">
                            <span className="truncate text-slate-300">
                              <span className="font-mono-ind text-slate-500 mr-1">{s.bus_port_bit || s.io_type}</span>
                              {s.tag}
                            </span>
                            <span className="font-mono-ind font-bold text-cyan-200">
                              {s.io_type === 'AI' || s.io_type === 'AO'
                                ? `${s.eng_value?.toFixed(2) ?? '-'} ${s.eng_unit}`
                                : s.bool_value
                                  ? '1'
                                  : '0'}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}

      {/* ================== NC REST CHECK ================== */}
      {tab === 'nc' && ncReport && (
        <div className="space-y-4">
          <div
            className={`rounded-2xl border-2 p-4 flex flex-wrap items-center justify-between gap-3 ${
              ncReport.all_ok
                ? 'border-emerald-500/70 bg-emerald-950/30 text-emerald-200'
                : 'border-rose-500 bg-rose-950/40 text-rose-200'
            }`}
          >
            <div className="flex items-center gap-3">
              {ncReport.all_ok ? (
                <ShieldCheck className="h-8 w-8 text-emerald-400 shrink-0" />
              ) : (
                <ShieldAlert className="h-8 w-8 text-rose-400 shrink-0" />
              )}
              <div>
                <div className="text-lg font-extrabold">
                  {ncReport.all_ok
                    ? 'Todas las señales NC están sanas en reposo (1)'
                    : `${ncReport.fault_count} señal(es) NC abierta(s) o en fallo`}
                </div>
                <div className="text-xs opacity-80">
                  Verificadas: {ncReport.healthy_count} / {ncReport.total_nc} señales de seguridad/térmicos/presostatos
                </div>
              </div>
            </div>
            <button
              onClick={() => loadTabData(activeProjectId, 'nc')}
              className="min-h-[42px] px-4 rounded-xl bg-black/30 hover:bg-black/50 text-white text-xs font-bold flex items-center gap-1.5"
            >
              <RefreshCw className="h-4 w-4" /> Comprobar ahora
            </button>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
            <div className="divide-y divide-slate-800">
              {ncReport.items.map((it) => (
                <div key={it.signal_id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-white text-sm">{it.tag}</span>
                      <span className="font-mono-ind text-xs text-sky-300">{it.address}</span>
                      <BusBadge busType={it.bus_type} node={it.bus_node_address} />
                    </div>
                    <div className="text-xs text-slate-400">
                      {it.description} · Armario {it.cabinet || '-'} · Hilo {it.wire_number || '-'}
                    </div>
                  </div>
                  <span
                    className={`rounded-lg px-3 py-1.5 text-xs font-extrabold uppercase ${
                      it.healthy ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-600 text-white'
                    }`}
                  >
                    {it.healthy ? 'SANO (1)' : 'ABIERTO (0)'}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ================== CHATTERING ================== */}
      {tab === 'chatter' && chatter && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h2 className="text-base font-extrabold text-white">Entradas con rebotes (últimos {chatter.window_sec}s)</h2>
                <p className="text-xs text-slate-400">Umbral: ≥ {chatter.min_toggles} flancos en la ventana.</p>
              </div>
              <span className="rounded-lg bg-slate-800 px-3 py-1 font-mono-ind text-sm font-bold text-slate-200">
                {chatter.count} detectadas
              </span>
            </div>
            {chatter.items.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">
                Sin rebotes anormales detectados. Puedes activar <b>Chattering</b> en el panel <b>Simulador</b> para probar esta vista.
              </div>
            ) : (
              <div className="space-y-2">
                {chatter.items.map((it) => (
                  <div
                    key={it.signal_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/50 bg-rose-950/25 px-4 py-3"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-white">{it.tag}</span>
                        <span className="font-mono-ind text-xs text-rose-300">{it.address}</span>
                        <BusBadge busType={it.bus_type} node={it.bus_node_address} />
                      </div>
                      <div className="text-xs text-slate-300">{it.description}</div>
                    </div>
                    <div className="flex items-center gap-3 font-mono-ind">
                      <span className="text-sm font-bold text-rose-300">{it.toggles} flancos · ~{it.hz} Hz</span>
                      <span className={`rounded px-2 py-1 text-[10px] font-extrabold ${it.severity === 'CRITICAL' ? 'bg-rose-600 text-white' : 'bg-amber-500 text-slate-950'}`}>
                        {it.severity}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ================== ACTUATORS / CYLINDERS ================== */}
      {tab === 'actuators' && (
        <div className="space-y-4">
          <div className="flex justify-end">
            <button
              onClick={() => {
                setShowActForm(!showActForm);
                if (!actDoExt && doSignals[0]) setActDoExt(doSignals[0].id);
              }}
              className="min-h-[42px] px-3 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs font-bold text-slate-100 flex items-center gap-1.5"
            >
              <Plus className="h-4 w-4 text-sky-400" /> Nuevo actuador
            </button>
          </div>

          {showActForm && (
            <form onSubmit={handleCreateActuator} className="rounded-2xl border border-slate-700 bg-slate-900 p-4 grid grid-cols-1 sm:grid-cols-4 gap-3">
              <input
                required
                value={actName}
                onChange={(e) => setActName(e.target.value)}
                placeholder="Nombre cilindro"
                className="min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <SearchableSelect
                value={String(actDoExt)}
                onChange={(val) => setActDoExt(Number(val))}
                options={[
                  { value: '0', label: 'DO Avance...' },
                  ...doSignals.map((s) => ({
                    value: String(s.id),
                    label: `${s.tag} (${s.address})`,
                    sublabel: s.description || undefined,
                    keywords: [s.tag, s.address, s.description, s.wire_number, s.bus_node_address]
                      .filter(Boolean)
                      .join(' '),
                  })),
                ]}
                placeholder="DO Avance..."
                searchPlaceholder="Buscar DO, comentario, %Q..."
                buttonClassName="min-h-[42px] px-2 text-xs"
                ariaLabel="DO de avance"
              />
              <SearchableSelect
                value={String(actDiRet)}
                onChange={(val) => setActDiRet(Number(val))}
                options={[
                  { value: '0', label: 'DI Retraído (opcional)' },
                  ...diSignals.map((s) => ({
                    value: String(s.id),
                    label: `${s.tag} (${s.address})`,
                    sublabel: s.description || undefined,
                    keywords: [s.tag, s.address, s.description, s.wire_number, s.bus_node_address]
                      .filter(Boolean)
                      .join(' '),
                  })),
                ]}
                placeholder="DI Retraído (opcional)"
                searchPlaceholder="Buscar DI, comentario, %I..."
                buttonClassName="min-h-[42px] px-2 text-xs"
                ariaLabel="DI retraído"
              />
              <div className="flex gap-2">
                <SearchableSelect
                  value={String(actDiExt)}
                  onChange={(val) => setActDiExt(Number(val))}
                  options={[
                    { value: '0', label: 'DI Avanzado (opc.)' },
                    ...diSignals.map((s) => ({
                      value: String(s.id),
                      label: `${s.tag} (${s.address})`,
                      sublabel: s.description || undefined,
                      keywords: [s.tag, s.address, s.description, s.wire_number, s.bus_node_address]
                        .filter(Boolean)
                        .join(' '),
                    })),
                  ]}
                  placeholder="DI Avanzado (opc.)"
                  searchPlaceholder="Buscar DI, comentario, %I..."
                  className="flex-1 min-w-0"
                  buttonClassName="min-h-[42px] px-2 text-xs"
                  ariaLabel="DI avanzado"
                />
                <button type="submit" className="min-h-[42px] px-3 rounded-lg bg-sky-500 text-slate-950 font-extrabold text-xs">
                  Crear
                </button>
              </div>
            </form>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {actuators.map((act) => {
              const ok = act.last_result === 'OK';
              const untested = act.last_result === 'UNTESTED';
              return (
                <div
                  key={act.id}
                  className={`rounded-2xl border p-5 space-y-3 ${
                    untested
                      ? 'border-slate-800 bg-slate-900'
                      : ok
                        ? 'border-emerald-500/60 bg-emerald-950/15'
                        : 'border-rose-500 bg-rose-950/25'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-lg font-extrabold text-white">{act.name}</h3>
                      <div className="text-xs font-mono-ind text-slate-400">
                        Bobina: {act.do_extend_tag} · Ret: {act.di_retracted_tag || '-'} · Ext: {act.di_extended_tag || '-'}
                      </div>
                    </div>
                    <button
                      onClick={async () => {
                        await api.deleteActuator(activeProjectId, act.id);
                        setActuators((p) => p.filter((x) => x.id !== act.id));
                      }}
                      className="p-2 text-slate-500 hover:text-rose-400"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-center font-mono-ind">
                    <div className="rounded-lg bg-slate-950 border border-slate-800 p-2">
                      <div className="text-[10px] text-slate-500">AVANCE</div>
                      <div className="text-sm font-bold text-white">
                        {act.last_extend_ms !== null ? `${Math.round(act.last_extend_ms)} ms` : '—'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-950 border border-slate-800 p-2">
                      <div className="text-[10px] text-slate-500">RETROCESO</div>
                      <div className="text-sm font-bold text-white">
                        {act.last_retract_ms !== null ? `${Math.round(act.last_retract_ms)} ms` : '—'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-950 border border-slate-800 p-2">
                      <div className="text-[10px] text-slate-500">RESULTADO</div>
                      <div className={`text-xs font-extrabold ${ok ? 'text-emerald-400' : untested ? 'text-slate-400' : 'text-rose-400'}`}>
                        {act.last_result}
                      </div>
                    </div>
                  </div>

                  {act.last_message && (
                    <div className="text-xs text-slate-200 bg-black/25 rounded-lg p-2.5">{act.last_message}</div>
                  )}

                  <button
                    onClick={() => handleTestActuator(act)}
                    disabled={testingActId === act.id}
                    className="w-full min-h-[48px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold text-sm flex items-center justify-center gap-2 disabled:opacity-50"
                  >
                    <Play className="h-4 w-4" />
                    {testingActId === act.id ? 'Ejecutando ciclo...' : 'Ejecutar Ciclo Seguro'}
                  </button>
                </div>
              );
            })}
            {actuators.length === 0 && (
              <div className="text-sm text-slate-500">Sin actuadores configurados todavía.</div>
            )}
          </div>
        </div>
      )}

      {/* ================== INTERLOCKS: WHY WON'T IT START? ================== */}
      {tab === 'interlocks' && (
        <div className="space-y-4">
          {interlocks.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {interlocks.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setSelectedTreeId(t.id)}
                  className={`min-h-[40px] px-3 rounded-lg border text-xs font-bold ${
                    selectedTreeId === t.id
                      ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                      : 'border-slate-700 bg-slate-900 text-slate-300'
                  }`}
                >
                  {t.name}
                </button>
              ))}
            </div>
          )}

          {!activeEval ? (
            <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">
              Sin árboles de enclavamientos configurados. Carga el Proyecto Demo para ver un árbol de condiciones listo.
            </div>
          ) : (
            <div className="space-y-4">
              <div
                className={`rounded-2xl border-2 p-4 flex items-center gap-3 ${
                  activeEval.can_start
                    ? 'border-emerald-500 bg-emerald-950/30 text-emerald-200'
                    : 'border-rose-500 bg-rose-950/40 text-rose-200'
                }`}
              >
                {activeEval.can_start ? (
                  <CheckCircle2 className="h-8 w-8 text-emerald-400 shrink-0" />
                ) : (
                  <XCircle className="h-8 w-8 text-rose-400 shrink-0" />
                )}
                <div>
                  <div className="text-lg font-extrabold uppercase tracking-wide">
                    {activeEval.can_start
                      ? 'Permisivos OK — La máquina puede arrancar'
                      : `BLOQUEADO (${activeEval.blocking_count} condición(es) impiden el arranque)`}
                  </div>
                  <div className="text-xs opacity-80">{activeEval.description}</div>
                </div>
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
                <InterlockNodeView node={activeEval.root} depth={0} />
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function InterlockNodeView({ node, depth }: { node: InterlockEvalNode; depth: number }) {
  const isLeaf = typeof node.signal_id === 'number';
  if (isLeaf) {
    return (
      <div
        className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs ${
          node.passing
            ? 'border-emerald-500/40 bg-emerald-950/20 text-emerald-200'
            : 'border-rose-500 bg-rose-950/40 text-rose-200 font-bold'
        }`}
      >
        <div className="flex flex-wrap items-center gap-2">
          {node.passing ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
          ) : (
            <XCircle className="h-4 w-4 text-rose-400 shrink-0" />
          )}
          <span>{node.label}</span>
          <span className="font-mono-ind text-[11px] opacity-80">
            ({node.tag} · {node.address})
          </span>
          <BusBadge busType={node.bus_type} node={node.bus_node_address} />
        </div>
        <span className="font-mono-ind">
          {String(node.actual_value)} / esp. {String(node.expected_value)}
        </span>
      </div>
    );
  }
  return (
    <div className={depth > 0 ? 'pl-4 border-l-2 border-slate-700 space-y-2' : 'space-y-2'}>
      <div className="flex items-center gap-2 text-sm font-extrabold">
        <span
          className={`rounded px-1.5 py-0.5 font-mono-ind text-[10px] ${
            node.passing ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-600 text-white'
          }`}
        >
          {node.op}
        </span>
        <span className={node.passing ? 'text-white' : 'text-rose-300'}>{node.label}</span>
      </div>
      <div className="space-y-2">
        {node.children?.map((ch) => (
          <InterlockNodeView key={ch.id} node={ch} depth={depth + 1} />
        ))}
      </div>
    </div>
  );
}
