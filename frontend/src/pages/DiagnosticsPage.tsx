import { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Bot,
  Cable,
  CheckCircle2,
  Cog,
  Cpu,
  Database,
  Eye,
  FileText,
  GitBranch,
  LineChart,
  Network,
  Pencil,
  Play,
  Plus,
  Radar,
  RefreshCw,
  RotateCw,
  Search,
  Server,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Wifi,
  XCircle,
} from 'lucide-react';
import { api } from '../api/client';
import { BusBadge, NormalStateBadge } from '../components/common/StatusBadge';
import { SearchableSelect } from '../components/common/SearchableSelect';
import { NetworkScannerPanel } from '../components/diagnostics/NetworkScannerPanel';
import { AsiAnalyzerPanel } from '../components/diagnostics/AsiAnalyzerPanel';
import { CylinderVisualCard } from '../components/diagnostics/CylinderVisualCard';
import { WatchtablePanel } from '../components/diagnostics/WatchtablePanel';
import { TraceRecorderPanel } from '../components/diagnostics/TraceRecorderPanel';
import { OpcUaBrowserPanel } from '../components/diagnostics/OpcUaBrowserPanel';

import { useI18n } from '../i18n';
import { TopologyPanel } from '../components/diagnostics/TopologyPanel';
import { WiringCheckPanel } from '../components/diagnostics/WiringCheckPanel';
import { HandshakeMonitorPanel } from '../components/diagnostics/HandshakeMonitorPanel';
import { RobotsPanel } from '../components/robots/RobotsPanel';
import { MotorCheckPanel } from '../components/drives/MotorCheckPanel';
import { HardwareModuleModal } from '../components/diagnostics/HardwareModuleModal';
import { DrivesPage } from './DrivesPage';
import { useLiveStore, useProjectStore, useUiStore } from '../store/stores';
import { useShowSimulatorControls } from '../utils/simulatorAccess';
import type {
  ActuatorItem,
  ChatteringReport,
  DeviceCategory,
  DeviceConnStatus,
  FieldbusDiagnostics,
  HardwareConfigResponse,
  HardwareModule,
  InterlockEvalNode,
  InterlockEvalResult,
  InterlockTreeItem,
  NCRestReport,
  NetworkDevice,
  NetworkDevicesSummary,
} from '../types';

type DiagSection = 'network_hw' | 'motion' | 'online';
type DiagTab =
  | 'hardware'
  | 'network'
  | 'scanner'
  | 'fieldbus'
  | 'asi_analyzer'
  | 'topology'
  | 'actuators'
  | 'motors'
  | 'drives'
  | 'robots'
  | 'handshake'
  | 'interlocks'
  | 'watch'
  | 'trace'
  | 'opcua'
  | 'nc'
  | 'chatter'
  | 'wiring';

function PneumaticCylinderIcon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <rect x="2" y="7" width="12" height="10" rx="1.5" />
      <line x1="7" y1="7" x2="7" y2="17" />
      <line x1="7" y1="12" x2="21" y2="12" />
      <line x1="21" y1="9.5" x2="21" y2="14.5" />
      <line x1="4.5" y1="17" x2="4.5" y2="20" />
      <line x1="11.5" y1="17" x2="11.5" y2="20" />
    </svg>
  );
}

const HW_TOP_STRIP: Record<string, string> = {
  CPU: 'bg-sky-500',
  DI: 'bg-emerald-500',
  DO: 'bg-orange-500',
  'DI/DO': 'bg-teal-500',
  AI: 'bg-violet-500',
  AO: 'bg-purple-500',
  'AI/AO': 'bg-violet-500',
  ASI_GW: 'bg-yellow-400',
  ASI_SLAVE: 'bg-yellow-500',
  IOL_MASTER: 'bg-cyan-400',
  IOLINK_PORT: 'bg-cyan-500',
  CYX_CTRL: 'bg-fuchsia-400',
  CONVEYLINX: 'bg-fuchsia-500',
  SERVO: 'bg-indigo-400',
  VFD: 'bg-blue-500',
  MIXED: 'bg-slate-400',
};

const DEVICE_CATEGORY_LABELS: Record<DeviceCategory, string> = {
  plc: 'PLC',
  servo: 'Servo',
  vfd: 'Variador',
  gateway: 'Pasarela ASi/Bus',
  iolink_master: 'Master IO-Link',
  io_module: 'Módulo E/S',
  conveylinx: 'ConveyLinx',
  hmi: 'HMI',
  switch: 'Switch',
  robot: 'Robot',
  other: 'Otro',
};

const DEVICE_CATEGORY_BADGE: Record<DeviceCategory, string> = {
  plc: 'border-sky-500/40 bg-sky-500/15 text-sky-300',
  servo: 'border-violet-500/40 bg-violet-500/15 text-violet-300',
  vfd: 'border-indigo-500/40 bg-indigo-500/15 text-indigo-300',
  gateway: 'border-yellow-500/40 bg-yellow-500/15 text-yellow-300',
  iolink_master: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300',
  io_module: 'border-teal-500/40 bg-teal-500/15 text-teal-300',
  conveylinx: 'border-fuchsia-500/40 bg-fuchsia-500/15 text-fuchsia-300',
  hmi: 'border-blue-500/40 bg-blue-500/15 text-blue-300',
  switch: 'border-slate-500/40 bg-slate-500/15 text-slate-300',
  robot: 'border-orange-500/40 bg-orange-500/15 text-orange-300',
  other: 'border-slate-600 bg-slate-800 text-slate-300',
};

