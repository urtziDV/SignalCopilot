import { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Cable,
  Cylinder,
  Gauge,
  Radio,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
import { api } from '../../api/client';
import { useLiveStore, useProjectStore, useUiStore } from '../../store/stores';
import type { MockSimState } from '../../types';
import { SearchableSelect } from '../common/SearchableSelect';
import { useShowSimulatorControls } from '../../utils/simulatorAccess';

export function MockSimulatorDrawer() {
  const { activeProjectId, signals } = useProjectStore();
  const { readings, driverType, connectionMode } = useLiveStore();
  const { mockDrawerOpen, setMockDrawerOpen, showToast } = useUiStore();
  const showSimulatorControls = useShowSimulatorControls();

  const [simState, setSimState] = useState<MockSimState | null>(null);
  const [activating, setActivating] = useState(false);
  const [cwSource, setCwSource] = useState<number>(0);
  const [cwTarget, setCwTarget] = useState<number>(0);
  const [chatSig, setChatSig] = useState<number>(0);
  const [chatHz, setChatHz] = useState<number>(4);

  const isSimulatorActive = driverType === 'mock' && connectionMode !== 'disconnected';

  const diSignals = signals.filter((s) => s.io_type === 'DI');
  const aiSignals = signals.filter((s) => s.io_type === 'AI');
  const asiNodes = Array.from(
    new Map(
      signals
        .filter((s) => s.bus_type === 'ASI')
        .map((s) => [`${s.bus_master || 'ASi-Master'}|${s.bus_node_address || '?'}`, { master: s.bus_master || 'ASi-Master', node: s.bus_node_address || '?' }]),
    ).values(),
  );
  const iolPorts = Array.from(
    new Map(
      signals
        .filter((s) => s.bus_type === 'IOLINK')
        .map((s) => [`${s.bus_master || 'IOL-Master'}|${s.bus_node_address || '?'}`, { master: s.bus_master || 'IOL-Master', port: s.bus_node_address || '?' }]),
    ).values(),
  );

  const refreshState = async () => {
    if (!activeProjectId) return;
    try {
      const st = await api.getMockState(activeProjectId);
      setSimState(st);
    } catch {
      setSimState(null);
    }
  };

  useEffect(() => {
    if (mockDrawerOpen && activeProjectId) {
      if (isSimulatorActive) {
        refreshState();
      } else {
        setSimState(null);
      }
    }
  }, [mockDrawerOpen, activeProjectId, driverType, connectionMode]);

  useEffect(() => {
    if (diSignals.length >= 2) {
      if (!cwSource) setCwSource(diSignals[0].id);
      if (!cwTarget) setCwTarget(diSignals[1].id);
      if (!chatSig) setChatSig(diSignals[6]?.id || diSignals[0].id);
    }
  }, [diSignals.length]);

  if (!mockDrawerOpen || !activeProjectId || !showSimulatorControls) return null;

  const handleActivateSimulator = async () => {
    setActivating(true);
    try {
      const res = await api.setConnectionMode(activeProjectId, 'simulator');
      useLiveStore.getState().applyDriverStatus({
        driver_type: res.driver_type,
        plc_connected: res.plc_connected,
        plc_error: res.plc_error,
        can_simulate: res.can_simulate,
        connection_mode: res.mode,
      });
      await refreshState();
      showToast(
        'Simulador interno activado (tu configuración PLC se mantiene guardada)',
        'ok',
      );
    } catch (e) {
      showToast(`Error activando simulador: ${(e as Error).message}`, 'error');
    } finally {
      setActivating(false);
    }
  };

  const handleDI = async (sid: number, action: 'toggle' | 'pulse') => {
    try {
      await api.mockDI(activeProjectId, sid, { action, duration_sec: 0.9 });
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleAddCrossWire = async () => {
    if (!cwSource || !cwTarget || cwSource === cwTarget) {
      showToast('Selecciona dos DI distintas para simular cruce', 'warn');
      return;
    }
    try {
      const st = await api.mockSetCrossWire(activeProjectId, cwSource, cwTarget);
      setSimState(st);
      showToast('Cruce de cables simulado activo', 'warn');
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleClearCrossWire = async (srcId: number) => {
    try {
      const st = await api.mockClearCrossWire(activeProjectId, srcId);
      setSimState(st);
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleToggleChatter = async (sid: number, enable: boolean) => {
    try {
      const st = await api.mockChattering(activeProjectId, sid, enable, chatHz);
      setSimState(st);
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleAnalogPreset = async (sid: number, preset: string) => {
    try {
      await api.mockAnalog(activeProjectId, sid, { mode: 'preset', preset });
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleAnalogSlider = async (sid: number, ma: number) => {
    try {
      await api.mockAnalog(activeProjectId, sid, { mode: 'ma', value: ma });
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleToggleNoise = async () => {
    const next = !(simState?.noise_enabled ?? true);
    try {
      const st = await api.mockNoise(activeProjectId, next);
      setSimState(st);
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleToggleCylinderInverted = async () => {
    const cyl = simState?.cylinders[0];
    if (!cyl) return;
    try {
      const st = await api.mockCylinder(activeProjectId, {
        do_extend_id: cyl.do_extend_id,
        di_retracted_id: cyl.di_retracted_id,
        di_extended_id: cyl.di_extended_id,
        travel_time_sec: cyl.travel_time_sec,
        inverted_sensors: !cyl.inverted_sensors,
      });
      setSimState(st);
      showToast(
        !cyl.inverted_sensors ? 'Sensores de cilindro INVERTIDOS' : 'Sensores de cilindro normales',
        !cyl.inverted_sensors ? 'warn' : 'ok',
      );
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleAsiAddrZero = async () => {
    try {
      const st = await api.mockAsiAddrZero(activeProjectId, !(simState?.asi_address_zero ?? false));
      setSimState(st);
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleAsiSlave = async (master: string, node: string, status: string) => {
    try {
      const st = await api.mockAsiSlave(activeProjectId, master, node, status);
      setSimState(st);
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  const handleIOLinkPort = async (master: string, port: string, status: string) => {
    try {
      const st = await api.mockIOLinkPort(activeProjectId, master, port, status);
      setSimState(st);
    } catch (e) {
      showToast(`Error simulador: ${(e as Error).message}`, 'error');
    }
  };

  return (
    <aside className="fixed right-0 top-0 bottom-0 z-40 w-full max-w-sm border-l border-amber-500/40 bg-slate-950 shadow-2xl flex flex-col">
      <div className="flex items-center justify-between border-b border-slate-800 bg-slate-900 px-4 py-3">
        <div>
          <div className="flex items-center gap-2 text-sm font-extrabold uppercase tracking-wider text-amber-400">
            <Radio className="h-4 w-4 animate-pulse" />
            Simulador MockPLC
          </div>
          <div className="text-xs text-slate-400">Inyecta eventos físicos sin PLC real</div>
        </div>
        <button
          onClick={() => setMockDrawerOpen(false)}
          className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-lg hover:bg-slate-800 text-slate-300"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-5">
        {!isSimulatorActive && (
          <div className="rounded-xl border-2 border-amber-400 bg-amber-950/50 p-3.5 space-y-2.5">
            <div className="flex items-start gap-2.5">
              <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="text-xs font-extrabold uppercase tracking-wide text-amber-200">
                  {connectionMode === 'disconnected'
                    ? 'Simulador desconectado'
                    : `Proyecto en modo PLC real (${driverType.toUpperCase()})`}
                </div>
                <p className="text-[11px] text-amber-100/90 leading-snug">
                  Los botones de simulación solo funcionan con <b>MockPLCDriver</b>. Activa el simulador
                  interno sin perder tu configuración de PLC guardada.
                </p>
              </div>
            </div>
            <button
              onClick={handleActivateSimulator}
              disabled={activating}
              className="w-full min-h-[38px] rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-60 text-slate-950 text-xs font-extrabold uppercase tracking-wide"
            >
              {activating ? 'Activando simulador...' : 'Activar Simulador interno'}
            </button>
          </div>
        )}

        {/* DI Forcing */}
        <div className={!isSimulatorActive ? 'opacity-50 pointer-events-none select-none space-y-5' : 'space-y-5'}>
        <section>
          <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-sky-400 mb-2">
            <Zap className="h-4 w-4" /> Entradas Digitales (DI)
          </h3>
          <div className="space-y-1.5 max-h-64 overflow-y-auto pr-1">
            {diSignals.map((sig) => {
              const val = readings[sig.id]?.bool_value ?? false;
              return (
                <div
                  key={sig.id}
                  className="flex items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/90 px-2.5 py-2"
                >
                  <span
                    className={`h-3 w-3 shrink-0 rounded-full ${
                      val ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : 'bg-slate-600'
                    }`}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-bold text-slate-100">{sig.tag}</div>
                    <div className="text-[10px] font-mono-ind text-slate-400">
                      {sig.address} · {sig.normal_state}
                    </div>
                  </div>
                  <button
                    onClick={() => handleDI(sig.id, 'pulse')}
                    className="min-h-[34px] px-2 rounded bg-sky-600/30 hover:bg-sky-600/50 border border-sky-500/40 text-[11px] font-bold text-sky-200"
                  >
                    Pulso
                  </button>
                  <button
                    onClick={() => handleDI(sig.id, 'toggle')}
                    className={`min-h-[34px] min-w-[42px] rounded border text-[11px] font-mono-ind font-bold ${
                      val
                        ? 'bg-emerald-500/30 border-emerald-400 text-emerald-200'
                        : 'bg-slate-800 border-slate-700 text-slate-300'
                    }`}
                  >
                    {val ? '1' : '0'}
                  </button>
                </div>
              );
            })}
            {diSignals.length === 0 && <div className="text-xs text-slate-500">Sin DI en este proyecto.</div>}
          </div>
        </section>

        {/* Cross-wire simulator */}
        <section className="rounded-xl border border-amber-500/30 bg-amber-950/15 p-3 space-y-2.5">
          <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-400">
            <Cable className="h-4 w-4" /> Simular cable cruzado
          </h3>
          <p className="text-[11px] text-slate-400">
            Al activar físicamente la señal <b>Origen</b>, el PLC verá cambiar la señal <b>Destino</b>.
          </p>
          <div className="grid grid-cols-1 gap-2">
            <SearchableSelect
              value={String(cwSource)}
              onChange={(val) => setCwSource(Number(val))}
              options={diSignals.map((s) => ({
                value: String(s.id),
                label: `Origen: ${s.tag} (${s.address})`,
                sublabel: s.description || undefined,
                keywords: [s.tag, s.address, s.description, s.wire_number, s.bus_node_address]
                  .filter(Boolean)
                  .join(' '),
              }))}
              placeholder="Origen..."
              searchPlaceholder="Buscar tag, comentario, %I, hilo..."
              buttonClassName="bg-slate-900 px-2.5 py-2 text-xs"
              ariaLabel="Señal origen cruce"
            />
            <SearchableSelect
              value={String(cwTarget)}
              onChange={(val) => setCwTarget(Number(val))}
              options={diSignals.map((s) => ({
                value: String(s.id),
                label: `Destino: ${s.tag} (${s.address})`,
                sublabel: s.description || undefined,
                keywords: [s.tag, s.address, s.description, s.wire_number, s.bus_node_address]
                  .filter(Boolean)
                  .join(' '),
              }))}
              placeholder="Destino..."
              searchPlaceholder="Buscar tag, comentario, %I, hilo..."
              buttonClassName="bg-slate-900 px-2.5 py-2 text-xs"
              ariaLabel="Señal destino cruce"
            />
            <button
              onClick={handleAddCrossWire}
              className="min-h-[38px] rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-extrabold uppercase tracking-wide"
            >
              Activar Cruce
            </button>
          </div>
          {simState?.cross_wires.map((cw) => (
            <div
              key={cw.source_signal_id}
              className="flex items-center justify-between gap-2 rounded-lg bg-amber-500/15 border border-amber-500/40 px-2.5 py-1.5 text-[11px] text-amber-200"
            >
              <span className="truncate font-mono-ind">
                {cw.source_tag} → {cw.target_tag}
              </span>
              <button onClick={() => handleClearCrossWire(cw.source_signal_id)} className="text-amber-300 hover:text-white">
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </section>

        {/* Chattering simulator */}
        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 space-y-2.5">
          <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-rose-400">
            <Activity className="h-4 w-4" /> Simular rebotes (Chattering)
          </h3>
          <div className="flex gap-2">
            <SearchableSelect
              value={String(chatSig)}
              onChange={(val) => setChatSig(Number(val))}
              options={diSignals.map((s) => ({
                value: String(s.id),
                label: `${s.tag} (${s.address})`,
                sublabel: s.description || undefined,
                keywords: [s.tag, s.address, s.description, s.wire_number, s.bus_node_address]
                  .filter(Boolean)
                  .join(' '),
              }))}
              placeholder="Señal DI..."
              searchPlaceholder="Buscar tag, comentario, %I..."
              className="flex-1 min-w-0"
              buttonClassName="px-2 py-2 text-xs"
              ariaLabel="Señal para chattering"
            />
            <input
              type="number"
              min={0.5}
              max={15}
              step={0.5}
              value={chatHz}
              onChange={(e) => setChatHz(Number(e.target.value))}
              className="w-16 rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-xs text-center font-mono-ind text-slate-100"
              title="Hz"
            />
          </div>
          <button
            onClick={() => handleToggleChatter(chatSig, true)}
            className="w-full min-h-[36px] rounded-lg bg-rose-600/30 hover:bg-rose-600/50 border border-rose-500/40 text-xs font-bold text-rose-200"
          >
            Iniciar Chattering ({chatHz} Hz)
          </button>
          {simState?.chattering.map((ch) => (
            <div
              key={ch.signal_id}
              className="flex items-center justify-between rounded-lg bg-rose-500/15 border border-rose-500/40 px-2.5 py-1.5 text-[11px] text-rose-200"
            >
              <span className="truncate font-mono-ind">
                {ch.tag} ({ch.hz} Hz)
              </span>
              <button
                onClick={() => handleToggleChatter(ch.signal_id, false)}
                className="font-bold underline hover:text-white"
              >
                Detener
              </button>
            </div>
          ))}
        </section>

        {/* Cylinder simulator */}
        {simState && simState.cylinders.length > 0 && (
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 space-y-2">
            <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-teal-400">
              <Cylinder className="h-4 w-4" /> Cilindro acoplado
            </h3>
            {simState.cylinders.map((c) => (
              <div key={c.do_extend_id} className="space-y-2">
                <div className="text-[11px] text-slate-300 font-mono-ind">
                  {c.do_extend_tag} → [{c.di_retracted_tag} / {c.di_extended_tag}]
                </div>
                <div className="h-2.5 w-full rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className="h-full bg-teal-400 transition-all duration-100"
                    style={{ width: `${Math.round(c.position * 100)}%` }}
                  />
                </div>
                <button
                  onClick={handleToggleCylinderInverted}
                  className={`w-full min-h-[38px] rounded-lg border text-xs font-bold ${
                    c.inverted_sensors
                      ? 'border-amber-400 bg-amber-500/20 text-amber-200'
                      : 'border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700'
                  }`}
                >
                  {c.inverted_sensors ? 'Sensores INVERTIDOS (ON)' : 'Invertir sensores fin de carrera'}
                </button>
              </div>
            ))}
          </section>
        )}

        {/* ASi & IO-Link fault simulation */}
        {(asiNodes.length > 0 || iolPorts.length > 0) && (
          <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-yellow-300">
              Redes ASi / IO-Link (Fallos)
            </h3>

            {asiNodes.length > 0 && (
              <div className="space-y-1.5">
                <button
                  onClick={handleAsiAddrZero}
                  className={`w-full min-h-[34px] rounded-lg border text-[11px] font-bold ${
                    simState?.asi_address_zero
                      ? 'border-yellow-400 bg-yellow-500/25 text-yellow-200'
                      : 'border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  {simState?.asi_address_zero ? '⚠ Esclavo ASi Dirección 0 ACTIVO' : 'Simular esclavo ASi en Dirección 0'}
                </button>
                {asiNodes.map((n) => {
                  const current =
                    simState?.asi_faults?.find((f) => f.master === n.master && f.node === n.node)?.status || 'OK';
                  return (
                    <div key={`${n.master}|${n.node}`} className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="font-mono-ind font-bold text-yellow-200">ASi {n.node}</span>
                      <SearchableSelect
                        value={current}
                        onChange={(val) => handleAsiSlave(n.master, n.node, val)}
                        options={[
                          { value: 'OK', label: 'OK' },
                          { value: 'MISSING', label: 'MISSING' },
                          { value: 'PERIPHERAL_FAULT', label: 'PERIFÉRICO' },
                          { value: 'CONFIG_ERROR', label: 'CONFIG ERR' },
                        ]}
                        searchPlaceholder="Estado ASi..."
                        menuAlign="right"
                        menuWidthClass="min-w-[170px]"
                        className="w-[126px]"
                        buttonClassName="px-2 py-1 text-[11px]"
                        ariaLabel={`Estado ASi ${n.node}`}
                      />
                    </div>
                  );
                })}
              </div>
            )}

            {iolPorts.length > 0 && (
              <div className="space-y-1.5 border-t border-slate-800 pt-2">
                {iolPorts.map((p) => {
                  const current =
                    simState?.iolink_faults?.find((f) => f.master === p.master && f.port === p.port)?.status || 'OPERATE';
                  return (
                    <div key={`${p.master}|${p.port}`} className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="font-mono-ind font-bold text-cyan-200">IO-Link {p.port}</span>
                      <SearchableSelect
                        value={current}
                        onChange={(val) => handleIOLinkPort(p.master, p.port, val)}
                        options={[
                          { value: 'OPERATE', label: 'OPERATE' },
                          { value: 'NO_DEVICE', label: 'NO_DEVICE' },
                          { value: 'WRONG_DEVICE', label: 'WRONG_DEVICE' },
                          { value: 'EVENT_WARNING', label: 'EVENT_WARNING' },
                        ]}
                        searchPlaceholder="Estado IO-Link..."
                        menuAlign="right"
                        menuWidthClass="min-w-[180px]"
                        className="w-[140px]"
                        buttonClassName="px-2 py-1 text-[11px]"
                        ariaLabel={`Estado IO-Link ${p.port}`}
                      />
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        )}

        {/* Analog Injection */}
        <section className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-violet-400">
              <Gauge className="h-4 w-4" /> Analógicas (4–20 mA)
            </h3>
            <button
              onClick={handleToggleNoise}
              className={`rounded px-2 py-0.5 text-[10px] font-bold border ${
                simState?.noise_enabled
                  ? 'border-violet-400/60 bg-violet-500/20 text-violet-200'
                  : 'border-slate-700 bg-slate-900 text-slate-400'
              }`}
            >
              Ruido {simState?.noise_enabled ? 'ON' : 'OFF'}
            </button>
          </div>
          {aiSignals.map((sig) => {
            const ma = readings[sig.id]?.ma_value ?? 12;
            return (
              <div key={sig.id} className="rounded-xl border border-slate-800 bg-slate-900/90 p-2.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="truncate text-xs font-bold text-slate-100">{sig.tag}</div>
                    <div className="text-[10px] font-mono-ind text-slate-400">
                      {sig.address} · {sig.plc_vendor} ({Math.round(sig.raw_max)})
                    </div>
                  </div>
                  <div className="font-mono-ind text-xs font-bold text-violet-300">{ma.toFixed(2)} mA</div>
                </div>
                <input
                  type="range"
                  min={0}
                  max={22}
                  step={0.1}
                  value={Math.max(0, Math.min(22, ma))}
                  onChange={(e) => handleAnalogSlider(sig.id, Number(e.target.value))}
                  className="w-full accent-violet-500"
                />
                <div className="grid grid-cols-5 gap-1">
                  {[
                    { k: 'wire_break', label: '0mA', cls: 'text-rose-300 border-rose-500/40' },
                    { k: '0', label: '0%', cls: 'text-slate-200 border-slate-700' },
                    { k: '50', label: '50%', cls: 'text-slate-200 border-slate-700' },
                    { k: '100', label: '100%', cls: 'text-slate-200 border-slate-700' },
                    { k: 'saturation', label: 'Sat', cls: 'text-amber-300 border-amber-500/40' },
                  ].map((p) => (
                    <button
                      key={p.k}
                      onClick={() => handleAnalogPreset(sig.id, p.k)}
                      className={`min-h-[30px] rounded border bg-slate-950 hover:bg-slate-800 text-[10px] font-bold ${p.cls}`}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </section>
        </div>
      </div>
    </aside>
  );
}