export function DiagnosticsPage({ section = 'online' }: { section?: DiagSection }) {
  const { t } = useI18n();
  const { activeProjectId, signals, schematics } = useProjectStore();
  const showSimulatorControls = useShowSimulatorControls();
  const { driverType } = useLiveStore();
  const hasSchematics = schematics.length > 0;
  const {
    showToast,
    setMockDrawerOpen,
    openSchematicViewer,
    selectedSourceIp,
    networkSubTab,
    setNetworkSubTab,
    motionSubTab,
    setMotionSubTab,
    diagSubTab,
    setDiagSubTab,
  } = useUiStore();

  const [onlineNcSub, setOnlineNcSub] = useState<'nc' | 'chatter'>('nc');
  const tab: DiagTab =
    section === 'network_hw'
      ? networkSubTab
      : section === 'motion'
        ? motionSubTab
        : diagSubTab === 'nc_chatter'
          ? onlineNcSub
          : diagSubTab;

  const setTab = (next: DiagTab) => {
    if (section === 'network_hw') {
      if (
        next === 'hardware' ||
        next === 'network' ||
        next === 'scanner' ||
        next === 'topology' ||
        next === 'fieldbus' ||
        next === 'asi_analyzer'
      ) {
        setNetworkSubTab(next);
      }
    } else if (section === 'motion') {
      if (next === 'actuators' || next === 'motors' || next === 'drives' || next === 'robots' || next === 'handshake') {
        setMotionSubTab(next);
      }
    } else {
      if (next === 'nc' || next === 'chatter') {
        setOnlineNcSub(next);
        setDiagSubTab('nc_chatter');
      } else if (
        next === 'interlocks' ||
        next === 'watch' ||
        next === 'trace' ||
        next === 'opcua' ||
        next === 'wiring'
      ) {
        setDiagSubTab(next);
      }
    }
  };
  const [hwConfig, setHwConfig] = useState<HardwareConfigResponse | null>(null);
  const [selectedModKey, setSelectedModKey] = useState<string | null>(null);
  const [hwDetailKey, setHwDetailKey] = useState<string | null>(null);
  const [hwDetailRackName, setHwDetailRackName] = useState('');
  const [hwOnlyErrors, setHwOnlyErrors] = useState(false);
  const [hwSearch, setHwSearch] = useState('');
  const [hwFaultBusy, setHwFaultBusy] = useState(false);
  const [hwDesignationBusy, setHwDesignationBusy] = useState(false);
  const [ncReport, setNcReport] = useState<NCRestReport | null>(null);
  const [chatter, setChatter] = useState<ChatteringReport | null>(null);
  const [fieldbus, setFieldbus] = useState<FieldbusDiagnostics | null>(null);
  const [actuators, setActuators] = useState<ActuatorItem[]>([]);
  const [interlocks, setInterlocks] = useState<InterlockTreeItem[]>([]);
  const [activeEval, setActiveEval] = useState<InterlockEvalResult | null>(null);
  const [selectedTreeId, setSelectedTreeId] = useState<number | null>(null);
  const [editingTreeId, setEditingTreeId] = useState<number | null>(null);
  const [ilkAutoBusy, setIlkAutoBusy] = useState(false);
  const [showIlkForm, setShowIlkForm] = useState(false);
  const [ilkName, setIlkName] = useState('');
  const [ilkDesc, setIlkDesc] = useState('');
  const [ilkRootOp, setIlkRootOp] = useState<'AND' | 'OR'>('AND');
  const [ilkGroups, setIlkGroups] = useState<
    Array<{
      id: string;
      label: string;
      op: 'AND' | 'OR';
      items: Array<{ id: string; signal_id: number; expected_value: boolean; label: string }>;
      pickSignalId: string;
      pickExpected: boolean;
    }>
  >([
    {
      id: 'g-1',
      label: 'Seguridad / Permisivos',
      op: 'AND',
      items: [],
      pickSignalId: '',
      pickExpected: true,
    },
  ]);
  const [testingActId, setTestingActId] = useState<number | null>(null);

  // Network devices checker state
  const [netDevices, setNetDevices] = useState<NetworkDevice[]>([]);
  const [netSummary, setNetSummary] = useState<NetworkDevicesSummary>({
    total: 0,
    online: 0,
    degraded: 0,
    offline: 0,
    unknown: 0,
  });
  const [netChecking, setNetChecking] = useState(false);
  const [netCheckingId, setNetCheckingId] = useState<number | null>(null);
  const [netSyncing, setNetSyncing] = useState(false);
  const [netSimulate, setNetSimulate] = useState(false);
  const [netAutoCheck, setNetAutoCheck] = useState(false);
  const [netElapsedMs, setNetElapsedMs] = useState<number | null>(null);
  const [netStatusFilter, setNetStatusFilter] = useState<'ALL' | DeviceConnStatus>('ALL');
  const [netCatFilter, setNetCatFilter] = useState<'ALL' | DeviceCategory>('ALL');
  const [netSearch, setNetSearch] = useState('');
  const [netAutoSyncedProjects, setNetAutoSyncedProjects] = useState<Record<number, boolean>>({});
  const [showNetForm, setShowNetForm] = useState(false);
  const [ndTag, setNdTag] = useState('');
  const [ndName, setNdName] = useState('');
  const [ndCategory, setNdCategory] = useState<DeviceCategory>('vfd');
  const [ndVendor, setNdVendor] = useState('');
  const [ndModel, setNdModel] = useState('');
  const [ndIp, setNdIp] = useState('');
  const [ndPort, setNdPort] = useState('');

  // Add actuator form & filters
  const [showActForm, setShowActForm] = useState(false);
  const [actName, setActName] = useState('');
  const [actDoExt, setActDoExt] = useState<number>(0);
  const [actDoRet, setActDoRet] = useState<number>(0);
  const [actDiRet, setActDiRet] = useState<number>(0);
  const [actDiExt, setActDiExt] = useState<number>(0);
  const [actTimeoutSec, setActTimeoutSec] = useState<string>('5');
  const [actSyncing, setActSyncing] = useState(false);
  const [actAutoSyncedProjects, setActAutoSyncedProjects] = useState<Record<number, boolean>>({});
  const [actFilter, setActFilter] = useState<'ALL' | 'WITH_SENSORS' | 'COIL_ONLY'>('ALL');
  const [actSearch, setActSearch] = useState('');

  const diSignals = signals.filter((s) => s.io_type === 'DI');
  const doSignals = signals.filter((s) => s.io_type === 'DO');

  const loadTabData = async (pid: number, activeT: DiagTab) => {
    try {
      if (activeT === 'hardware') {
        const hw = await api.getHardwareConfig(pid);
        setHwConfig(hw);
        setSelectedModKey((prev) => {
          const allMods = hw.racks.flatMap((r) => r.modules);
          if (prev && allMods.some((m) => m.module_key === prev)) return prev;
          const firstErr = allMods.find((m) => m.status === 'ERROR');
          return firstErr?.module_key ?? allMods[0]?.module_key ?? null;
        });
      }
      if (activeT === 'network') {
        const res = await api.listNetworkDevices(pid);
        if (res.devices.length === 0 && !netAutoSyncedProjects[pid]) {
          setNetAutoSyncedProjects((prev) => ({ ...prev, [pid]: true }));
          const synced = await api.syncNetworkDevices(pid);
          setNetDevices(synced.devices);
          setNetSummary(synced.summary);
          if (synced.added > 0) {
            showToast(`${synced.added} dispositivos sincronizados automáticamente del proyecto`, 'info');
          }
        } else {
          setNetDevices(res.devices);
          setNetSummary(res.summary);
        }
      }
      if (activeT === 'nc') setNcReport(await api.getNCRest(pid));
      if (activeT === 'chatter') setChatter(await api.getChattering(pid));
      if (activeT === 'fieldbus') setFieldbus(await api.getFieldbusDiag(pid));
      if (activeT === 'actuators') {
        const list = await api.listActuators(pid);
        if (list.length === 0 && !actAutoSyncedProjects[pid]) {
          setActAutoSyncedProjects((prev) => ({ ...prev, [pid]: true }));
          const synced = await api.syncActuators(pid);
          setActuators(synced.actuators);
          if (synced.added > 0) {
            showToast(`${synced.added} actuadores / EVs detectados automáticamente`, 'info');
          }
        } else {
          setActuators(list);
        }
      }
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
    if (tab === 'hardware' || tab === 'chatter' || tab === 'fieldbus' || tab === 'interlocks' || tab === 'nc') {
      const id = window.setInterval(() => loadTabData(activeProjectId, tab), tab === 'hardware' ? 1500 : 1200);
      return () => window.clearInterval(id);
    }
  }, [activeProjectId, tab, selectedTreeId]);

  const confirmChatteringAlert = async (alertId: number) => {
    if (!activeProjectId) return;
    try {
      await api.confirmChatteringAlert(activeProjectId, alertId);
      setChatter(await api.getChattering(activeProjectId));
      showToast('Rebote confirmado y eliminado', 'ok');
    } catch (e) {
      showToast(`Error confirmando rebote: ${(e as Error).message}`, 'error');
    }
  };

  const handleCheckAllDevices = async (silent = false) => {
    if (!activeProjectId || netChecking) return;
    setNetChecking(true);
    try {
      const res = await api.checkNetworkDevices(activeProjectId, {
        timeout_ms: 1200,
        simulate: netSimulate,
        source_ip: selectedSourceIp || undefined,
      });
      setNetDevices(res.devices);
      setNetSummary(res.summary);
      setNetElapsedMs(res.elapsed_ms);
      if (!silent) {
        showToast(
          `Comprobados ${res.checked_count} dispositivos en ${Math.round(res.elapsed_ms)} ms (${res.summary.online} OK / ${res.summary.offline} offline)`,
          res.summary.offline > 0 ? 'warn' : 'ok',
        );
      }
    } catch (e) {
      if (!silent) showToast(`Error comprobando red: ${(e as Error).message}`, 'error');
    } finally {
      setNetChecking(false);
    }
  };

  useEffect(() => {
    if (!activeProjectId || tab !== 'network' || !netAutoCheck) return;
    const id = window.setInterval(() => {
      handleCheckAllDevices(true);
    }, 5000);
    return () => window.clearInterval(id);
  }, [activeProjectId, tab, netAutoCheck, netSimulate, selectedSourceIp]);

  const handleSyncDevices = async () => {
    if (!activeProjectId) return;
    setNetSyncing(true);
    try {
      const res = await api.syncNetworkDevices(activeProjectId);
      setNetDevices(res.devices);
      setNetSummary(res.summary);
      showToast(
        res.added > 0
          ? `${res.added} nuevos dispositivos detectados del proyecto`
          : 'Lista ya sincronizada (sin nuevos dispositivos con IP)',
        res.added > 0 ? 'ok' : 'info',
      );
    } catch (e) {
      showToast(`Error sincronizando: ${(e as Error).message}`, 'error');
    } finally {
      setNetSyncing(false);
    }
  };

  const handleCheckSingleDevice = async (dev: NetworkDevice) => {
    if (!activeProjectId) return;
    setNetCheckingId(dev.id);
    try {
      const updated = await api.checkSingleNetworkDevice(activeProjectId, dev.id, {
        timeout_ms: 1200,
        simulate: netSimulate,
        source_ip: selectedSourceIp || undefined,
      });
      setNetDevices((prev) => {
        const next = prev.map((d) => (d.id === updated.id ? updated : d));
        setNetSummary({
          total: next.length,
          online: next.filter((d) => d.last_status === 'ONLINE').length,
          degraded: next.filter((d) => d.last_status === 'DEGRADED').length,
          offline: next.filter((d) => d.last_status === 'OFFLINE').length,
          unknown: next.filter((d) => d.last_status === 'UNKNOWN').length,
        });
        return next;
      });
      showToast(
        `${updated.tag}: ${updated.last_status}${updated.last_latency_ms !== null ? ` (${updated.last_latency_ms} ms)` : ''}`,
        updated.last_status === 'ONLINE' ? 'ok' : updated.last_status === 'DEGRADED' ? 'warn' : 'error',
      );
    } catch (e) {
      showToast(`Error probando ${dev.tag}: ${(e as Error).message}`, 'error');
    } finally {
      setNetCheckingId(null);
    }
  };

  const handleCreateDevice = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !ndIp.trim()) return;
    const portNum = ndPort.trim() ? Number(ndPort.trim()) : null;
    if (portNum !== null && (Number.isNaN(portNum) || portNum < 1 || portNum > 65535)) {
      showToast('Puerto TCP inválido (1–65535)', 'warn');
      return;
    }
    try {
      await api.createNetworkDevice(activeProjectId, {
        tag: ndTag.trim(),
        name: ndName.trim(),
        category: ndCategory,
        vendor: ndVendor.trim(),
        model: ndModel.trim(),
        ip_address: ndIp.trim(),
        tcp_port: portNum,
      });
      const res = await api.listNetworkDevices(activeProjectId);
      setNetDevices(res.devices);
      setNetSummary(res.summary);
      setNdTag('');
      setNdName('');
      setNdVendor('');
      setNdModel('');
      setNdIp('');
      setNdPort('');
      setShowNetForm(false);
      showToast('Dispositivo añadido', 'ok');
    } catch (err) {
      showToast(`Error añadiendo dispositivo: ${(err as Error).message}`, 'error');
    }
  };

  const handleDeleteDevice = async (dev: NetworkDevice) => {
    if (!activeProjectId) return;
    try {
      await api.deleteNetworkDevice(activeProjectId, dev.id);
      const res = await api.listNetworkDevices(activeProjectId);
      setNetDevices(res.devices);
      setNetSummary(res.summary);
      showToast(`${dev.tag} eliminado`, 'info');
    } catch (err) {
      showToast(`Error eliminando: ${(err as Error).message}`, 'error');
    }
  };

  const handleToggleHwFault = async (mod: HardwareModule) => {
    if (!activeProjectId) return;
    setHwFaultBusy(true);
    try {
      const nextFault = mod.simulated_fault ? null : 'Fallo hardware simulado (SF/BF)';
      await api.mockHwFault(activeProjectId, mod.module_key, nextFault);
      const hw = await api.getHardwareConfig(activeProjectId);
      setHwConfig(hw);
      showToast(
        nextFault ? `Fallo simulado activado en ${mod.label}` : `Fallo simulado eliminado en ${mod.label}`,
        nextFault ? 'warn' : 'ok',
      );
    } catch (e) {
      showToast(`Error simulando fallo: ${(e as Error).message}`, 'error');
    } finally {
      setHwFaultBusy(false);
    }
  };

  const handleSaveHwDesignation = async (moduleKey: string, value: string) => {
    if (!activeProjectId) return;
    setHwDesignationBusy(true);
    try {
      const res = await api.setHardwareDesignation(activeProjectId, moduleKey, value);
      setHwConfig((prev) =>
        prev
          ? {
              ...prev,
              racks: prev.racks.map((rack) => ({
                ...rack,
                modules: rack.modules.map((mod) =>
                  mod.module_key === moduleKey ? { ...mod, designation: res.designation } : mod,
                ),
              })),
            }
          : prev,
      );
      showToast(res.designation ? `Designación ${res.designation} guardada` : 'Designación eliminada', 'ok');
    } catch (e) {
      showToast(`Error guardando designación: ${(e as Error).message}`, 'error');
    } finally {
      setHwDesignationBusy(false);
    }
  };

  if (!activeProjectId) {
    return (
      <div className="mx-auto max-w-3xl py-4 text-center text-slate-400">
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

  const handleSyncActuators = async () => {
    if (!activeProjectId || actSyncing) return;
    setActSyncing(true);
    try {
      const res = await api.syncActuators(activeProjectId);
      setActuators(res.actuators);
      showToast(
        res.added > 0
          ? `${res.added} nuevos actuadores / EVs detectados y vinculados`
          : 'Sin nuevos actuadores pendientes por detectar',
        res.added > 0 ? 'ok' : 'info',
      );
    } catch (e) {
      showToast(`Error detectando actuadores: ${(e as Error).message}`, 'error');
    } finally {
      setActSyncing(false);
    }
  };

  const handleUpdateActuatorTimeout = async (act: ActuatorItem, timeoutSec: number) => {
    try {
      const updated = await api.updateActuator(activeProjectId, act.id, { timeout_sec: timeoutSec });
      setActuators((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      showToast(`Timeout de ${act.name}: ${updated.timeout_sec} s`, 'ok');
    } catch (e) {
      showToast(`Error guardando timeout: ${(e as Error).message}`, 'error');
    }
  };

  const handleAutoGenerateInterlock = async () => {
    if (!activeProjectId || ilkAutoBusy) return;
    setIlkAutoBusy(true);
    try {
      const created = await api.autoGenerateInterlock(activeProjectId);
      const trees = await api.listInterlocks(activeProjectId);
      setInterlocks(trees);
      setSelectedTreeId(created.id);
      setActiveEval(await api.evaluateInterlock(activeProjectId, created.id));
      showToast(`Árbol generado con ${created.condition_count} condiciones`, 'ok');
    } catch (e) {
      showToast(`Error autogenerando: ${(e as Error).message}`, 'error');
    } finally {
      setIlkAutoBusy(false);
    }
  };

  const handleDeleteInterlock = async (t: InterlockTreeItem) => {
    if (!activeProjectId) return;
    if (!window.confirm(`¿Eliminar el árbol "${t.name}"?`)) return;
    try {
      await api.deleteInterlock(activeProjectId, t.id);
      const trees = await api.listInterlocks(activeProjectId);
      setInterlocks(trees);
      const nextId = trees[0]?.id ?? null;
      setSelectedTreeId(nextId);
      setActiveEval(nextId ? await api.evaluateInterlock(activeProjectId, nextId) : null);
      showToast('Árbol de enclavamientos eliminado', 'info');
    } catch (e) {
      showToast(`Error eliminando: ${(e as Error).message}`, 'error');
    }
  };

  const openEditInterlock = (t: InterlockTreeItem) => {
    const rawTree = (t.tree || {}) as Record<string, unknown>;
    const rawOp = String(rawTree.op || 'AND').toUpperCase() === 'OR' ? 'OR' : 'AND';
    const rawChildren = Array.isArray(rawTree.children) ? (rawTree.children as Array<Record<string, unknown>>) : [];

    const parseLeaf = (c: Record<string, unknown>) => ({
      id: String(c.id || `cond-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`),
      signal_id: Number(c.signal_id),
      expected_value: Boolean(c.expected_value ?? true),
      label: String(c.label || ''),
    });

    const parsedGroups: typeof ilkGroups = [];
    const looseLeaves: ReturnType<typeof parseLeaf>[] = [];

    for (const ch of rawChildren) {
      if (typeof ch.signal_id === 'number') {
        looseLeaves.push(parseLeaf(ch));
      } else if (Array.isArray(ch.children)) {
        const gChildren = (ch.children as Array<Record<string, unknown>>)
          .filter((x) => typeof x.signal_id === 'number')
          .map(parseLeaf);
        parsedGroups.push({
          id: String(ch.id || `g-${Date.now()}-${parsedGroups.length}`),
          label: String(ch.label || `Grupo ${parsedGroups.length + 1}`),
          op: String(ch.op || 'AND').toUpperCase() === 'OR' ? 'OR' : 'AND',
          items: gChildren,
          pickSignalId: '',
          pickExpected: true,
        });
      }
    }

    if (looseLeaves.length > 0) {
      parsedGroups.unshift({
        id: 'g-flat',
        label: 'Condiciones principales',
        op: rawOp,
        items: looseLeaves,
        pickSignalId: '',
        pickExpected: true,
      });
    }

    if (parsedGroups.length === 0) {
      parsedGroups.push({
        id: `g-${Date.now()}`,
        label: 'Seguridad / Permisivos',
        op: 'AND',
        items: [],
        pickSignalId: '',
        pickExpected: true,
      });
    }

    setEditingTreeId(t.id);
    setIlkName(t.name);
    setIlkDesc(t.description || '');
    setIlkRootOp(rawOp);
    setIlkGroups(parsedGroups);
    setShowIlkForm(true);
  };

  const handleQuickRemoveCondition = async (nodeId: string) => {
    if (!activeProjectId || !selectedTreeId) return;
    const current = interlocks.find((x) => x.id === selectedTreeId);
    if (!current) return;

    const pruneNode = (node: Record<string, unknown>): Record<string, unknown> | null => {
      if (typeof node.signal_id === 'number') {
        return String(node.id || `sig-${node.signal_id}`) === nodeId ? null : node;
      }
      const children = Array.isArray(node.children) ? (node.children as Array<Record<string, unknown>>) : [];
      const nextChildren = children
        .map(pruneNode)
        .filter((x): x is Record<string, unknown> => x !== null);
      if (nextChildren.length === 0 && node.id !== (current.tree as Record<string, unknown>).id) {
        return null;
      }
      return { ...node, children: nextChildren };
    };

    const updatedTree = pruneNode(current.tree as Record<string, unknown>);
    if (!updatedTree) return;
    try {
      await api.updateInterlock(activeProjectId, current.id, { tree: updatedTree });
      const trees = await api.listInterlocks(activeProjectId);
      setInterlocks(trees);
      setActiveEval(await api.evaluateInterlock(activeProjectId, current.id));
      showToast('Condición eliminada del árbol', 'info');
    } catch (e) {
      showToast(`Error quitando condición: ${(e as Error).message}`, 'error');
    }
  };

  const handleSaveNewInterlock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProjectId || !ilkName.trim()) return;
    const validGroups = ilkGroups.filter((g) => g.items.length > 0);
    if (validGroups.length === 0) {
      showToast('Añade al menos una señal a algún grupo antes de guardar', 'warn');
      return;
    }
    const treePayload = {
      id: editingTreeId !== null ? `root-${editingTreeId}` : 'root-custom',
      label: ilkName.trim(),
      op: ilkRootOp,
      children: validGroups.map((g) => ({
        id: g.id,
        label: g.label.trim() || 'Grupo',
        op: g.op,
        children: g.items.map((it) => ({
          id: it.id,
          label: it.label,
          signal_id: it.signal_id,
          expected_value: it.expected_value,
        })),
      })),
    };
    try {
      const saved =
        editingTreeId !== null
          ? await api.updateInterlock(activeProjectId, editingTreeId, {
              name: ilkName.trim(),
              description: ilkDesc.trim(),
              tree: treePayload,
            })
          : await api.createInterlock(activeProjectId, {
              name: ilkName.trim(),
              description: ilkDesc.trim(),
              tree: treePayload,
            });
      const trees = await api.listInterlocks(activeProjectId);
      setInterlocks(trees);
      setSelectedTreeId(saved.id);
      setActiveEval(await api.evaluateInterlock(activeProjectId, saved.id));
      const wasEdit = editingTreeId !== null;
      setEditingTreeId(null);
      setIlkName('');
      setIlkDesc('');
      setIlkRootOp('AND');
      setIlkGroups([
        {
          id: `g-${Date.now()}`,
          label: 'Seguridad / Permisivos',
          op: 'AND',
          items: [],
          pickSignalId: '',
          pickExpected: true,
        },
      ]);
      setShowIlkForm(false);
      showToast(wasEdit ? `Árbol "${saved.name}" actualizado` : `Árbol "${saved.name}" creado`, 'ok');
    } catch (err) {
      showToast(`Error guardando árbol: ${(err as Error).message}`, 'error');
    }
  };

  const handleCreateActuator = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!actName.trim() || !actDoExt) return;
    const rawT = Number(actTimeoutSec.replace(',', '.'));
    const timeoutVal = Number.isNaN(rawT) ? 5.0 : Math.max(0.5, Math.min(60.0, rawT));
    await api.createActuator(activeProjectId, {
      name: actName.trim(),
      actuator_type: actDoRet ? 'cylinder_double' : 'cylinder_single',
      do_extend_id: actDoExt,
      do_retract_id: actDoRet || null,
      di_retracted_id: actDiRet || null,
      di_extended_id: actDiExt || null,
      timeout_sec: timeoutVal,
    });
    setActName('');
    setActDoRet(0);
    setActDiRet(0);
    setActDiExt(0);
    setActTimeoutSec('5');
    setShowActForm(false);
    setActuators(await api.listActuators(activeProjectId));
    showToast('Actuador creado', 'ok');
  };

  const sectionHeader =
    section === 'network_hw'
      ? {
          title: t('diag.title.network'),
          desc: t('diag.desc.network'),
        }
      : section === 'motion'
        ? {
            title: t('diag.title.motion'),
            desc: t('diag.desc.motion'),
          }
        : {
            title: t('diag.title.online'),
            desc: t('diag.desc.online'),
          };

  const sectionTabs: Array<{
    id: DiagTab;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    title?: string;
  }> =
    section === 'network_hw'
      ? [
          { id: 'hardware', label: t('diag.tab.hardware'), icon: Cpu },
          { id: 'network', label: t('diag.tab.network'), icon: Wifi },
          { id: 'scanner', label: t('diag.tab.scanner'), icon: Radar },
          { id: 'topology', label: t('diag.tab.topology'), icon: GitBranch, title: t('topology.title') },
          { id: 'fieldbus', label: t('diag.tab.fieldbus'), icon: Network },
          {
            id: 'asi_analyzer',
            label: t('diag.tab.asi_analyzer'),
            icon: ShieldAlert,
            title: 'Analizador de backup ASimon (.ASCFZ) y tags TIA',
          },
        ]
      : section === 'motion'
        ? [
            {
              id: 'actuators',
              label: t('diag.tab.actuators'),
              icon: PneumaticCylinderIcon,
              title: 'Accionamientos neumáticos y electroválvulas',
            },
            { id: 'motors', label: t('diag.tab.motors'), icon: RotateCw },
            { id: 'drives', label: t('diag.tab.drives'), icon: Cog },
            { id: 'robots', label: t('diag.tab.robots'), icon: Bot, title: t('robots.title') },
            { id: 'handshake', label: t('diag.tab.handshake'), icon: Activity, title: t('handshake.title') },
          ]
        : [
            { id: 'interlocks', label: t('diag.tab.interlocks'), icon: GitBranch },
            { id: 'watch', label: t('diag.tab.watch'), icon: Eye },
            { id: 'trace', label: t('diag.tab.trace'), icon: LineChart },
            { id: 'opcua', label: t('diag.tab.opcua'), icon: Database },
            { id: 'nc', label: t('diag.tab.nc'), icon: ShieldCheck },
            { id: 'chatter', label: t('diag.tab.chatter'), icon: Activity },
            { id: 'wiring', label: t('diag.tab.wiring'), icon: Cable, title: t('wiring.title') },
          ];

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 lg:py-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-white">{sectionHeader.title}</h1>
          <p className="text-sm text-slate-400">{sectionHeader.desc}</p>
        </div>
        {showSimulatorControls && (
          <button
            onClick={() => setMockDrawerOpen(true)}
            className="min-h-[42px] px-3 rounded-xl border border-amber-500/40 bg-amber-500/10 text-amber-300 text-xs font-bold hover:bg-amber-500/20"
          >
            Abrir Simulador (Inyectar fallos)
          </button>
        )}
      </div>

      {/* Section Sub-Tabs */}
      <div className="flex overflow-x-auto rounded-xl border border-slate-800 bg-slate-900 p-1 gap-1">
        {sectionTabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          const desktopOnly = t.id === 'asi_analyzer';
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              title={t.title}
              className={`min-h-[44px] shrink-0 px-3.5 rounded-lg ${desktopOnly ? 'hidden md:flex' : 'flex'} items-center gap-2 text-xs sm:text-sm font-bold transition ${
                active ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <Icon className="h-4 w-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* Embedded Motion / Watchtable / Trace / OPC UA Panels */}
      {tab === 'motors' && <MotorCheckPanel />}
      {tab === 'drives' && <DrivesPage />}
      {tab === 'watch' && <WatchtablePanel />}
      {tab === 'trace' && <TraceRecorderPanel />}
      {tab === 'opcua' && <OpcUaBrowserPanel />}
      {tab === 'topology' && <TopologyPanel />}
      {tab === 'robots' && <RobotsPanel />}
      {tab === 'handshake' && <HandshakeMonitorPanel />}
      {tab === 'wiring' && <WiringCheckPanel />}

      {/* ================== PLC HARDWARE CONFIG VIEWER (TIA / SYSMAC STYLE) ================== */}
      {tab === 'hardware' && (
        <div className="space-y-4">
          {!hwConfig ? (
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
              Cargando topología hardware del proyecto...
            </div>
          ) : (() => {
            const allMods = hwConfig.racks.flatMap((r) => r.modules);
            const selectedMod =
              allMods.find((m) => m.module_key === selectedModKey) ?? allMods[0] ?? null;
            const q = hwSearch.trim().toLowerCase();

            const matchMod = (m: HardwareModule) => {
              if (hwOnlyErrors && m.status !== 'ERROR') return false;
              if (!q) return true;
              if (
                m.label.toLowerCase().includes(q) ||
                m.subtitle.toLowerCase().includes(q) ||
                m.device_model.toLowerCase().includes(q) ||
                m.ip_address.toLowerCase().includes(q) ||
                m.address_range.toLowerCase().includes(q)
              ) {
                return true;
              }
              return m.channels.some(
                (c) =>
                  c.tag.toLowerCase().includes(q) ||
                  c.address.toLowerCase().includes(q) ||
                  c.description.toLowerCase().includes(q),
              );
            };

            return (
              <>
                {/* Summary KPIs */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
                    <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">
                      Módulos ({hwConfig.summary.total_racks} bastidores)
                    </div>
                    <div className="text-2xl font-black font-mono-ind text-white mt-0.5">
                      {hwConfig.summary.total_modules}
                    </div>
                  </div>
                  <div className="rounded-xl border border-emerald-500/40 bg-slate-900 p-3">
                    <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">OK</div>
                    <div className="text-2xl font-black font-mono-ind text-emerald-400 mt-0.5">
                      {hwConfig.summary.ok_modules}
                    </div>
                  </div>
                  <div className="rounded-xl border border-amber-500/40 bg-slate-900 p-3">
                    <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Avisos</div>
                    <div className="text-2xl font-black font-mono-ind text-amber-400 mt-0.5">
                      {hwConfig.summary.warning_modules}
                    </div>
                  </div>
                  <div
                    className={`rounded-xl border p-3 ${
                      hwConfig.summary.error_modules > 0
                        ? 'border-rose-500 bg-rose-950/35 ring-1 ring-rose-500/40'
                        : 'border-rose-500/30 bg-slate-900'
                    }`}
                  >
                    <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Con error</div>
                    <div className="text-2xl font-black font-mono-ind text-rose-400 mt-0.5">
                      {hwConfig.summary.error_modules}
                    </div>
                  </div>
                </div>

                {/* Filter bar */}
                <div className="rounded-2xl border border-slate-800 bg-slate-900 p-3 flex flex-wrap items-center justify-between gap-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setHwOnlyErrors((v) => !v)}
                      className={`min-h-[40px] px-3.5 rounded-xl border text-xs font-bold flex items-center gap-1.5 transition ${
                        hwOnlyErrors
                          ? 'border-rose-400 bg-rose-600 text-white'
                          : 'border-slate-700 bg-slate-950 text-slate-200 hover:bg-slate-800'
                      }`}
                    >
                      <AlertTriangle className="h-4 w-4" />
                      Solo con errores
                    </button>
                    <button
                      type="button"
                      onClick={() => loadTabData(activeProjectId, 'hardware')}
                      className="min-h-[40px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5"
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Refrescar
                    </button>
                  </div>
                  <div className="relative flex-1 min-w-[210px] max-w-sm">
                    <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      value={hwSearch}
                      onChange={(e) => setHwSearch(e.target.value)}
                      placeholder="Buscar módulo, tag, %I, IP..."
                      className="w-full min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 pl-9 pr-3 text-xs text-white focus:border-amber-500 focus:outline-none"
                    />
                  </div>
                </div>

                {/* DIN-Rail Racks */}
                <div className="space-y-4">
                  {hwConfig.racks.map((rack) => {
                    const visibleMods = rack.modules.filter(matchMod);
                    if ((hwOnlyErrors || q) && visibleMods.length === 0) return null;
                    return (
                      <section
                        key={rack.id}
                        className={`rounded-2xl border p-4 space-y-3 ${
                          rack.error_count > 0
                            ? 'border-rose-500/60 bg-slate-900'
                            : 'border-slate-800 bg-slate-900'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <Cpu className="h-4 w-4 text-amber-400" />
                            <h3 className="text-sm font-extrabold text-white">{rack.name}</h3>
                            {rack.master_ip && (
                              <span className="rounded bg-slate-800 px-2 py-0.5 font-mono-ind text-[11px] font-semibold text-sky-300">
                                {rack.master_ip}
                              </span>
                            )}
                            <span className="text-[11px] text-slate-400">
                              {rack.modules.length} módulos
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            {rack.error_count > 0 && (
                              <span className="rounded-full bg-rose-600 px-2.5 py-0.5 text-[10px] font-extrabold uppercase text-white flex items-center gap-1">
                                <AlertTriangle className="h-3 w-3" /> {rack.error_count} error
                                {rack.error_count > 1 ? 'es' : ''}
                              </span>
                            )}
                            {rack.warning_count > 0 && (
                              <span className="rounded-full bg-amber-500/20 border border-amber-500/40 px-2.5 py-0.5 text-[10px] font-extrabold uppercase text-amber-300">
                                {rack.warning_count} aviso{rack.warning_count > 1 ? 's' : ''}
                              </span>
                            )}
                          </div>
                        </div>

                        {/* Responsive full-width DIN-Rail grid (no horizontal scroll) */}
                        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-7 2xl:grid-cols-9 gap-2.5 p-2.5 rounded-xl border border-slate-700 bg-slate-950">
                            {visibleMods.map((mod) => {
                              const isSel = selectedMod?.module_key === mod.module_key;
                              const isErr = mod.status === 'ERROR';
                              const isWarn = mod.status === 'WARNING';
                              const topStrip = isErr
                                ? 'bg-rose-500'
                                : isWarn
                                  ? 'bg-amber-400'
                                  : mod.is_safety
                                    ? 'bg-yellow-400'
                                    : HW_TOP_STRIP[mod.module_type] || 'bg-slate-500';
                              const ledCls = isErr
                                ? 'bg-rose-500 shadow-[0_0_8px_#f43f5e] animate-pulse'
                                : isWarn
                                  ? 'bg-amber-400 shadow-[0_0_6px_#fbbf24]'
                                  : 'bg-emerald-400 shadow-[0_0_6px_#34d399]';
                              return (
                                <button
                                  key={mod.module_key}
                                  type="button"
                                  onClick={() => setSelectedModKey(mod.module_key)}
                                  onDoubleClick={(event) => {
                                    event.preventDefault();
                                    event.stopPropagation();
                                    setHwDetailKey(mod.module_key);
                                    setHwDetailRackName(rack.name);
                                  }}
                                  title="Doble clic para ver detalle, errores y pilotos DIO"
                                  className={`relative z-10 w-full min-w-0 rounded-xl border-2 text-left overflow-hidden flex flex-col justify-between transition shadow-lg ${
                                    isErr
                                      ? 'border-rose-500 bg-rose-950/50 ring-2 ring-rose-500/40'
                                      : isWarn
                                        ? 'border-amber-400 bg-amber-950/25'
                                        : isSel
                                          ? 'border-sky-400 bg-slate-900 ring-2 ring-sky-400/40'
                                          : 'border-slate-700 bg-slate-900 hover:border-amber-500/60'
                                  } ${isSel && isErr ? 'ring-4 ring-rose-400/60' : ''}`}
                                >
                                  {/* Colored Top Accent Strip */}
                                  <div className={`h-2 w-full ${topStrip}`} />

                                  <div className="p-2.5 flex-1 flex flex-col justify-between gap-2">
                                    {/* Slot + Status LED */}
                                    <div className="flex items-start justify-between gap-1">
                                      <div className="flex min-w-0 flex-wrap items-center gap-1">
                                        <span className="font-mono-ind text-[10px] font-bold uppercase text-slate-400">
                                          SLOT {mod.slot}
                                        </span>
                                        {mod.designation && (
                                          <span
                                            title="Designación eléctrica del módulo"
                                            className="rounded border border-amber-400/50 bg-amber-500/15 px-1.5 py-0.5 font-mono-ind text-[9px] font-extrabold text-amber-200"
                                          >
                                            {mod.designation}
                                          </span>
                                        )}
                                      </div>
                                      <div className="flex items-center gap-1 shrink-0">
                                        <span className={`text-[9px] font-extrabold uppercase ${isErr ? 'text-rose-300' : isWarn ? 'text-amber-300' : 'text-emerald-300'}`}>
                                          {isErr ? 'SF' : isWarn ? 'WARN' : 'RUN'}
                                        </span>
                                        <span className={`h-2.5 w-2.5 rounded-full ${ledCls}`} />
                                      </div>
                                    </div>

                                    {/* Label & Type */}
                                    <div className="space-y-1 min-w-0">
                                      <div className="font-mono-ind text-xs font-extrabold text-white truncate" title={mod.label}>
                                        {mod.label}
                                      </div>
                                      <div className="flex flex-wrap items-center gap-1">
                                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[9px] font-bold uppercase text-slate-200">
                                          {mod.module_type}
                                        </span>
                                        {mod.is_safety && (
                                          <span className="rounded bg-yellow-400 px-1.5 py-0.5 text-[9px] font-black uppercase text-slate-950">
                                            F-SAFE
                                          </span>
                                        )}
                                      </div>
                                      <div className="font-mono-ind text-[10px] text-sky-300 truncate" title={mod.ip_address || mod.address_range}>
                                        {mod.ip_address || mod.address_range}
                                      </div>
                                    </div>

                                    {/* Mini Live Channel LED Matrix */}
                                    {mod.channels.length > 0 && (
                                      <div className="grid grid-cols-8 gap-1 pt-1 border-t border-slate-800/80">
                                        {mod.channels.slice(0, 16).map((ch) => {
                                          const chErr = Boolean(
                                            ch.fault || ch.check_status === 'NOK' || ch.check_status === 'CROSSED',
                                          );
                                          const dotCls = chErr
                                            ? 'bg-rose-500 shadow-[0_0_5px_#f43f5e]'
                                            : ch.nc_fault
                                              ? 'bg-amber-400'
                                              : ch.bool_value === true || (ch.ma_value !== null && ch.ma_value >= 4)
                                                ? 'bg-emerald-400'
                                                : 'bg-slate-700';
                                          return (
                                            <span
                                              key={ch.signal_id}
                                              title={`${ch.tag} (${ch.address})`}
                                              className={`h-2 w-2 rounded-full ${dotCls}`}
                                            />
                                          );
                                        })}
                                      </div>
                                    )}

                                    {/* Error/Warning footer */}
                                    {isErr ? (
                                      <div className="rounded bg-rose-600 px-1.5 py-0.5 text-[9px] font-extrabold uppercase text-white text-center truncate">
                                        {mod.errors.length} Error{mod.errors.length > 1 ? 'es' : ''}
                                      </div>
                                    ) : isWarn ? (
                                      <div className="rounded bg-amber-500/25 border border-amber-400/50 px-1.5 py-0.5 text-[9px] font-extrabold uppercase text-amber-200 text-center truncate">
                                        {mod.warnings.length} Aviso{mod.warnings.length > 1 ? 's' : ''}
                                      </div>
                                    ) : (
                                      <div className="text-[10px] text-slate-400 truncate">
                                        {mod.channel_count > 0 ? `${mod.channel_count} canales` : mod.subtitle}
                                      </div>
                                    )}
                                  </div>
                                </button>
                              );
                            })}
                        </div>
                      </section>
                    );
                  })}
                </div>

                {/* Selected Module Inspector */}
                {selectedMod && (
                  <section
                    className={`rounded-2xl border p-5 space-y-4 ${
                      selectedMod.status === 'ERROR'
                        ? 'border-rose-500 bg-rose-950/15'
                        : selectedMod.status === 'WARNING'
                          ? 'border-amber-500/50 bg-slate-900'
                          : 'border-slate-800 bg-slate-900'
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded bg-slate-800 px-2 py-0.5 font-mono-ind text-[11px] font-bold text-slate-300">
                            SLOT {selectedMod.slot}
                          </span>
                          <h3 className="font-mono-ind text-xl font-black text-white">{selectedMod.label}</h3>
                          <label className="flex items-center gap-1.5 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[10px] font-bold uppercase text-slate-400">
                            Nº módulo
                            <input
                              key={`${selectedMod.module_key}:${selectedMod.designation || ''}`}
                              defaultValue={selectedMod.designation || ''}
                              placeholder="550A1"
                              disabled={hwDesignationBusy}
                              onBlur={(e) => {
                                const value = e.target.value.trim();
                                if (value !== (selectedMod.designation || '')) {
                                  void handleSaveHwDesignation(selectedMod.module_key, value);
                                }
                              }}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') {
                                  (e.target as HTMLInputElement).blur();
                                }
                              }}
                              title="Designación eléctrica del módulo (ej. 550A1)"
                              className="w-24 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 font-mono-ind text-xs normal-case font-extrabold text-amber-200 disabled:opacity-50"
                            />
                          </label>
                          <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-bold uppercase text-sky-300">
                            {selectedMod.module_type}
                          </span>
                          {selectedMod.is_safety && (
                            <span className="rounded bg-yellow-400 px-2 py-0.5 text-[10px] font-black uppercase text-slate-950">
                              F-Safety
                            </span>
                          )}
                          <span
                            className={`rounded px-2.5 py-0.5 text-[11px] font-extrabold uppercase ${
                              selectedMod.status === 'ERROR'
                                ? 'bg-rose-600 text-white'
                                : selectedMod.status === 'WARNING'
                                  ? 'bg-amber-500 text-slate-950'
                                  : 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                            }`}
                          >
                            {selectedMod.status}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                          {selectedMod.device_model && <span>Modelo: <b className="text-slate-200">{selectedMod.device_model}</b></span>}
                          {selectedMod.cabinet && <span>Armario: <b className="text-slate-200">{selectedMod.cabinet}</b></span>}
                          <span>Direcciones: <b className="font-mono-ind text-sky-300">{selectedMod.address_range}</b></span>
                          {selectedMod.ip_address && (
                            <span>IP: <b className="font-mono-ind text-sky-300">{selectedMod.ip_address}</b></span>
                          )}
                          <span>Canales: <b className="text-slate-200">{selectedMod.channel_count}</b></span>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        {hasSchematics && (
                          <button
                            type="button"
                            onClick={() => openSchematicViewer({ query: selectedMod.label })}
                            className="min-h-[38px] px-3 rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 text-xs font-bold flex items-center gap-1.5"
                          >
                            <FileText className="h-3.5 w-3.5" /> Ver en esquema PDF
                          </button>
                        )}
                        {driverType === 'mock' && showSimulatorControls && (
                          <button
                            type="button"
                            disabled={hwFaultBusy}
                            onClick={() => handleToggleHwFault(selectedMod)}
                            className={`min-h-[38px] px-3 rounded-lg border text-xs font-bold flex items-center gap-1.5 disabled:opacity-50 ${
                              selectedMod.simulated_fault
                                ? 'border-emerald-400 bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30'
                                : 'border-rose-500/50 bg-rose-500/15 text-rose-300 hover:bg-rose-500/25'
                            }`}
                          >
                            <AlertTriangle className="h-3.5 w-3.5" />
                            {selectedMod.simulated_fault ? 'Quitar fallo simulado' : 'Simular fallo hardware'}
                          </button>
                        )}
                      </div>
                    </div>

                    {selectedMod.errors.length > 0 && (
                      <div className="rounded-xl border border-rose-500 bg-rose-950/35 p-3 space-y-1">
                        <div className="text-xs font-extrabold uppercase tracking-wide text-rose-300 flex items-center gap-1.5">
                          <XCircle className="h-4 w-4" /> Errores detectados
                        </div>
                        <ul className="list-disc list-inside text-xs text-rose-200 space-y-0.5">
                          {selectedMod.errors.map((err, i) => (
                            <li key={i}>{err}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {selectedMod.warnings.length > 0 && (
                      <div className="rounded-xl border border-amber-500/50 bg-amber-950/30 p-3 space-y-1">
                        <div className="text-xs font-extrabold uppercase tracking-wide text-amber-300 flex items-center gap-1.5">
                          <AlertTriangle className="h-4 w-4" /> Avisos
                        </div>
                        <ul className="list-disc list-inside text-xs text-amber-200 space-y-0.5">
                          {selectedMod.warnings.map((w, i) => (
                            <li key={i}>{w}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {selectedMod.channels.length === 0 ? (
                      <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 text-xs text-slate-400">
                        Este módulo no tiene canales de E/S asociados directamente (CPU, cabecera de red o accionamiento).
                      </div>
                    ) : (
                      <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-x-auto">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-slate-900 text-slate-400 uppercase text-[10px]">
                            <tr>
                              <th className="px-3 py-2">Canal</th>
                              <th className="px-3 py-2">Tag</th>
                              <th className="px-3 py-2">Ref. PLC</th>
                              <th className="px-3 py-2">Dirección</th>
                              <th className="px-3 py-2">Tipo</th>
                              <th className="px-3 py-2">NO/NC</th>
                              <th className="px-3 py-2">En vivo</th>
                              <th className="px-3 py-2">Estado</th>
                              <th className="px-3 py-2">Comentario</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800">
                            {selectedMod.channels.map((ch) => {
                              const rowErr = Boolean(
                                ch.fault || ch.check_status === 'NOK' || ch.check_status === 'CROSSED',
                              );
                              return (
                                <tr
                                  key={ch.signal_id}
                                  className={rowErr ? 'bg-rose-950/25' : ch.nc_fault ? 'bg-amber-950/15' : 'hover:bg-slate-800/40'}
                                >
                                  <td className="px-3 py-2 font-mono-ind text-slate-400">{ch.channel}</td>
                                  <td className="px-3 py-2 font-mono-ind font-bold text-white">{ch.tag}</td>
                                  <td className="px-3 py-2 font-mono-ind whitespace-nowrap">
                                    {ch.plc_ref ? (
                                      <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 text-[10px] font-extrabold text-violet-300">
                                        {ch.plc_ref}
                                      </span>
                                    ) : (
                                      <span className="text-slate-500">-</span>
                                    )}
                                  </td>
                                  <td className="px-3 py-2 font-mono-ind text-sky-300">{ch.address || '-'}</td>
                                  <td className="px-3 py-2">
                                    <span className="font-bold text-slate-200">{ch.io_type}</span>
                                    {ch.is_safety && (
                                      <span className="ml-1 rounded bg-yellow-400 px-1 py-0.5 text-[9px] font-black text-slate-950">
                                        F
                                      </span>
                                    )}
                                  </td>
                                  <td className="px-3 py-2">
                                    <NormalStateBadge state={ch.normal_state} />
                                  </td>
                                  <td className="px-3 py-2 font-mono-ind">
                                    {ch.io_type === 'AI' || ch.io_type === 'AO' ? (
                                      <span className={ch.fault ? 'text-rose-400 font-bold' : 'text-violet-300'}>
                                        {ch.ma_value !== null ? `${ch.ma_value} mA` : '-'}
                                        {ch.eng_value !== null ? ` (${ch.eng_value} ${ch.eng_unit})` : ''}
                                      </span>
                                    ) : (
                                      <span
                                        className={`inline-flex items-center gap-1 font-bold ${
                                          ch.bool_value ? 'text-emerald-400' : 'text-slate-400'
                                        }`}
                                      >
                                        <span
                                          className={`h-2 w-2 rounded-full ${
                                            ch.bool_value ? 'bg-emerald-400' : 'bg-slate-600'
                                          }`}
                                        />
                                        {ch.bool_value ? '1' : '0'}
                                      </span>
                                    )}
                                  </td>
                                  <td className="px-3 py-2">
                                    {ch.fault ? (
                                      <span className="rounded bg-rose-600 px-1.5 py-0.5 text-[10px] font-extrabold text-white">
                                        {ch.fault}
                                      </span>
                                    ) : (
                                      <span
                                        className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                          ch.check_status === 'OK'
                                            ? 'bg-emerald-500/20 text-emerald-300'
                                            : ch.check_status === 'NOK'
                                              ? 'bg-rose-600 text-white'
                                              : ch.check_status === 'CROSSED'
                                                ? 'bg-amber-500 text-slate-950'
                                                : 'bg-slate-800 text-slate-400'
                                        }`}
                                      >
                                        {ch.check_status}
                                      </span>
                                    )}
                                  </td>
                                  <td className="px-3 py-2 text-slate-300 max-w-xs truncate" title={ch.description}>
                                    {ch.description || '-'}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </section>
                )}
              </>
            );
          })()}
        </div>
      )}

      {/* ================== NETWORK / DEVICES CONNECTIVITY CHECKER ================== */}
      {tab === 'network' && (
        <div className="space-y-4">
          {/* KPI Filter Cards */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
            {(
              [
                { key: 'ALL' as const, label: 'Todos', count: netSummary.total, cls: 'text-slate-100 border-slate-700' },
                { key: 'ONLINE' as const, label: 'Online', count: netSummary.online, cls: 'text-emerald-300 border-emerald-500/40' },
                { key: 'DEGRADED' as const, label: 'Degradado', count: netSummary.degraded, cls: 'text-amber-300 border-amber-500/40' },
                { key: 'OFFLINE' as const, label: 'Offline', count: netSummary.offline, cls: 'text-rose-300 border-rose-500/40' },
                { key: 'UNKNOWN' as const, label: 'Sin comprobar', count: netSummary.unknown, cls: 'text-slate-400 border-slate-700' },
              ]
            ).map((kpi) => {
              const active = netStatusFilter === kpi.key;
              return (
                <button
                  key={kpi.key}
                  type="button"
                  onClick={() => setNetStatusFilter(kpi.key)}
                  className={`rounded-xl border p-3 text-left transition ${
                    active ? 'bg-amber-500/15 border-amber-400 shadow' : 'bg-slate-900 hover:bg-slate-800/50'
                  } ${active ? '' : kpi.cls}`}
                >
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">{kpi.label}</div>
                  <div className={`text-2xl font-black font-mono-ind mt-0.5 ${active ? 'text-amber-300' : kpi.cls.split(' ')[0]}`}>
                    {kpi.count}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Toolbar (2 aligned rows) */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-3.5 space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={netChecking || netDevices.length === 0}
                onClick={() => handleCheckAllDevices(false)}
                className="min-h-[42px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-extrabold text-xs uppercase tracking-wide flex items-center gap-2"
              >
                <RefreshCw className={`h-4 w-4 ${netChecking ? 'animate-spin' : ''}`} />
                {netChecking ? 'Comprobando...' : 'Comprobar todos'}
              </button>
              <button
                type="button"
                onClick={() => setNetAutoCheck((v) => !v)}
                className={`min-h-[42px] px-3 rounded-xl border text-xs font-bold flex items-center gap-1.5 ${
                  netAutoCheck
                    ? 'border-emerald-400 bg-emerald-500/20 text-emerald-300'
                    : 'border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800'
                }`}
              >
                <Activity className={`h-4 w-4 ${netAutoCheck ? 'animate-pulse' : ''}`} />
                Auto-check (5s)
              </button>
              <button
                type="button"
                disabled={netSyncing}
                onClick={handleSyncDevices}
                className="min-h-[42px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5 disabled:opacity-50"
              >
                <Server className="h-4 w-4 text-sky-400" />
                {netSyncing ? 'Sincronizando...' : 'Sincronizar del proyecto'}
              </button>
              <button
                type="button"
                onClick={() => setShowNetForm((v) => !v)}
                className="min-h-[42px] px-3 rounded-xl border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-xs font-bold text-sky-300 flex items-center gap-1.5"
              >
                <Plus className="h-4 w-4" /> Añadir dispositivo
              </button>
              {showSimulatorControls && (
                <label className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer px-2">
                  <input
                    type="checkbox"
                    checked={netSimulate}
                    onChange={(e) => setNetSimulate(e.target.checked)}
                    className="h-4 w-4 accent-amber-500"
                  />
                  Simular red
                </label>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <SearchableSelect
                value={netCatFilter}
                onChange={(val) => setNetCatFilter(val as 'ALL' | DeviceCategory)}
                options={[
                  { value: 'ALL', label: 'Todas las categorías' },
                  ...(Object.entries(DEVICE_CATEGORY_LABELS) as Array<[DeviceCategory, string]>).map(
                    ([k, label]) => ({ value: k, label }),
                  ),
                ]}
                searchPlaceholder="Categoría..."
                className="w-full sm:w-[195px]"
                buttonClassName="min-h-[42px] px-3 text-xs font-bold"
                ariaLabel="Filtrar por categoría de dispositivo"
              />
              <div className="relative flex-1 min-w-[200px]">
                <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={netSearch}
                  onChange={(e) => setNetSearch(e.target.value)}
                  placeholder="Buscar tag, IP, modelo..."
                  className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 pl-9 pr-3 text-xs text-white focus:border-amber-500 focus:outline-none"
                />
              </div>
            </div>
          </div>

          {netElapsedMs !== null && (
            <div className="text-[11px] text-slate-400 px-1">
              Último barrido completado en <b className="font-mono-ind text-slate-200">{Math.round(netElapsedMs)} ms</b>
              {netSimulate ? ' · Modo simulación activo (sin red real)' : ' · Comprobación real ICMP / TCP'}
            </div>
          )}

          {/* Add device collapsible form */}
          {showNetForm && (
            <form
              onSubmit={handleCreateDevice}
              className="rounded-2xl border border-slate-700 bg-slate-900 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3"
            >
              <input
                value={ndTag}
                onChange={(e) => setNdTag(e.target.value)}
                placeholder="Tag (ej. 316M1, GW-ASI1)"
                className="min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
              />
              <input
                value={ndName}
                onChange={(e) => setNdName(e.target.value)}
                placeholder="Nombre / Descripción"
                className="min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <SearchableSelect
                value={ndCategory}
                onChange={(val) => setNdCategory(val as DeviceCategory)}
                options={(Object.entries(DEVICE_CATEGORY_LABELS) as Array<[DeviceCategory, string]>).map(
                  ([k, label]) => ({ value: k, label }),
                )}
                searchPlaceholder="Buscar tipo..."
                buttonClassName="min-h-[42px] px-2.5 text-xs"
                ariaLabel="Categoría del nuevo dispositivo"
              />
              <input
                required
                value={ndIp}
                onChange={(e) => setNdIp(e.target.value)}
                placeholder="IP / Host (ej. 192.168.0.10) *"
                className="min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
              />
              <input
                value={ndPort}
                onChange={(e) => setNdPort(e.target.value)}
                placeholder="Puerto TCP opcional (ej. 80, 102, 4840)"
                className="min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
              />
              <input
                value={ndVendor}
                onChange={(e) => setNdVendor(e.target.value)}
                placeholder="Fabricante (ej. Siemens, Omron, Lenze)"
                className="min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <input
                value={ndModel}
                onChange={(e) => setNdModel(e.target.value)}
                placeholder="Modelo / Referencia"
                className="min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <button
                type="submit"
                className="min-h-[42px] rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 font-extrabold text-xs uppercase tracking-wide"
              >
                Guardar dispositivo
              </button>
            </form>
          )}

          {/* Device List */}
          {(() => {
            const q = netSearch.trim().toLowerCase();
            const filtered = netDevices.filter((d) => {
              if (netStatusFilter !== 'ALL' && d.last_status !== netStatusFilter) return false;
              if (netCatFilter !== 'ALL' && d.category !== netCatFilter) return false;
              if (!q) return true;
              return (
                d.tag.toLowerCase().includes(q) ||
                d.name.toLowerCase().includes(q) ||
                d.ip_address.toLowerCase().includes(q) ||
                d.vendor.toLowerCase().includes(q) ||
                d.model.toLowerCase().includes(q)
              );
            });

            if (netDevices.length === 0) {
              return (
                <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400 space-y-2">
                  <div>No hay dispositivos de red registrados en este proyecto.</div>
                  <div className="text-xs text-slate-500">
                    Pulsa <b>Sincronizar del proyecto</b> para importar PLC, servos y variadores con IP, o <b>Añadir dispositivo</b> manualmente.
                  </div>
                </div>
              );
            }

            if (filtered.length === 0) {
              return (
                <div className="rounded-2xl border border-slate-800 bg-slate-900 p-6 text-center text-xs text-slate-400">
                  Ningún dispositivo coincide con los filtros actuales.
                </div>
              );
            }

            return (
              <div className="space-y-2">
                {filtered.map((d) => {
                  const cat = (DEVICE_CATEGORY_LABELS[d.category] ? d.category : 'other') as DeviceCategory;
                  const isBusy = netCheckingId === d.id;
                  const statusCls =
                    d.last_status === 'ONLINE'
                      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                      : d.last_status === 'DEGRADED'
                        ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                        : d.last_status === 'OFFLINE'
                          ? 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                          : 'bg-slate-800 text-slate-400 border-slate-700';
                  const ledCls =
                    d.last_status === 'ONLINE'
                      ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]'
                      : d.last_status === 'DEGRADED'
                        ? 'bg-amber-400 shadow-[0_0_8px_#fbbf24]'
                        : d.last_status === 'OFFLINE'
                          ? 'bg-rose-500 shadow-[0_0_8px_#f43f5e]'
                          : 'bg-slate-600';
                  return (
                    <div
                      key={d.id}
                      className={`rounded-xl border p-3.5 flex flex-wrap items-center justify-between gap-3 ${
                        d.last_status === 'OFFLINE'
                          ? 'border-rose-500/50 bg-rose-950/15'
                          : d.last_status === 'DEGRADED'
                            ? 'border-amber-500/40 bg-amber-950/15'
                            : 'border-slate-800 bg-slate-900'
                      }`}
                    >
                      <div className="flex items-start gap-3 min-w-0 flex-1">
                        <span className={`h-3.5 w-3.5 rounded-full shrink-0 mt-1 ${ledCls}`} />
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono-ind font-extrabold text-sm text-white">{d.tag}</span>
                            <span className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${DEVICE_CATEGORY_BADGE[cat]}`}>
                              {DEVICE_CATEGORY_LABELS[cat]}
                            </span>
                            <span className="font-mono-ind text-xs font-semibold text-sky-300">
                              {d.ip_address}
                              {d.tcp_port ? `:${d.tcp_port}` : ''}
                            </span>
                            <span className={`rounded border px-2 py-0.5 text-[10px] font-extrabold uppercase ${statusCls}`}>
                              {d.last_status === 'UNKNOWN' ? 'SIN PROBAR' : d.last_status}
                            </span>
                            {d.last_latency_ms !== null && (
                              <span className="font-mono-ind text-[11px] font-bold text-slate-300">
                                {d.last_latency_ms} ms
                              </span>
                            )}
                          </div>
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-400">
                            <span className="text-slate-200">{d.name}</span>
                            {(d.vendor || d.model) && (
                              <span>· {[d.vendor, d.model].filter(Boolean).join(' ')}</span>
                            )}
                            {d.last_ping_ok !== null && (
                              <span
                                className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                  d.last_ping_ok ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/15 text-rose-300'
                                }`}
                              >
                                ICMP {d.last_ping_ok ? 'OK' : 'FAIL'}
                              </span>
                            )}
                            {d.tcp_port && d.last_tcp_ok !== null && (
                              <span
                                className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                  d.last_tcp_ok ? 'bg-emerald-500/15 text-emerald-300' : 'bg-amber-500/15 text-amber-300'
                                }`}
                              >
                                TCP:{d.tcp_port} {d.last_tcp_ok ? 'OK' : 'FAIL'}
                              </span>
                            )}
                          </div>
                          {d.last_error && (
                            <div className="text-[11px] text-amber-300 font-medium">{d.last_error}</div>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleCheckSingleDevice(d)}
                          className="min-h-[36px] px-3 rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
                        >
                          <RefreshCw className={`h-3.5 w-3.5 ${isBusy ? 'animate-spin' : ''}`} />
                          Probar
                        </button>
                        {hasSchematics && (
                          <button
                            type="button"
                            onClick={() => openSchematicViewer({ query: d.tag })}
                            className="min-h-[36px] px-2.5 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-amber-300 text-xs font-bold flex items-center gap-1"
                            title="Buscar en esquema PDF"
                          >
                            <FileText className="h-3.5 w-3.5" />
                            <span className="hidden sm:inline">Esquema</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleDeleteDevice(d)}
                          className="min-h-[36px] min-w-[36px] rounded-lg border border-slate-700 bg-slate-950 hover:bg-rose-500/20 hover:border-rose-500/40 text-slate-400 hover:text-rose-300 flex items-center justify-center"
                          title="Eliminar dispositivo"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })()}
        </div>
      )}

      {/* ================== INDUSTRIAL SCANNER: IP / PROFINET / ETHERCAT ================== */}
      {tab === 'scanner' && (
        <NetworkScannerPanel
          projectId={activeProjectId}
          onDeviceAdded={async () => {
            try {
              const res = await api.listNetworkDevices(activeProjectId);
              setNetDevices(res.devices);
              setNetSummary(res.summary);
            } catch {
              // ignore refresh error
            }
          }}
        />
      )}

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
                <h2 className="text-base font-extrabold text-white">Rebotes activos y registrados</h2>
                <p className="text-xs text-slate-400">
                  Umbral: ≥ {chatter.min_toggles} flancos en la ventana. Los avisos se mantienen hasta confirmarlos cuando ya han pasado.
                </p>
              </div>
              <span className="rounded-lg bg-slate-800 px-3 py-1 font-mono-ind text-sm font-bold text-slate-200">
                {chatter.active_count} activos · {chatter.alerts.length} registrados
              </span>
            </div>
            {chatter.alerts.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">
                Sin rebotes registrados. Puedes activar <b>Chattering</b> en el panel <b>Simulador</b> para probar esta vista.
              </div>
            ) : (
              <div className="space-y-2">
                {chatter.alerts.map((it) => (
                  <div
                    key={it.id}
                    className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 ${
                      it.active
                        ? 'border-rose-500/50 bg-rose-950/25'
                        : 'border-amber-500/30 bg-amber-500/5'
                    }`}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-white">{it.tag}</span>
                        <span className="font-mono-ind text-xs text-rose-300">{it.address}</span>
                        <BusBadge busType={it.bus_type} node={it.bus_node_address} />
                      </div>
                      <div className="text-xs text-slate-300">{it.description}</div>
                      <div className="text-[11px] text-slate-400">
                        Último aviso: {it.last_detected_at ? new Date(it.last_detected_at).toLocaleString('es-ES') : '-'}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-3 font-mono-ind">
                      <span className="text-sm font-bold text-rose-300">{it.toggles} flancos · ~{it.hz.toFixed(1)} Hz</span>
                      <span className={`rounded px-2 py-1 text-[10px] font-extrabold ${it.severity === 'CRITICAL' ? 'bg-rose-600 text-white' : 'bg-amber-500 text-slate-950'}`}>
                        {it.severity}
                      </span>
                      <span className={`rounded px-2 py-1 text-[10px] font-extrabold ${it.active ? 'bg-rose-600 text-white' : 'bg-amber-500 text-slate-950'}`}>
                        {it.active ? 'SIGUE PASANDO' : 'HA PASADO'}
                      </span>
                      {!it.active && (
                        <button
                          type="button"
                          onClick={() => confirmChatteringAlert(it.id)}
                          className="min-h-[32px] rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 text-[10px] font-extrabold text-emerald-300 hover:bg-emerald-500/20"
                        >
                          Confirmar y eliminar
                        </button>
                      )}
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
          {/* Toolbar */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-3.5 flex flex-wrap items-center justify-between gap-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={actSyncing}
                onClick={handleSyncActuators}
                className="min-h-[42px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-extrabold text-xs uppercase tracking-wide flex items-center gap-2"
              >
                <RefreshCw className={`h-4 w-4 ${actSyncing ? 'animate-spin' : ''}`} />
                {actSyncing ? 'Detectando...' : 'Detectar del proyecto'}
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowActForm(!showActForm);
                  if (!actDoExt && doSignals[0]) setActDoExt(doSignals[0].id);
                }}
                className="min-h-[42px] px-3 rounded-xl border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-xs font-bold text-sky-300 flex items-center gap-1.5"
              >
                <Plus className="h-4 w-4" /> Nuevo actuador
              </button>
              <div className="flex items-center rounded-xl border border-slate-700 bg-slate-950 p-1 gap-1">
                {(
                  [
                    { id: 'ALL' as const, label: `Todos (${actuators.length})` },
                    {
                      id: 'WITH_SENSORS' as const,
                      label: `Con detectores (${actuators.filter((a) => a.di_retracted_id !== null || a.di_extended_id !== null).length})`,
                    },
                    {
                      id: 'COIL_ONLY' as const,
                      label: `Solo bobina (${actuators.filter((a) => a.di_retracted_id === null && a.di_extended_id === null).length})`,
                    },
                  ]
                ).map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setActFilter(f.id)}
                    className={`min-h-[32px] px-2.5 rounded-lg text-[11px] font-bold transition ${
                      actFilter === f.id
                        ? 'bg-sky-500 text-slate-950'
                        : 'text-slate-300 hover:bg-slate-800'
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="relative flex-1 min-w-[200px] max-w-xs">
              <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={actSearch}
                onChange={(e) => setActSearch(e.target.value)}
                placeholder="Buscar EV, PLC.EV[X], PLC.OUT[X], %Q..."
                className="w-full min-h-[42px] rounded-xl border border-slate-700 bg-slate-950 pl-9 pr-3 text-xs text-white focus:border-amber-500 focus:outline-none"
              />
            </div>
          </div>

          {showActForm && (
            <form onSubmit={handleCreateActuator} className="rounded-2xl border border-slate-700 bg-slate-900 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              <input
                required
                value={actName}
                onChange={(e) => setActName(e.target.value)}
                placeholder="Nombre cilindro / EV"
                className="min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
              />
              <SearchableSelect
                value={String(actDoExt)}
                onChange={(val) => setActDoExt(Number(val))}
                options={[
                  { value: '0', label: 'DO Avance (+)...' },
                  ...doSignals.map((s) => ({
                    value: String(s.id),
                    label: `${s.tag} (${s.address})`,
                    sublabel: s.description || undefined,
                    keywords: [s.tag, s.address, s.description, s.wire_number, s.bus_node_address]
                      .filter(Boolean)
                      .join(' '),
                  })),
                ]}
                placeholder="DO Avance (+)..."
                searchPlaceholder="Buscar DO, comentario, %Q..."
                buttonClassName="min-h-[42px] px-2 text-xs"
                ariaLabel="DO de avance"
              />
              <SearchableSelect
                value={String(actDoRet)}
                onChange={(val) => setActDoRet(Number(val))}
                options={[
                  { value: '0', label: 'DO Retroceso (-) (opc.)' },
                  ...doSignals.map((s) => ({
                    value: String(s.id),
                    label: `${s.tag} (${s.address})`,
                    sublabel: s.description || undefined,
                    keywords: [s.tag, s.address, s.description, s.wire_number, s.bus_node_address]
                      .filter(Boolean)
                      .join(' '),
                  })),
                ]}
                placeholder="DO Retroceso (-) (opc.)"
                searchPlaceholder="Buscar DO, comentario, %Q..."
                buttonClassName="min-h-[42px] px-2 text-xs"
                ariaLabel="DO de retroceso"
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
                <input
                  type="number"
                  min={0.5}
                  max={60}
                  step={0.5}
                  value={actTimeoutSec}
                  onChange={(e) => setActTimeoutSec(e.target.value)}
                  title="Timeout en segundos (0.5 – 60)"
                  placeholder="s"
                  className="w-16 min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-2 text-center font-mono-ind text-xs text-white"
                />
                <button type="submit" className="min-h-[42px] px-3 rounded-lg bg-sky-500 text-slate-950 font-extrabold text-xs">
                  Crear
                </button>
              </div>
            </form>
          )}

          {(() => {
            const q = actSearch.trim().toLowerCase();
            const filtered = actuators.filter((a) => {
              const hasSensors = a.di_retracted_id !== null || a.di_extended_id !== null;
              if (actFilter === 'WITH_SENSORS' && !hasSensors) return false;
              if (actFilter === 'COIL_ONLY' && hasSensors) return false;
              if (!q) return true;
              return [
                a.name,
                a.plc_ref,
                a.do_extend_tag,
                a.do_extend_plc_ref,
                a.do_extend_address,
                a.do_retract_tag,
                a.do_retract_plc_ref,
                a.do_retract_address,
                a.di_retracted_tag,
                a.di_retracted_plc_ref,
                a.di_extended_tag,
                a.di_extended_plc_ref,
              ]
                .filter(Boolean)
                .some((v) => String(v).toLowerCase().includes(q));
            });

            if (actuators.length === 0) {
              return (
                <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400 space-y-1">
                  <div>Sin actuadores configurados todavía.</div>
                  <div className="text-xs text-slate-500">
                    Pulsa <b>Detectar del proyecto</b> para agrupar automáticamente las electroválvulas (EVs) y sus finales de carrera.
                  </div>
                </div>
              );
            }

            if (filtered.length === 0) {
              return (
                <div className="rounded-2xl border border-slate-800 bg-slate-900 p-6 text-center text-xs text-slate-400">
                  Ningún actuador coincide con los filtros actuales.
                </div>
              );
            }

            return (
              <div className="grid grid-cols-1 lg:grid-cols-2 2xl:grid-cols-3 gap-4">
                {filtered.map((act) => (
                  <CylinderVisualCard
                    key={act.id}
                    projectId={activeProjectId}
                    actuator={act}
                    hasSchematics={hasSchematics}
                    testing={testingActId === act.id}
                    onTest={handleTestActuator}
                    onUpdateTimeout={handleUpdateActuatorTimeout}
                    onDelete={async (a) => {
                      await api.deleteActuator(activeProjectId, a.id);
                      setActuators((p) => p.filter((x) => x.id !== a.id));
                    }}
                  />
                ))}
              </div>
            );
          })()}
        </div>
      )}

      {/* ================== INTERLOCKS: WHY WON'T IT START? ================== */}
      {tab === 'interlocks' && (
        <div className="space-y-4">
          {/* Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={ilkAutoBusy}
                onClick={handleAutoGenerateInterlock}
                className="min-h-[42px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-extrabold text-xs uppercase tracking-wide flex items-center gap-1.5"
              >
                <RefreshCw className={`h-4 w-4 ${ilkAutoBusy ? 'animate-spin' : ''}`} />
                {ilkAutoBusy ? 'Analizando señales...' : 'Autogenerar permisivos del proyecto'}
              </button>
              {(() => {
                const activeTree = selectedTreeId
                  ? interlocks.find((t) => t.id === selectedTreeId) ?? null
                  : null;
                return activeTree ? (
                  <button
                    type="button"
                    onClick={() => openEditInterlock(activeTree)}
                    className="min-h-[42px] px-3.5 rounded-xl border border-sky-500/40 bg-sky-500/15 hover:bg-sky-500/25 text-sky-300 font-bold text-xs flex items-center gap-1.5"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                    Editar árbol
                  </button>
                ) : null;
              })()}
              <button
                type="button"
                onClick={() => {
                  if (showIlkForm && editingTreeId === null) {
                    setShowIlkForm(false);
                  } else {
                    setEditingTreeId(null);
                    setIlkName('');
                    setIlkDesc('');
                    setIlkRootOp('AND');
                    setIlkGroups([
                      {
                        id: `g-${Date.now()}`,
                        label: 'Seguridad / Permisivos',
                        op: 'AND',
                        items: [],
                        pickSignalId: '',
                        pickExpected: true,
                      },
                    ]);
                    setShowIlkForm(true);
                  }
                }}
                className="min-h-[42px] px-3.5 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-100 font-bold text-xs flex items-center gap-1.5"
              >
                <Plus className="h-4 w-4 text-sky-400" />
                {showIlkForm && editingTreeId === null ? 'Cerrar editor' : 'Nuevo árbol'}
              </button>
            </div>
            {interlocks.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                {interlocks.map((t) => (
                  <div
                    key={t.id}
                    className={`inline-flex items-center rounded-lg border overflow-hidden ${
                      selectedTreeId === t.id
                        ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                        : 'border-slate-700 bg-slate-900 text-slate-300'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={async () => {
                        setSelectedTreeId(t.id);
                        setActiveEval(await api.evaluateInterlock(activeProjectId, t.id));
                      }}
                      className="min-h-[38px] px-3 text-xs font-bold"
                    >
                      {t.name}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteInterlock(t)}
                      title={`Eliminar ${t.name}`}
                      className="min-h-[38px] px-2 border-l border-slate-700/60 text-slate-400 hover:text-rose-400 hover:bg-rose-500/15"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Visual Tree Builder */}
          {showIlkForm && (
            <form
              onSubmit={handleSaveNewInterlock}
              className="rounded-2xl border border-slate-700 bg-slate-900 p-4 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm font-extrabold text-white flex items-center gap-2">
                  <GitBranch className="h-4 w-4 text-sky-400" />
                  {editingTreeId !== null ? `Editando árbol: ${ilkName || ''}` : 'Nuevo árbol de enclavamientos'}
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-slate-400 font-semibold">Operador raíz:</span>
                  {(['AND', 'OR'] as const).map((op) => (
                    <button
                      key={op}
                      type="button"
                      onClick={() => setIlkRootOp(op)}
                      className={`min-h-[30px] px-2.5 rounded-lg border font-mono-ind font-extrabold ${
                        ilkRootOp === op
                          ? 'border-sky-400 bg-sky-500 text-slate-950'
                          : 'border-slate-700 bg-slate-950 text-slate-300'
                      }`}
                    >
                      {op}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <input
                  required
                  value={ilkName}
                  onChange={(e) => setIlkName(e.target.value)}
                  placeholder="Nombre del árbol (ej. Arranque Paletizador)"
                  className="min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
                />
                <input
                  value={ilkDesc}
                  onChange={(e) => setIlkDesc(e.target.value)}
                  placeholder="Descripción opcional"
                  className="min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs text-white"
                />
              </div>

              <div className="space-y-3">
                {ilkGroups.map((g, gIdx) => (
                  <div key={g.id} className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 space-y-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        value={g.label}
                        onChange={(e) =>
                          setIlkGroups((prev) =>
                            prev.map((x) => (x.id === g.id ? { ...x, label: e.target.value } : x)),
                          )
                        }
                        placeholder="Nombre del grupo"
                        className="flex-1 min-w-[180px] min-h-[36px] rounded-lg border border-slate-700 bg-slate-900 px-3 text-xs font-bold text-white"
                      />
                      <div className="flex items-center gap-1">
                        {(['AND', 'OR'] as const).map((op) => (
                          <button
                            key={op}
                            type="button"
                            onClick={() =>
                              setIlkGroups((prev) =>
                                prev.map((x) => (x.id === g.id ? { ...x, op } : x)),
                              )
                            }
                            className={`min-h-[32px] px-2 rounded border text-[11px] font-mono-ind font-extrabold ${
                              g.op === op
                                ? 'border-amber-400 bg-amber-500 text-slate-950'
                                : 'border-slate-700 bg-slate-900 text-slate-400'
                            }`}
                          >
                            {op}
                          </button>
                        ))}
                      </div>
                      {ilkGroups.length > 1 && (
                        <button
                          type="button"
                          onClick={() => setIlkGroups((prev) => prev.filter((_, idx) => idx !== gIdx))}
                          className="p-1.5 text-slate-400 hover:text-rose-400"
                          title="Eliminar grupo"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>

                    {/* Add condition row */}
                    <div className="flex flex-wrap items-center gap-2">
                      <SearchableSelect
                        value={g.pickSignalId}
                        onChange={(val) =>
                          setIlkGroups((prev) =>
                            prev.map((x) => (x.id === g.id ? { ...x, pickSignalId: val } : x)),
                          )
                        }
                        options={[
                          { value: '', label: 'Seleccionar señal (DI / DO)...' },
                          ...signals
                            .filter((s) => s.io_type === 'DI' || s.io_type === 'DO')
                            .map((s) => ({
                              value: String(s.id),
                              label: `${s.tag} ${s.plc_ref ? `[${s.plc_ref}]` : ''} (${s.address})`,
                              sublabel: s.description || undefined,
                              keywords: [s.tag, s.plc_ref, s.address, s.description].filter(Boolean).join(' '),
                            })),
                        ]}
                        searchPlaceholder="Buscar PLC.IN[X], PLC.OUT[X], tag, comentario..."
                        className="flex-1 min-w-[240px]"
                        buttonClassName="min-h-[36px] px-3 text-xs"
                        ariaLabel="Seleccionar señal para enclavamiento"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          setIlkGroups((prev) =>
                            prev.map((x) => (x.id === g.id ? { ...x, pickExpected: !x.pickExpected } : x)),
                          )
                        }
                        className={`min-h-[36px] px-3 rounded-lg border text-xs font-mono-ind font-bold ${
                          g.pickExpected
                            ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                            : 'border-rose-500/40 bg-rose-500/15 text-rose-300'
                        }`}
                      >
                        Esp: {g.pickExpected ? '1 (ON)' : '0 (OFF)'}
                      </button>
                      <button
                        type="button"
                        disabled={!g.pickSignalId}
                        onClick={() => {
                          const sig = signals.find((s) => String(s.id) === g.pickSignalId);
                          if (!sig) return;
                          setIlkGroups((prev) =>
                            prev.map((x) =>
                              x.id === g.id
                                ? {
                                    ...x,
                                    pickSignalId: '',
                                    items: [
                                      ...x.items,
                                      {
                                        id: `cond-${Date.now()}-${sig.id}`,
                                        signal_id: sig.id,
                                        expected_value: x.pickExpected,
                                        label: (sig.description || sig.tag).trim(),
                                      },
                                    ],
                                  }
                                : x,
                            ),
                          );
                        }}
                        className="min-h-[36px] px-3 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-40 text-slate-950 text-xs font-extrabold flex items-center gap-1"
                      >
                        <Plus className="h-3.5 w-3.5" /> Añadir
                      </button>
                    </div>

                    {g.items.length > 0 && (
                      <div className="divide-y divide-slate-800 rounded-lg border border-slate-800 bg-slate-900/60 overflow-hidden">
                        {g.items.map((it) => {
                          const sig = signals.find((s) => s.id === it.signal_id);
                          return (
                            <div
                              key={it.id}
                              className="px-3 py-1.5 flex flex-wrap items-center justify-between gap-2 text-xs"
                            >
                              <div className="flex flex-wrap items-center gap-2 min-w-0">
                                <span className="font-bold text-white">{sig?.tag || it.signal_id}</span>
                                {sig?.plc_ref && (
                                  <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
                                    {sig.plc_ref}
                                  </span>
                                )}
                                <span className="text-slate-400 truncate">{it.label}</span>
                              </div>
                              <div className="flex items-center gap-2 shrink-0">
                                <button
                                  type="button"
                                  title="Clic para alternar valor esperado (1 / 0)"
                                  onClick={() =>
                                    setIlkGroups((prev) =>
                                      prev.map((x) =>
                                        x.id === g.id
                                          ? {
                                              ...x,
                                              items: x.items.map((c) =>
                                                c.id === it.id
                                                  ? { ...c, expected_value: !c.expected_value }
                                                  : c,
                                              ),
                                            }
                                          : x,
                                      ),
                                    )
                                  }
                                  className={`rounded px-1.5 py-0.5 font-mono-ind text-[10px] font-bold border transition ${
                                    it.expected_value
                                      ? 'border-emerald-500/40 bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30'
                                      : 'border-rose-500/40 bg-rose-500/20 text-rose-300 hover:bg-rose-500/30'
                                  }`}
                                >
                                  = {it.expected_value ? '1' : '0'}
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    setIlkGroups((prev) =>
                                      prev.map((x) =>
                                        x.id === g.id
                                          ? { ...x, items: x.items.filter((c) => c.id !== it.id) }
                                          : x,
                                      ),
                                    )
                                  }
                                  className="text-slate-500 hover:text-rose-400"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() =>
                    setIlkGroups((prev) => [
                      ...prev,
                      {
                        id: `g-${Date.now()}`,
                        label: `Grupo ${prev.length + 1}`,
                        op: 'AND',
                        items: [],
                        pickSignalId: '',
                        pickExpected: true,
                      },
                    ])
                  }
                  className="min-h-[38px] px-3 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5"
                >
                  <Plus className="h-3.5 w-3.5" /> Añadir grupo
                </button>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setShowIlkForm(false)}
                    className="min-h-[38px] px-4 rounded-lg border border-slate-700 text-xs font-semibold text-slate-300"
                  >
                    Cancelar
                  </button>
                  <button
                    type="submit"
                    className="min-h-[38px] px-4 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 text-xs font-extrabold"
                  >
                    {editingTreeId !== null ? 'Guardar cambios' : 'Guardar árbol'}
                  </button>
                </div>
              </div>
            </form>
          )}

          {!activeEval ? (
            <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400 space-y-1.5">
              <div>Sin árboles de enclavamientos configurados en este proyecto.</div>
              <div className="text-xs text-slate-500">
                Pulsa <b>Autogenerar permisivos del proyecto</b> para analizar automáticamente las setas NC, puertas, EDM y presostatos, o crea uno a medida con <b>Nuevo árbol</b>.
              </div>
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
                <InterlockNodeView
                  node={activeEval.root}
                  depth={0}
                  onRemoveNode={handleQuickRemoveCondition}
                />
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'asi_analyzer' && <AsiAnalyzerPanel />}

      {hwDetailKey && (() => {
        const detailRack =
          hwConfig?.racks.find((rack) => rack.name === hwDetailRackName && rack.modules.some((m) => m.module_key === hwDetailKey)) ??
          hwConfig?.racks.find((rack) => rack.modules.some((m) => m.module_key === hwDetailKey));
        const detailMod = detailRack?.modules.find((m) => m.module_key === hwDetailKey) ?? null;
        if (!detailMod || !detailRack) return null;
        return (
          <HardwareModuleModal
            module={detailMod}
            rackName={detailRack.name}
            checkedAt={hwConfig?.checked_at}
            onClose={() => setHwDetailKey(null)}
            onOpenSchematic={
              hasSchematics
                ? () => {
                    setHwDetailKey(null);
                    openSchematicViewer({ query: detailMod.label });
                  }
                : undefined
            }
          />
        );
      })()}
    </div>
  );
}

function InterlockNodeView({
  node,
  depth,
  onRemoveNode,
}: {
  node: InterlockEvalNode;
  depth: number;
  onRemoveNode?: (nodeId: string) => void;
}) {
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
          {node.plc_ref && (
            <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
              {node.plc_ref}
            </span>
          )}
          <span className="font-mono-ind text-[11px] opacity-80">
            ({node.tag} · {node.address})
          </span>
          <BusBadge busType={node.bus_type} node={node.bus_node_address} />
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="font-mono-ind">
            {String(node.actual_value)} / esp. {String(node.expected_value)}
          </span>
          {onRemoveNode && (
            <button
              type="button"
              onClick={() => onRemoveNode(node.id)}
              title="Quitar esta condición del árbol"
              className="p-1 rounded hover:bg-rose-500/20 text-slate-400 hover:text-rose-400 transition"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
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
          <InterlockNodeView
            key={ch.id}
            node={ch}
            depth={depth + 1}
            onRemoveNode={onRemoveNode}
          />
        ))}
      </div>
    </div>
  );
}
