import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowDownWideNarrow,
  ArrowUpNarrowWide,
  Cable,
  Camera,
  Check,
  CheckCircle2,
  FastForward,
  FileText,
  Gauge,
  Hand,
  Layers,
  LayoutGrid,
  List,
  Power,
  Radar,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  X,
  Zap,
} from 'lucide-react';
import { api } from '../api/client';
import { useI18n } from '../i18n';
import { ExpectedSignalPicker } from '../components/common/ExpectedSignalPicker';
import { SearchableSelect } from '../components/common/SearchableSelect';
import { BusBadge, NormalStateBadge, SafetyBadge, StatusBadge } from '../components/common/StatusBadge';
import { PhotoEvidenceModal } from '../components/common/PhotoEvidenceModal';
import { useShowSimulatorControls } from '../utils/simulatorAccess';
import { useLiveStore, useProjectStore, useUiStore } from '../store/stores';
import type { BusType, ChatteringReport, CheckStatus, NCRestReport, Signal } from '../types';
import { sound } from '../utils/sound';

type SubTab = 'DI' | 'DO' | 'ANALOG' | 'NC_CHATTER';
type SortField = 'plc_ref' | 'address' | 'tag' | 'status';
type SortDir = 'asc' | 'desc';
type IOCheckPrefs = {
  subTab: SubTab;
  busFilter: 'ALL' | BusType;
  safetyFilter: 'ALL' | 'STANDARD' | 'SAFETY';
  statusFilter: 'ALL' | CheckStatus;
  sortBy: SortField;
  sortDir: SortDir;
  search: string;
  groupByZone: boolean;
  autoNext: boolean;
  doMode: 'pulse' | 'hold';
  doView: 'list' | 'cards';
  compactMode: boolean;
};
const IO_PREFS_DEFAULT: IOCheckPrefs = {
  subTab: 'DI',
  busFilter: 'ALL',
  safetyFilter: 'ALL',
  statusFilter: 'ALL',
  sortBy: 'plc_ref',
  sortDir: 'asc',
  search: '',
  groupByZone: false,
  autoNext: true,
  doMode: 'pulse',
  doView: 'list',
  compactMode: false,
};
const IO_PREFS_STORAGE_KEY = 'signalcopilot.iocheck.prefs.v1';

function OperatorKeyboardShortcuts({
  signals,
  activeId,
  onActive,
  onCheck,
  onEnter,
}: {
  signals: Signal[];
  activeId: number | null;
  onActive: (id: number | null) => void;
  onCheck: (sig: Signal, status: 'OK' | 'NOK') => void;
  onEnter: (sig: Signal) => void;
}) {
  const latest = useRef({ signals, activeId, onActive, onCheck, onEnter });
  latest.current = { signals, activeId, onActive, onCheck, onEnter };

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return;
      }
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const key = event.key.toLowerCase();
      if (!['j', 'k', 'arrowdown', 'arrowup', 'o', 'n', 'enter', 'escape'].includes(key)) return;

      const state = latest.current;
      const list = state.signals;
      if (!list.length) return;
      let index = list.findIndex((sig) => sig.id === state.activeId);

      if (key === 'escape') {
        state.onActive(null);
        return;
      }
      if (key === 'j' || key === 'arrowdown') {
        event.preventDefault();
        index = index < 0 ? 0 : Math.min(list.length - 1, index + 1);
        state.onActive(list[index].id);
        return;
      }
      if (key === 'k' || key === 'arrowup') {
        event.preventDefault();
        index = index < 0 ? list.length - 1 : Math.max(0, index - 1);
        state.onActive(list[index].id);
        return;
      }
      if (key === 'o' || key === 'n') {
        if (index < 0 || event.repeat) return;
        event.preventDefault();
        state.onCheck(list[index], key === 'o' ? 'OK' : 'NOK');
        return;
      }
      if (key === 'enter') {
        if (target instanceof HTMLElement && target.closest('button, a, label')) return;
        if (index < 0) {
          index = 0;
          state.onActive(list[index].id);
          return;
        }
        state.onEnter(list[index]);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  return null;
}

const STATUS_RANK: Record<CheckStatus, number> = {
  PENDING: 0,
  NOK: 1,
  CROSSED: 2,
  OK: 3,
};

function PlcRefBadge({
  plcRef,
  active,
  large = false,
}: {
  plcRef: string;
  active?: boolean | null;
  large?: boolean;
}) {
  const hasState = active !== null && active !== undefined;
  const expectsIoState = /^PLC\.(IN|OUT)\[/i.test(plcRef);
  const unavailable = !hasState && expectsIoState;
  const tone = unavailable
    ? 'border-amber-500/40 bg-amber-500/10 text-amber-300'
    : !hasState
      ? 'border-violet-500/40 bg-violet-500/15 text-violet-300'
      : active
        ? 'border-emerald-400/60 bg-emerald-500/20 text-emerald-300'
        : 'border-slate-600 bg-slate-800 text-slate-400';
  return (
    <span
      title={
        hasState
          ? `${plcRef}: ${active ? 'ON' : 'OFF'} en el PLC`
          : unavailable
            ? `${plcRef}: estado PLC no disponible (requiere el servidor OPC UA del PLC en :4840 o driver OPC UA)`
            : `${plcRef} (estado PLC no disponible)`
      }
      className={`inline-flex items-center gap-1 rounded${large ? '-lg px-2.5' : ' px-1.5'} border py-0.5 font-mono-ind ${
        large ? 'text-base' : 'text-[10px]'
      } font-extrabold ${tone}`}
    >
      {plcRef}
      {hasState && (
        <>
          <span
            className={`inline-block rounded-full ${large ? 'h-2 w-2' : 'h-1.5 w-1.5'} ${
              active ? 'bg-emerald-400' : 'bg-slate-500'
            }`}
          />
          <span>{active ? 'ON' : 'OFF'}</span>
        </>
      )}
      {unavailable && (
        <>
          <span className={`inline-block rounded-full bg-amber-400/70 ${large ? 'h-2 w-2' : 'h-1.5 w-1.5'}`} />
          <span>—</span>
        </>
      )}
    </span>
  );
}

function extractPlcRefIndex(plcRef?: string): number | null {
  if (!plcRef) return null;
  const m = plcRef.match(/\[(\d+)\]/);
  return m ? Number(m[1]) : null;
}

function parseAddressKey(addr: string): [string, number, number, string] {
  const clean = (addr || '').trim().toUpperCase();
  const m = clean.match(/^%?([A-Z]+)(\d+)(?:\.(\d+))?/);
  if (!m) return ['ZZZ', Number.MAX_SAFE_INTEGER, Number.MAX_SAFE_INTEGER, clean];
  return [m[1], Number(m[2]), m[3] !== undefined ? Number(m[3]) : -1, clean];
}

function compareByAddress(a: Signal, b: Signal): number {
  const [areaA, byteA, bitA, rawA] = parseAddressKey(a.address);
  const [areaB, byteB, bitB, rawB] = parseAddressKey(b.address);
  if (areaA !== areaB) return areaA.localeCompare(areaB);
  if (byteA !== byteB) return byteA - byteB;
  if (bitA !== bitB) return bitA - bitB;
  return rawA.localeCompare(rawB, undefined, { numeric: true, sensitivity: 'base' });
}

function compareByPlcRef(a: Signal, b: Signal): number {
  const idxA = extractPlcRefIndex(a.plc_ref);
  const idxB = extractPlcRefIndex(b.plc_ref);
  if (idxA !== null && idxB !== null) {
    if (idxA !== idxB) return idxA - idxB;
    return compareByAddress(a, b);
  }
  if (idxA !== null) return -1;
  if (idxB !== null) return 1;
  return compareByAddress(a, b);
}

function sortSignals(list: Signal[], sortBy: SortField, sortDir: SortDir): Signal[] {
  const factor = sortDir === 'asc' ? 1 : -1;
  return [...list].sort((a, b) => {
    let cmp = 0;
    if (sortBy === 'plc_ref') {
      const idxA = extractPlcRefIndex(a.plc_ref);
      const idxB = extractPlcRefIndex(b.plc_ref);
      // Always keep entries without a PLC.IN/OUT[X] reference after numbered ones
      if (idxA === null && idxB !== null) return 1;
      if (idxA !== null && idxB === null) return -1;
      cmp = compareByPlcRef(a, b);
    } else if (sortBy === 'address') {
      cmp = compareByAddress(a, b);
    } else if (sortBy === 'tag') {
      cmp = a.tag.localeCompare(b.tag, undefined, { numeric: true, sensitivity: 'base' });
    } else if (sortBy === 'status') {
      cmp = (STATUS_RANK[a.check_status] ?? 9) - (STATUS_RANK[b.check_status] ?? 9);
      if (cmp === 0) cmp = compareByPlcRef(a, b);
    }
    return cmp * factor;
  });
}

export function IOCheckPage({ sendWs }: { sendWs: (payload: Record<string, unknown>) => boolean }) {
  const { t } = useI18n();
  const { activeProjectId, signals, schematics, upsertLocalSignal } = useProjectStore();
  const hasSchematics = schematics.length > 0;
  const readings = useLiveStore((state) => state.readings);
  const lastEdge = useLiveStore((state) => state.lastEdge);
  const clearLastEdge = useLiveStore((state) => state.clearLastEdge);
  const analogHistory = useLiveStore((state) => state.analogHistory);
  const leases = useLiveStore((state) => state.leases);
  const peers = useLiveStore((state) => state.peers);
  const clientId = useLiveStore((state) => state.clientId);
  const driverType = useLiveStore((state) => state.driverType);
  const connectionMode = useLiveStore((state) => state.connectionMode);
  const { expectedDiId, setExpectedDiId, showToast, setMockDrawerOpen, openSchematicViewer, technicianName } = useUiStore();
  const showSimulatorControls = useShowSimulatorControls();

  const selectExpectedDi = (id: number | null) => {
    setExpectedDiId(id);
    clearLastEdge();
  };

  const [subTab, setSubTab] = useState<SubTab>('DI');
  const [busFilter, setBusFilter] = useState<'ALL' | BusType>('ALL');
  const [safetyFilter, setSafetyFilter] = useState<'ALL' | 'STANDARD' | 'SAFETY'>('ALL');
  const [statusFilter, setStatusFilter] = useState<'ALL' | CheckStatus>('ALL');
  const [sortBy, setSortBy] = useState<SortField>('plc_ref');
  const [sortDir, setSortDir] = useState<SortDir>('asc');
  const [search, setSearch] = useState('');
  const deferredSearch = useDeferredValue(search);
  const [noteDraft, setNoteDraft] = useState('');
  const [doMode, setDoMode] = useState<'pulse' | 'hold'>('pulse');
  const [doView, setDoView] = useState<'list' | 'cards'>('list');
  const [isDesktop, setIsDesktop] = useState(() =>
    typeof window === 'undefined' ? true : window.matchMedia('(min-width: 768px)').matches,
  );
  const [pulseSec, setPulseSec] = useState(2.0);
  const [confirmDo, setConfirmDo] = useState(false);
  const [selectedAnalogId, setSelectedAnalogId] = useState<number | null>(null);
  const [photoPreviewId, setPhotoPreviewId] = useState<number | null>(null);
  const [autoNext, setAutoNext] = useState(true);
  const [groupByZone, setGroupByZone] = useState(false);
  const [compactMode, setCompactMode] = useState(false);
  const [activeRowId, setActiveRowId] = useState<number | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());
  const [prefsProjectId, setPrefsProjectId] = useState<number | null>(null);
  const [topBarHeight, setTopBarHeight] = useState(64);
  const [ncReport, setNcReport] = useState<NCRestReport | null>(null);
  const [chatterReport, setChatterReport] = useState<ChatteringReport | null>(null);
  const [diagLoading, setDiagLoading] = useState(false);
  const holdIntervalRef = useRef<number | null>(null);
  const activeHoldSigRef = useRef<number | null>(null);

  useEffect(() => {
    const header = document.querySelector('header');
    if (!header) return;
    const update = () => setTopBarHeight(header.getBoundingClientRect().height);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(header);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!activeProjectId) {
      setPrefsProjectId(null);
      return;
    }
    let prefs: IOCheckPrefs = { ...IO_PREFS_DEFAULT };
    try {
      const raw = localStorage.getItem(`${IO_PREFS_STORAGE_KEY}.${activeProjectId}`);
      if (raw) prefs = { ...IO_PREFS_DEFAULT, ...(JSON.parse(raw) as Partial<IOCheckPrefs>) };
    } catch {
      // Prefer defaults if storage is unavailable or malformed.
    }
    setSubTab(prefs.subTab);
    setBusFilter(prefs.busFilter);
    setSafetyFilter(prefs.safetyFilter);
    setStatusFilter(prefs.statusFilter);
    setSortBy(prefs.sortBy);
    setSortDir(prefs.sortDir);
    setSearch(prefs.search);
    setGroupByZone(prefs.groupByZone);
    setAutoNext(prefs.autoNext);
    setDoMode(prefs.doMode);
    setDoView(prefs.doView);
    setCompactMode(prefs.compactMode);
    setSelectedIds(new Set());
    setActiveRowId(null);
    setPrefsProjectId(activeProjectId);
  }, [activeProjectId]);

  useEffect(() => {
    if (!activeProjectId || prefsProjectId !== activeProjectId) return;
    const prefs: IOCheckPrefs = {
      subTab,
      busFilter,
      safetyFilter,
      statusFilter,
      sortBy,
      sortDir,
      search,
      groupByZone,
      autoNext,
      doMode,
      doView,
      compactMode,
    };
    try {
      localStorage.setItem(`${IO_PREFS_STORAGE_KEY}.${activeProjectId}`, JSON.stringify(prefs));
    } catch {
      // Storage can be unavailable in private browsing; the UI still works.
    }
  }, [
    activeProjectId,
    prefsProjectId,
    subTab,
    busFilter,
    safetyFilter,
    statusFilter,
    sortBy,
    sortDir,
    search,
    groupByZone,
    autoNext,
    doMode,
    doView,
    compactMode,
  ]);

  useEffect(() => {
    setSelectedIds(new Set());
    setActiveRowId(null);
  }, [subTab]);

  const diSignals = useMemo(() => signals.filter((s) => s.io_type === 'DI'), [signals]);
  const doSignals = useMemo(() => signals.filter((s) => s.io_type === 'DO'), [signals]);
  const analogSignals = useMemo(
    () => signals.filter((s) => s.io_type === 'AI' || s.io_type === 'AO'),
    [signals],
  );
  const sortedDiForPicker = useMemo(() => sortSignals(diSignals, sortBy, sortDir), [diSignals, sortBy, sortDir]);
  const signalByTag = useMemo(() => new Map(signals.map((s) => [s.tag, s])), [signals]);

  const statusCounts = useMemo(() => {
    const base = (subTab === 'DI' ? diSignals : subTab === 'DO' ? doSignals : analogSignals).filter((s) => {
      if (busFilter !== 'ALL' && s.bus_type !== busFilter) return false;
      if (safetyFilter === 'SAFETY' && !s.is_safety) return false;
      if (safetyFilter === 'STANDARD' && s.is_safety) return false;
      return true;
    });
    return {
      ALL: base.length,
      PENDING: base.filter((s) => s.check_status === 'PENDING').length,
      OK: base.filter((s) => s.check_status === 'OK').length,
      NOK: base.filter((s) => s.check_status === 'NOK').length,
      CROSSED: base.filter((s) => s.check_status === 'CROSSED').length,
    };
  }, [subTab, diSignals, doSignals, analogSignals, busFilter, safetyFilter]);

  useEffect(() => {
    if (!selectedAnalogId && analogSignals.length > 0) {
      setSelectedAnalogId(analogSignals[0].id);
    } else if (selectedAnalogId && !analogSignals.some((s) => s.id === selectedAnalogId)) {
      setSelectedAnalogId(analogSignals[0]?.id ?? null);
    }
  }, [analogSignals, selectedAnalogId]);

  useEffect(() => {
    return () => {
      if (holdIntervalRef.current) window.clearInterval(holdIntervalRef.current);
    };
  }, []);

  useEffect(() => {
    const media = window.matchMedia('(min-width: 768px)');
    const onChange = (event: MediaQueryListEvent) => setIsDesktop(event.matches);
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  }, []);

  const loadNcChatter = async (pid: number) => {
    setDiagLoading(true);
    try {
      const [nc, ch] = await Promise.all([api.getNCRest(pid), api.getChattering(pid)]);
      setNcReport(nc);
      setChatterReport(ch);
    } catch {
      // ignore transient errors during polling
    } finally {
      setDiagLoading(false);
    }
  };

  useEffect(() => {
    if (!activeProjectId || subTab !== 'NC_CHATTER') return;
    loadNcChatter(activeProjectId);
    const id = window.setInterval(() => loadNcChatter(activeProjectId), 1500);
    return () => window.clearInterval(id);
  }, [activeProjectId, subTab]);

  const confirmChatteringAlert = async (alertId: number) => {
    if (!activeProjectId) return;
    try {
      await api.confirmChatteringAlert(activeProjectId, alertId);
      await loadNcChatter(activeProjectId);
      showToast('Rebote confirmado y eliminado', 'ok');
    } catch (e) {
      showToast(`Error confirmando rebote: ${(e as Error).message}`, 'error');
    }
  };

  if (!activeProjectId) {
    return (
      <div className="mx-auto max-w-3xl p-8 text-center text-slate-400">
        {t('iocheck.selectProject')}
      </div>
    );
  }

  const plcStateFor = (sig: Signal): boolean | null => {
    const reading = readings[sig.id];
    if (!reading) return null;
    if (reading.plc_bool_value !== undefined && reading.plc_bool_value !== null) {
      return reading.plc_bool_value;
    }
    // In OPC UA mode the main reading already is PLC.IN[x].ON / PLC.OUT[x].
    if (driverType === 'opcua' && (sig.io_type === 'DI' || sig.io_type === 'DO')) {
      return reading.bool_value;
    }
    return null;
  };

  const filterList = (list: Signal[]) => {
    const q = deferredSearch.trim().toLowerCase();
    const filtered = list.filter((s) => {
      if (busFilter !== 'ALL' && s.bus_type !== busFilter) return false;
      if (safetyFilter === 'SAFETY' && !s.is_safety) return false;
      if (safetyFilter === 'STANDARD' && s.is_safety) return false;
      if (statusFilter !== 'ALL' && s.check_status !== statusFilter) return false;
      if (!q) return true;
      return (
        s.tag.toLowerCase().includes(q) ||
        (s.plc_ref || '').toLowerCase().includes(q) ||
        s.address.toLowerCase().includes(q) ||
        s.description.toLowerCase().includes(q) ||
        s.cabinet.toLowerCase().includes(q) ||
        s.wire_number.toLowerCase().includes(q) ||
        s.bus_node_address.toLowerCase().includes(q) ||
        s.device_model.toLowerCase().includes(q)
      );
    });
    return sortSignals(filtered, sortBy, sortDir);
  };

  const visibleRowsForOperator =
    subTab === 'DI' ? filterList(diSignals) : subTab === 'DO' ? filterList(doSignals) : [];

  const handleCheck = async (
    sig: Signal,
    requestedStatus: CheckStatus,
    extra?: { notes?: string; crossedWithTag?: string | null; alsoMarkOtherId?: number | null },
  ) => {
    let status: CheckStatus = requestedStatus;

    if (requestedStatus !== 'PENDING') {
      if (sig.check_status === requestedStatus) {
        // Pulsar de nuevo la marca activa la deshace: vuelve a PENDIENTE tras confirmar.
        const label = requestedStatus === 'OK' ? 'OK' : requestedStatus === 'NOK' ? 'NOK' : 'CRUCE';
        const confirmed = window.confirm(
          `¿Seguro que quieres cambiar ${sig.tag} de ${label} a PENDIENTE?`,
        );
        if (!confirmed) return;
        status = 'PENDING';
      } else if (sig.check_status !== 'PENDING') {
        // Cambiar una señal ya marcada a otra marca distinta también pide confirmación.
        const confirmed = window.confirm(
          `¿Seguro que quieres cambiar ${sig.tag} de ${sig.check_status} a ${requestedStatus}?`,
        );
        if (!confirmed) return;
      }
    }

    const keepCross = status === 'CROSSED';

    try {
      const updated = await api.checkSignal(sig.id, {
        check_status: status,
        notes: extra?.notes ?? (noteDraft.trim() || undefined),
        crossed_with_tag: keepCross ? extra?.crossedWithTag : undefined,
        checked_by: status === 'PENDING' ? undefined : technicianName || undefined,
        also_mark_other_id: keepCross ? extra?.alsoMarkOtherId : undefined,
      });
      upsertLocalSignal(updated);
      if (keepCross && extra?.alsoMarkOtherId && activeProjectId) {
        const refreshed = await api.listSignals(activeProjectId);
        const other = refreshed.find((x) => x.id === extra.alsoMarkOtherId);
        if (other) upsertLocalSignal(other);
      }
      if (status === 'OK') sound.playOkChime();
      if (status === 'CROSSED') sound.playCrossWireAlert();
      setNoteDraft('');
      showToast(`${sig.tag} → ${status}`, status === 'OK' ? 'ok' : status === 'PENDING' ? 'info' : 'warn');

      // Guided mode: advance expected DI automatically after marking OK
      if (autoNext && status === 'OK' && sig.io_type === 'DI') {
        const currentList = filterList(diSignals);
        const curIdx = currentList.findIndex((x) => x.id === sig.id);
        const nextPending =
          currentList.slice(curIdx + 1).find((x) => x.id !== sig.id && x.check_status === 'PENDING') ??
          currentList.find((x) => x.id !== sig.id && x.check_status === 'PENDING') ??
          null;
        if (nextPending) {
          selectExpectedDi(nextPending.id);
          showToast(`Siguiente: ${nextPending.tag} (${nextPending.address})`, 'info');
        }
      }
    } catch (e) {
      showToast(`Error: ${(e as Error).message}`, 'error');
    }
  };

  const focusRow = (id: number | null) => {
    setActiveRowId(id);
    if (id !== null) {
      window.requestAnimationFrame(() => {
        document.querySelector(`[data-signal-row="${id}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      });
    }
  };

  const toggleRowSelection = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const selectVisibleRows = () => {
    if (!visibleRowsForOperator.length) {
      showToast('No hay señales visibles para seleccionar', 'info');
      return;
    }
    setSelectedIds(new Set(visibleRowsForOperator.map((sig) => sig.id)));
  };

  const goToNextPending = () => {
    if (!visibleRowsForOperator.length) {
      showToast('No hay señales visibles', 'info');
      return;
    }
    let start = -1;
    if (activeRowId !== null) start = visibleRowsForOperator.findIndex((sig) => sig.id === activeRowId);
    else if (subTab === 'DI' && expectedDiId !== null) {
      start = visibleRowsForOperator.findIndex((sig) => sig.id === expectedDiId);
    }
    const ordered =
      start >= 0
        ? [...visibleRowsForOperator.slice(start + 1), ...visibleRowsForOperator.slice(0, start + 1)]
        : visibleRowsForOperator;
    const next = ordered.find((sig) => sig.check_status === 'PENDING');
    if (!next) {
      showToast('No hay señales pendientes en la vista actual', 'info');
      return;
    }
    focusRow(next.id);
    if (subTab === 'DI') selectExpectedDi(next.id);
    showToast(`Siguiente pendiente: ${next.tag} (${next.address})`, 'info');
  };

  const handleBulkCheck = async (status: 'OK' | 'NOK' | 'PENDING') => {
    const targets = signals.filter(
      (sig) =>
        selectedIds.has(sig.id) &&
        (sig.io_type === 'DI' || sig.io_type === 'DO') &&
        sig.check_status !== status,
    );
    if (!targets.length) {
      showToast('No hay señales seleccionadas que cambiar', 'info');
      return;
    }
    try {
      const updatedSignals: Signal[] = [];
      for (const sig of targets) {
        const updated = await api.checkSignal(sig.id, {
          check_status: status,
          checked_by: status === 'PENDING' ? undefined : technicianName || undefined,
        });
        updatedSignals.push(updated);
      }
      updatedSignals.forEach((updated) => upsertLocalSignal(updated));
      showToast(
        `${updatedSignals.length} señales → ${status}`,
        status === 'OK' ? 'ok' : status === 'PENDING' ? 'info' : 'warn',
      );
      setSelectedIds(new Set());
    } catch (e) {
      showToast(`Error en acción masiva: ${(e as Error).message}`, 'error');
    }
  };

  const handlePhotoUpload = async (sig: Signal, file: File) => {
    try {
      const updated = await api.uploadSignalPhoto(sig.id, file);
      upsertLocalSignal(updated);
      showToast(`Foto guardada en ${sig.tag}`, 'ok');
    } catch (e) {
      showToast(`Error subiendo foto: ${(e as Error).message}`, 'error');
    }
  };

  // --- Signal Hunter computed state ---
  const huntedSig = lastEdge ? diSignals.find((s) => s.id === lastEdge.signal_id) ?? null : null;
  const expectedSig = expectedDiId ? diSignals.find((s) => s.id === expectedDiId) ?? null : null;
  const crossWireDetected =
    Boolean(expectedSig && huntedSig && expectedSig.id !== huntedSig.id && lastEdge?.edge === 'RISING');

  // --- Safe DO control ---
  const startHold = (sig: Signal) => {
    if (confirmDo && !window.confirm(`¿Activar salida ${sig.tag} (${sig.address}) mientras mantienes pulsado?`)) {
      return;
    }
    if (activeHoldSigRef.current === sig.id) return;
    activeHoldSigRef.current = sig.id;
    const sendRenew = () => {
      const sent = sendWs({ type: 'do_hold', signal_id: sig.id });
      if (!sent && activeProjectId) {
        api.doHold(activeProjectId, sig.id, clientId || 'rest').catch(() => undefined);
      }
    };
    sendRenew();
    if (holdIntervalRef.current) window.clearInterval(holdIntervalRef.current);
    holdIntervalRef.current = window.setInterval(sendRenew, 200);
  };

  const stopHold = (sigId?: number) => {
    const target = sigId ?? activeHoldSigRef.current;
    if (holdIntervalRef.current) {
      window.clearInterval(holdIntervalRef.current);
      holdIntervalRef.current = null;
    }
    if (!target) return;
    activeHoldSigRef.current = null;
    const sent = sendWs({ type: 'do_release', signal_id: target });
    if (!sent && activeProjectId) {
      api.doRelease(activeProjectId, target).catch(() => undefined);
    }
  };

  const handleDoPulse = async (sig: Signal) => {
    if (confirmDo && !window.confirm(`¿Emitir pulso de ${pulseSec}s en ${sig.tag} (${sig.address})?`)) {
      return;
    }
    try {
      await api.doPulse(activeProjectId, sig.id, pulseSec);
      showToast(`Pulso ${pulseSec}s → ${sig.tag}`, 'info');
    } catch (e) {
      showToast(`Error DO: ${(e as Error).message}`, 'error');
    }
  };

  const renderDoRow = (sig: Signal) => {
    const live = readings[sig.id]?.bool_value ?? false;
    const lease = leases.find((l) => l.signal_id === sig.id);
    const pctRemain =
      lease && lease.duration_ms > 0
        ? Math.max(0, Math.min(100, (lease.remaining_ms / lease.duration_ms) * 100))
        : 0;
    return (
      <div
        key={sig.id}
        data-signal-row={sig.id}
        className={`flex flex-col md:flex-row md:flex-wrap md:items-center gap-2 md:gap-3 px-3 sm:px-4 ${
          compactMode ? 'py-1.5' : 'py-3'
        } transition [content-visibility:auto] ${
          compactMode ? '[contain-intrinsic-size:52px]' : '[contain-intrinsic-size:76px]'
        } ${activeRowId === sig.id ? 'ring-1 ring-inset ring-sky-400/70' : ''} ${
          live ? 'bg-orange-500/10' : 'hover:bg-slate-800/40'
        }`}
      >
        <div className="flex min-w-0 w-full md:flex-1 md:min-w-[200px] items-start gap-3">
          <input
            type="checkbox"
            checked={selectedIds.has(sig.id)}
            onChange={() => toggleRowSelection(sig.id)}
            onClick={(event) => event.stopPropagation()}
            aria-label={`Seleccionar ${sig.tag}`}
            className="mt-1 h-4 w-4 shrink-0 rounded border-slate-600 bg-slate-950 accent-sky-500"
          />
          <div
            title={`Salida física ${sig.address}: ${live ? 'ON' : 'OFF'}`}
            className={`mt-0.5 h-4 w-4 shrink-0 rounded-full border ${
              live
                ? 'border-orange-300 bg-orange-400 shadow-[0_0_10px_#fb923c]'
                : 'border-slate-600 bg-slate-800'
            }`}
          />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
              <span className="text-sm font-bold text-slate-100">{sig.tag}</span>
              {sig.plc_ref && (
                <span className="inline-flex">
                  <PlcRefBadge plcRef={sig.plc_ref} active={plcStateFor(sig)} />
                </span>
              )}
              <span className="font-mono-ind text-xs text-orange-300">{sig.address}</span>
              {sig.is_safety && (
                <span className="inline-flex">
                  <SafetyBadge ioType={sig.io_type} />
                </span>
              )}
              <span className="inline-flex">
                <BusBadge busType={sig.bus_type} node={sig.bus_node_address} />
              </span>
              <span className="sm:hidden">
                <StatusBadge status={sig.check_status} />
              </span>
            </div>
            <div className="text-xs text-slate-400 flex flex-wrap items-center gap-x-2">
              <span>
                {sig.description || 'Sin descripción'} · {[sig.cabinet, sig.module, sig.channel].filter(Boolean).join('/')}
                {sig.wire_number ? ` · Hilo ${sig.wire_number}` : ''}
              </span>
            </div>
            {lease && (
              <div className="mt-2 max-w-[360px] space-y-1">
                <div className="flex justify-between text-[10px] font-mono-ind text-orange-300">
                  <span>{lease.mode === 'hold' ? 'DEADMAN ACTIVO' : 'PULSO ACTIVO'}</span>
                  <span>{(lease.remaining_ms / 1000).toFixed(1)} s</span>
                </div>
                <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                  <div className="h-full bg-orange-400 transition-all duration-100" style={{ width: `${pctRemain}%` }} />
                </div>
              </div>
            )}
          </div>
        </div>
        <span className="hidden sm:inline-flex w-[72px] justify-center">
          <StatusBadge status={sig.check_status} />
        </span>
        <div className="flex w-full md:w-[332px] md:flex-none md:justify-end items-center gap-1.5">
          {sig.is_safety ? (
            <div className="min-h-[40px] flex-1 md:flex-none md:w-[132px] flex items-center justify-center gap-1.5 rounded-lg border border-amber-400/70 bg-amber-500/15 px-2 text-center text-[10px] font-extrabold text-amber-200">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
              F-DO bloqueado
            </div>
          ) : doMode === 'pulse' ? (
            <button
              type="button"
              onClick={() => void handleDoPulse(sig)}
              className={`min-h-[40px] flex-1 md:flex-none md:w-[132px] min-w-[108px] rounded-lg border px-3 text-xs font-extrabold flex items-center justify-center gap-1.5 transition active:scale-95 ${
                live
                  ? 'bg-orange-500 text-slate-950 border-orange-400'
                  : 'bg-orange-600/25 hover:bg-orange-600/40 border-orange-500/50 text-orange-200'
              }`}
              title={live ? 'Salida activada; el pulso se apagará automáticamente' : `Emitir pulso de ${pulseSec} s`}
            >
              <Power className="h-3.5 w-3.5" />
              {live ? 'ACTIVADA' : `Pulso ${pulseSec}s`}
            </button>
          ) : (
            <button
              type="button"
              onPointerDown={() => startHold(sig)}
              onPointerUp={() => stopHold(sig.id)}
              onPointerLeave={() => stopHold(sig.id)}
              onPointerCancel={() => stopHold(sig.id)}
              className={`min-h-[40px] flex-1 md:flex-none md:w-[132px] min-w-[108px] select-none rounded-lg border px-3 text-xs font-extrabold flex items-center justify-center gap-1.5 transition ${
                live
                  ? 'bg-orange-500 text-slate-950 border-orange-400 shadow-inner'
                  : 'bg-slate-800 hover:bg-slate-700 border-dashed border-orange-500/60 text-orange-200'
              }`}
              title="Mantén pulsado para activar la salida (deadman); suelta para apagar"
            >
              <Hand className="h-3.5 w-3.5" />
              {live ? 'Suelta' : 'Mantener'}
            </button>
          )}
          <button
            type="button"
            onClick={() => void handleCheck(sig, 'OK')}
            title={sig.check_status === 'OK' ? 'Volver a PENDIENTE' : 'Marcar OK'}
            className={`min-h-[40px] min-w-[46px] px-2 rounded-lg border text-xs font-bold ${
              sig.check_status === 'OK'
                ? 'bg-emerald-600 text-white border-emerald-400 ring-2 ring-emerald-400/40'
                : 'bg-emerald-600/20 hover:bg-emerald-600 border-emerald-500/40 text-emerald-300 hover:text-white'
            }`}
          >
            OK
          </button>
          <button
            type="button"
            onClick={() => void handleCheck(sig, 'NOK')}
            title={sig.check_status === 'NOK' ? 'Volver a PENDIENTE' : 'Marcar NOK'}
            className={`min-h-[40px] min-w-[46px] px-2 rounded-lg border text-xs font-bold ${
              sig.check_status === 'NOK'
                ? 'bg-rose-600 text-white border-rose-400 ring-2 ring-rose-400/40'
                : 'bg-rose-600/20 hover:bg-rose-600 border-rose-500/40 text-rose-300 hover:text-white'
            }`}
          >
            NOK
          </button>
          {hasSchematics ? (
            <button
              type="button"
              onClick={() =>
                openSchematicViewer({
                  query: sig.tag,
                  wireNumber: sig.wire_number,
                  busType: sig.bus_type,
                  busNode: sig.bus_node_address,
                })
              }
              className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-lg border border-amber-500/35 bg-amber-500/10 hover:bg-amber-500/25 text-amber-300"
              title="Ver en esquema PDF"
            >
              <FileText className="h-4 w-4" />
            </button>
          ) : (
            <span className="hidden md:inline-block h-10 w-10" aria-hidden="true" />
          )}
          {sig.photo_path ? (
            <button
              type="button"
              onClick={() => setPhotoPreviewId(sig.id)}
              title="Ver evidencia fotográfica"
              aria-label={`Ver evidencia fotográfica de ${sig.tag}`}
              className="relative min-h-[40px] min-w-[40px] overflow-hidden rounded-lg border border-emerald-500/50 bg-slate-950"
            >
              <img
                src={sig.photo_path}
                alt={`Evidencia de ${sig.tag}`}
                className="h-10 w-10 object-cover"
              />
              <span className="absolute right-0.5 top-0.5 h-2 w-2 rounded-full bg-emerald-400 ring-2 ring-slate-900" />
            </button>
          ) : (
            <span className="hidden md:inline-block h-10 w-10" aria-hidden="true" />
          )}
        </div>
      </div>
    );
  };

  const photoPreviewSignal = photoPreviewId ? signals.find((s) => s.id === photoPreviewId) ?? null : null;

  // --- Analog computed state ---
  const selectedAnalog = analogSignals.find((s) => s.id === selectedAnalogId) ?? null;
  const selectedReading = selectedAnalog ? readings[selectedAnalog.id] : undefined;
  const selectedHistory = selectedAnalog ? analogHistory[selectedAnalog.id] || [] : [];

  const handleCaptureLinearity = async (sig: Signal, point: 0 | 50 | 100) => {
    const engVal = selectedReading?.eng_value;
    if (engVal === undefined || engVal === null) {
      showToast('Sin lectura en vivo para capturar', 'warn');
      return;
    }
    try {
      const updated = await api.captureLinearity(sig.id, point, Number(engVal.toFixed(3)));
      upsertLocalSignal(updated);
      sound.playOkChime();
      showToast(`Capturado ${point}% (${engVal.toFixed(2)} ${sig.eng_unit}) en ${sig.tag}`, 'ok');
    } catch (e) {
      showToast(`Error: ${(e as Error).message}`, 'error');
    }
  };

  const handleWriteAO = async (sig: Signal, mode: 'percent' | 'eng', value: number) => {
    try {
      await api.aoWrite(activeProjectId, sig.id, mode, value);
    } catch (e) {
      showToast(`Error AO: ${(e as Error).message}`, 'error');
    }
  };

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-3 lg:py-5 space-y-4">
      <OperatorKeyboardShortcuts
        signals={visibleRowsForOperator}
        activeId={activeRowId}
        onActive={focusRow}
        onCheck={(sig, status) => void handleCheck(sig, status)}
        onEnter={(sig) => {
          if (subTab === 'DI') selectExpectedDi(sig.id);
        }}
      />
      {/* Sub-navigation + Search + Filters (2 aligned rows) */}
      <div
        className="md:sticky z-20 -mx-3 sm:-mx-5 lg:-mx-6 px-3 sm:px-5 lg:px-6 pt-2 pb-3 rounded-b-2xl border-b border-slate-800/80 bg-slate-950/95 backdrop-blur space-y-2.5"
        style={{ top: topBarHeight }}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex max-w-full overflow-x-auto rounded-xl border border-slate-800 bg-slate-900 p-1 gap-1">
            {[
              { id: 'DI' as SubTab, label: 'Signal Hunter (DI)', icon: Radar, count: diSignals.length },
              { id: 'DO' as SubTab, label: 'Salidas (DO)', icon: Power, count: doSignals.length },
              { id: 'ANALOG' as SubTab, label: 'Analógicas (AI/AO)', icon: Gauge, count: analogSignals.length },
              { id: 'NC_CHATTER' as SubTab, label: 'NC & Rebotes', icon: ShieldCheck, count: ncReport ? ncReport.fault_count : undefined },
            ].map((t) => {
              const Icon = t.icon;
              const active = subTab === t.id;
              return (
                <button
                  key={t.id}
                  onClick={() => setSubTab(t.id)}
                  className={`min-h-[44px] shrink-0 px-3 sm:px-4 rounded-lg flex items-center gap-2 text-xs sm:text-sm font-bold transition ${
                    active ? 'bg-amber-500 text-slate-950 shadow' : 'text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  <span className="hidden sm:inline">{t.label}</span>
                  <span className="sm:hidden">
                    {t.id === 'ANALOG' ? 'AI/AO' : t.id === 'NC_CHATTER' ? 'NC' : t.id}
                  </span>
                  {t.count !== undefined && (
                    <span
                      className={`rounded px-1.5 py-0.5 font-mono-ind text-[11px] ${
                        active
                          ? 'bg-black/20 text-slate-950'
                          : t.id === 'NC_CHATTER' && t.count > 0
                            ? 'bg-rose-600 text-white'
                            : 'bg-slate-800 text-slate-400'
                      }`}
                    >
                      {t.count}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          <div className="relative flex-1 min-w-[220px] sm:max-w-sm">
            <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar tag, PLC.IN[X], %I, ASi, IO-Link..."
              className="w-full h-[54px] rounded-xl border border-slate-800 bg-slate-900 pl-9 pr-3 text-sm text-slate-100 focus:border-amber-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-xl border border-slate-800 bg-slate-900 p-1 gap-0.5">
            {(
              [
                { id: 'ALL', label: 'Todos' },
                { id: 'HARDWIRED', label: 'Cable' },
                { id: 'ASI', label: 'ASi' },
                { id: 'IOLINK', label: 'IO-Link' },
                { id: 'CONVEYLINX', label: 'ConveyLinx' },
              ] as Array<{ id: 'ALL' | BusType; label: string }>
            ).map((bf) => (
              <button
                key={bf.id}
                onClick={() => setBusFilter(bf.id)}
                className={`min-h-[36px] px-2.5 rounded-lg text-[11px] font-bold transition ${
                  busFilter === bf.id
                    ? bf.id === 'ASI'
                      ? 'bg-yellow-400 text-slate-950'
                      : bf.id === 'IOLINK'
                        ? 'bg-cyan-400 text-slate-950'
                        : bf.id === 'CONVEYLINX'
                          ? 'bg-fuchsia-400 text-slate-950'
                          : 'bg-slate-700 text-white'
                    : 'text-slate-400 hover:text-slate-100'
                }`}
              >
                {bf.label}
              </button>
            ))}
          </div>
          <div className="flex rounded-xl border border-slate-800 bg-slate-900 p-1 gap-0.5">
            {(
              [
                { id: 'ALL', label: 'Todas' },
                { id: 'STANDARD', label: 'Estándar' },
                { id: 'SAFETY', label: 'Safety' },
              ] as Array<{ id: 'ALL' | 'STANDARD' | 'SAFETY'; label: string }>
            ).map((sf) => (
              <button
                key={sf.id}
                onClick={() => setSafetyFilter(sf.id)}
                className={`min-h-[36px] px-2.5 rounded-lg text-[11px] font-bold transition ${
                  safetyFilter === sf.id
                    ? sf.id === 'SAFETY'
                      ? 'bg-amber-400 text-slate-950'
                      : 'bg-slate-700 text-white'
                    : 'text-slate-400 hover:text-slate-100'
                }`}
              >
                {sf.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap rounded-xl border border-slate-800 bg-slate-900 p-1 gap-0.5">
            {(
              [
                { id: 'ALL' as const, label: 'Todos', activeCls: 'bg-slate-700 text-white' },
                { id: 'PENDING' as const, label: 'Pend.', activeCls: 'bg-sky-500 text-slate-950' },
                { id: 'OK' as const, label: 'OK', activeCls: 'bg-emerald-500 text-slate-950' },
                { id: 'NOK' as const, label: 'NOK', activeCls: 'bg-rose-500 text-white' },
                { id: 'CROSSED' as const, label: 'Cruces', activeCls: 'bg-amber-400 text-slate-950' },
              ]
            ).map((st) => {
              const active = statusFilter === st.id;
              return (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => setStatusFilter(st.id)}
                  className={`min-h-[36px] px-2.5 rounded-lg text-[11px] font-bold flex items-center gap-1 transition ${
                    active ? st.activeCls : 'text-slate-400 hover:text-slate-100'
                  }`}
                >
                  <span>{st.label}</span>
                  <span
                    className={`rounded px-1 py-0 font-mono-ind text-[10px] ${
                      active ? 'bg-black/20 text-current' : 'bg-slate-800 text-slate-400'
                    }`}
                  >
                    {statusCounts[st.id]}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-1.5 ml-auto">
            {(subTab === 'DI' || subTab === 'DO') && (
              <>
                <button
                  type="button"
                  onClick={goToNextPending}
                  title="Ir a la siguiente señal pendiente de la vista actual"
                  className="min-h-[38px] px-3 rounded-xl border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-xs font-bold text-sky-300 flex items-center gap-1.5"
                >
                  <FastForward className="h-3.5 w-3.5" />
                  Siguiente pendiente
                </button>
                <button
                  type="button"
                  onClick={selectVisibleRows}
                  title="Seleccionar todas las señales visibles para acciones masivas"
                  className="min-h-[38px] px-3 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Seleccionar visibles
                </button>
                <button
                  type="button"
                  onClick={() => setCompactMode((value) => !value)}
                  title="Alternar filas compactas"
                  aria-pressed={compactMode}
                  className={`min-h-[38px] px-3 rounded-xl border text-xs font-bold flex items-center gap-1.5 transition ${
                    compactMode
                      ? 'border-sky-400 bg-sky-500/20 text-sky-300'
                      : 'border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-200'
                  }`}
                >
                  <List className="h-3.5 w-3.5" />
                  Compacto
                </button>
              </>
            )}
            <span className="hidden xl:inline-flex items-center rounded-lg border border-slate-800 bg-slate-900/70 px-2 py-1 text-[10px] font-bold text-slate-400">
              J/K navegar · O OK · N NOK · Enter esperar
            </span>
            <SearchableSelect
              value={sortBy}
              onChange={(val) => setSortBy(val as SortField)}
              options={[
                { value: 'plc_ref', label: 'Orden: Ref. PLC (IN/OUT[X])' },
                { value: 'address', label: 'Orden: Dirección (%I / %Q)' },
                { value: 'tag', label: 'Orden: Tag (A–Z)' },
                { value: 'status', label: 'Orden: Estado (Pendientes)' },
              ]}
              searchPlaceholder="Ordenar por..."
              className="w-[225px]"
              buttonClassName="min-h-[38px] px-3 text-xs font-bold"
              menuWidthClass="min-w-[235px]"
              ariaLabel="Ordenar señales por"
            />
            <button
              type="button"
              onClick={() => setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))}
              title={sortDir === 'asc' ? 'Orden ascendente — clic para descendente' : 'Orden descendente — clic para ascendente'}
              className="min-h-[38px] px-3 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs font-bold text-slate-100 flex items-center gap-1.5 transition"
            >
              {sortDir === 'asc' ? (
                <>
                  <ArrowUpNarrowWide className="h-4 w-4 text-sky-400" />
                  <span>Asc</span>
                </>
              ) : (
                <>
                  <ArrowDownWideNarrow className="h-4 w-4 text-amber-400" />
                  <span>Desc</span>
                </>
              )}
            </button>
          </div>
        </div>

        {selectedIds.size > 0 && (
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-sky-500/40 bg-sky-500/10 px-3 py-2">
            <span className="text-xs font-extrabold text-sky-300">
              {selectedIds.size} seleccionada{selectedIds.size === 1 ? '' : 's'}
            </span>
            <button
              type="button"
              onClick={() => void handleBulkCheck('OK')}
              className="min-h-[34px] px-3 rounded-lg bg-emerald-600 text-white text-xs font-extrabold hover:bg-emerald-500"
            >
              Marcar OK
            </button>
            <button
              type="button"
              onClick={() => void handleBulkCheck('NOK')}
              className="min-h-[34px] px-3 rounded-lg bg-rose-600 text-white text-xs font-extrabold hover:bg-rose-500"
            >
              Marcar NOK
            </button>
            <button
              type="button"
              onClick={() => void handleBulkCheck('PENDING')}
              className="min-h-[34px] px-3 rounded-lg border border-slate-600 bg-slate-900 text-slate-200 text-xs font-bold hover:bg-slate-800"
            >
              Volver a pendiente
            </button>
            <button
              type="button"
              onClick={() => setSelectedIds(new Set())}
              className="min-h-[34px] px-3 rounded-lg border border-slate-700 bg-slate-950 text-slate-300 text-xs font-bold hover:bg-slate-800"
            >
              Limpiar selección
            </button>
          </div>
        )}
      </div>

      {/* ================== DI: SIGNAL HUNTER ================== */}
      {subTab === 'DI' && (
        <div className="space-y-4">
          {/* Expected target selector for cross-wire detection */}
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/80 p-3">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-sky-400">
              <Cable className="h-4 w-4" />
              Señal esperada (detector cruces):
            </div>
            <ExpectedSignalPicker
              signals={sortedDiForPicker}
              value={expectedDiId}
              onChange={selectExpectedDi}
            />
            <button
              type="button"
              onClick={() => setAutoNext((v) => !v)}
              title="Al marcar una DI como OK, selecciona automáticamente la siguiente pendiente"
              className={`min-h-[42px] px-3 rounded-lg border text-xs font-bold inline-flex items-center gap-1.5 transition ${
                autoNext
                  ? 'border-emerald-500/50 bg-emerald-500/20 text-emerald-300'
                  : 'border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-100'
              }`}
            >
              <FastForward className="h-3.5 w-3.5" />
              Auto-siguiente
            </button>
            <button
              type="button"
              onClick={() => setGroupByZone((v) => !v)}
              title="Agrupar entradas por armario / maestro / módulo con barra de progreso"
              className={`min-h-[42px] px-3 rounded-lg border text-xs font-bold inline-flex items-center gap-1.5 transition ${
                groupByZone
                  ? 'border-sky-400 bg-sky-500/20 text-sky-300'
                  : 'border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-100'
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              Agrupar por zona
            </button>
            {showSimulatorControls && (
              <button
                onClick={async () => {
                  if (driverType !== 'mock' || connectionMode === 'disconnected') {
                    try {
                      const res = await api.setConnectionMode(activeProjectId, 'simulator');
                      useLiveStore.getState().applyDriverStatus({
                        driver_type: res.driver_type,
                        plc_connected: res.plc_connected,
                        plc_error: res.plc_error,
                        can_simulate: res.can_simulate,
                        connection_mode: res.mode,
                      });
                      showToast(
                        'Simulador interno activado (tu configuración PLC se mantiene guardada)',
                        'info',
                      );
                    } catch (e) {
                      showToast(`Error activando simulador: ${(e as Error).message}`, 'error');
                    }
                  }
                  setMockDrawerOpen(true);
                }}
                className="min-h-[42px] px-3 rounded-lg border border-amber-500/40 bg-amber-500/10 text-amber-300 text-xs font-bold hover:bg-amber-500/20"
              >
                Abrir Simulador
              </button>
            )}
          </div>

          {/* Cross-wire Alert Banner */}
          {crossWireDetected && expectedSig && huntedSig && (
            <div className="rounded-2xl border-2 border-amber-400 bg-amber-950/50 p-4 flex flex-wrap items-center justify-between gap-3 animate-pulse">
              <div className="flex items-start gap-3">
                <AlertTriangle className="h-7 w-7 text-amber-400 shrink-0 mt-0.5" />
                <div>
                  <div className="text-base font-extrabold text-amber-200 uppercase tracking-wide">
                    ¡Posible cruce de cables detectado!
                  </div>
                  <div className="text-sm text-amber-100">
                    Esperabas <span className="font-mono-ind font-bold">{expectedSig.tag}</span> ({expectedSig.address}),
                    pero ha conmutado <span className="font-mono-ind font-bold">{huntedSig.tag}</span> ({huntedSig.address}).
                  </div>
                </div>
              </div>
              <button
                onClick={() =>
                  handleCheck(expectedSig, 'CROSSED', {
                    crossedWithTag: huntedSig.tag,
                    alsoMarkOtherId: huntedSig.id,
                    notes: `Cruce detectado en Signal Hunter: esperada ${expectedSig.address}, recibida ${huntedSig.address}`,
                  })
                }
                className="min-h-[48px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold text-sm"
              >
                Registrar Cruce ({expectedSig.address} ↔ {huntedSig.address})
              </button>
            </div>
          )}

          {/* Giant Signal Hunter Card */}
          <div
            className={`rounded-2xl border-2 p-5 transition ${
              huntedSig
                ? lastEdge?.chattering_hint
                  ? 'border-rose-500 bg-rose-950/25'
                  : lastEdge?.edge === 'RISING'
                    ? 'border-emerald-400 bg-emerald-950/20'
                    : 'border-sky-500/70 bg-slate-900'
                : expectedSig
                  ? 'border-sky-500/70 bg-sky-950/20'
                  : 'border-slate-800 bg-slate-900/70'
            }`}
          >
            {!huntedSig || !lastEdge ? (
              expectedSig ? (
                <div className="py-4 flex flex-wrap items-center justify-between gap-4">
                  <div className="space-y-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1.5 rounded-md bg-sky-500/20 border border-sky-400/50 px-2.5 py-0.5 text-[11px] font-extrabold uppercase tracking-wider text-sky-300">
                        <Radar className="h-3.5 w-3.5 animate-pulse" /> Esperando flanco en esta señal
                      </span>
                      <NormalStateBadge state={expectedSig.normal_state} />
                      {expectedSig.is_safety && <SafetyBadge ioType={expectedSig.io_type} />}
                      <BusBadge busType={expectedSig.bus_type} node={expectedSig.bus_node_address} />
                      <StatusBadge status={expectedSig.check_status} />
                    </div>
                    <div className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white flex flex-wrap items-center gap-2">
                      <span>{expectedSig.tag}</span>
                      {expectedSig.plc_ref && (
                        <PlcRefBadge plcRef={expectedSig.plc_ref} active={plcStateFor(expectedSig)} large />
                      )}
                      <span className="font-mono-ind text-xl sm:text-2xl font-black text-amber-300">
                        {expectedSig.address || '-'}
                      </span>
                    </div>
                    <div className="text-sm text-slate-300">
                      {expectedSig.description || 'Sin descripción'}
                      <span className="ml-2 text-xs text-slate-400">
                        · Actívala en campo; si conmuta otra distinta se alertará de posible cruce.
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {hasSchematics && (
                      <button
                        type="button"
                        onClick={() =>
                          openSchematicViewer({
                            query: expectedSig.tag,
                            wireNumber: expectedSig.wire_number,
                            busType: expectedSig.bus_type,
                            busNode: expectedSig.bus_node_address,
                          })
                        }
                        className="min-h-[38px] px-3 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/30 text-amber-200 text-xs font-bold inline-flex items-center gap-1.5"
                      >
                        <FileText className="h-3.5 w-3.5" /> Esquema
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => selectExpectedDi(null)}
                      className="min-h-[38px] px-3 rounded-lg border border-slate-600 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold inline-flex items-center gap-1.5"
                    >
                      <X className="h-3.5 w-3.5" /> Volver a modo libre
                    </button>
                  </div>
                </div>
              ) : (
                <div className="py-8 text-center space-y-2">
                  <Radar className="mx-auto h-12 w-12 text-slate-600 animate-pulse" />
                  <div className="text-lg font-bold text-slate-300">
                    Esperando flanco en entradas digitales (Modo libre)...
                  </div>
                  <p className="text-sm text-slate-500">
                    Pulsa en cualquier señal de la lista inferior (o botón <b>Esperar</b>) para fijarla, o activa un sensor en campo.
                  </p>
                </div>
              )
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded-md px-2.5 py-1 text-xs font-extrabold uppercase tracking-wider ${
                          lastEdge.edge === 'RISING'
                            ? 'bg-emerald-500 text-slate-950'
                            : 'bg-sky-500/30 text-sky-200 border border-sky-400/50'
                        }`}
                      >
                        {lastEdge.edge === 'RISING' ? 'FLANCO 0 → 1' : 'FLANCO 1 → 0'}
                      </span>
                      <NormalStateBadge state={huntedSig.normal_state} />
                      {huntedSig.is_safety && <SafetyBadge ioType={huntedSig.io_type} />}
                      <BusBadge busType={huntedSig.bus_type} node={huntedSig.bus_node_address} />
                      <StatusBadge status={huntedSig.check_status} />
                      {lastEdge.chattering_hint && (
                        <span className="inline-flex items-center gap-1 rounded bg-rose-600 px-2 py-1 text-xs font-extrabold text-white">
                          <ShieldAlert className="h-3.5 w-3.5" /> REBOTE ({lastEdge.toggles_3s}/3s)
                        </span>
                      )}
                    </div>
                    <div className="text-2xl sm:text-4xl font-extrabold tracking-tight text-white flex flex-wrap items-center gap-2.5">
                      <span>{huntedSig.tag}</span>
                      {huntedSig.plc_ref && (
                        <PlcRefBadge plcRef={huntedSig.plc_ref} active={plcStateFor(huntedSig)} large />
                      )}
                    </div>
                    <div className="text-sm text-slate-300">{huntedSig.description || 'Sin descripción'}</div>
                  </div>

                  <div className="text-left sm:text-right font-mono-ind">
                    <div className="text-2xl sm:text-3xl font-black text-amber-300">{huntedSig.address || '-'}</div>
                    <div className="text-xs text-slate-400">
                      Arm: <b className="text-slate-200">{huntedSig.cabinet || '-'}</b> · Mód:{' '}
                      <b className="text-slate-200">{huntedSig.module || '-'}</b> · CH:{' '}
                      <b className="text-slate-200">{huntedSig.channel || '-'}</b> · Hilo:{' '}
                      <b className="text-slate-200">{huntedSig.wire_number || '-'}</b>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center sm:justify-end gap-2">
                      {hasSchematics && (
                        <button
                          type="button"
                          onClick={() =>
                            openSchematicViewer({
                              query: huntedSig.tag,
                              wireNumber: huntedSig.wire_number,
                              busType: huntedSig.bus_type,
                              busNode: huntedSig.bus_node_address,
                            })
                          }
                          className="inline-flex items-center gap-1.5 min-h-[34px] px-3 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/30 text-amber-200 text-xs font-bold"
                        >
                          <FileText className="h-3.5 w-3.5" />
                          Ver en esquema PDF
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={clearLastEdge}
                        title="Ocultar último flanco capturado"
                        className="inline-flex items-center gap-1 min-h-[34px] px-2.5 rounded-lg border border-slate-600 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold"
                      >
                        <X className="h-3.5 w-3.5" /> Limpiar
                      </button>
                    </div>
                  </div>
                </div>

                {/* Note + Quick Touch Actions */}
                <input
                  value={noteDraft}
                  onChange={(e) => setNoteDraft(e.target.value)}
                  placeholder="Añadir nota rápida (opcional antes de pulsar OK/NOK/Cruce)..."
                  className="w-full min-h-[44px] rounded-xl border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100"
                />

                <div className={`grid grid-cols-2 ${huntedSig.photo_path ? 'sm:grid-cols-5' : 'sm:grid-cols-4'} gap-2.5`}>
                  <button
                    onClick={() => handleCheck(huntedSig, 'OK')}
                    title={huntedSig.check_status === 'OK' ? 'Volver a PENDIENTE' : 'Marcar OK'}
                    className={`min-h-[56px] rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-extrabold text-base flex items-center justify-center gap-2 active:scale-95 ${
                      huntedSig.check_status === 'OK' ? 'ring-2 ring-emerald-300 ring-offset-2 ring-offset-slate-900' : ''
                    }`}
                  >
                    <Check className="h-5 w-5" /> OK
                  </button>
                  <button
                    onClick={() => handleCheck(huntedSig, 'NOK')}
                    title={huntedSig.check_status === 'NOK' ? 'Volver a PENDIENTE' : 'Marcar NOK'}
                    className={`min-h-[56px] rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-extrabold text-base flex items-center justify-center gap-2 active:scale-95 ${
                      huntedSig.check_status === 'NOK' ? 'ring-2 ring-rose-300 ring-offset-2 ring-offset-slate-900' : ''
                    }`}
                  >
                    <X className="h-5 w-5" /> NOK
                  </button>
                  <button
                    onClick={() =>
                      handleCheck(huntedSig, 'CROSSED', {
                        crossedWithTag: expectedSig && expectedSig.id !== huntedSig.id ? expectedSig.tag : null,
                      })
                    }
                    className="min-h-[56px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold text-base flex items-center justify-center gap-2 active:scale-95"
                  >
                    <Cable className="h-5 w-5" /> CRUCE
                  </button>
                  <label className="cursor-pointer min-h-[56px] rounded-xl border border-slate-600 bg-slate-800 hover:bg-slate-700 text-slate-100 font-bold text-sm flex items-center justify-center gap-2">
                    <Camera className="h-5 w-5 text-sky-400" /> Foto
                    <input
                      type="file"
                      accept="image/*"
                      capture="environment"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handlePhotoUpload(huntedSig, f);
                      }}
                    />
                  </label>
                  {huntedSig.photo_path && (
                    <button
                      type="button"
                      onClick={() => setPhotoPreviewId(huntedSig.id)}
                      title="Ver evidencia fotográfica"
                      className="relative min-h-[56px] overflow-hidden rounded-xl border border-emerald-500/50 bg-slate-950 text-emerald-200 font-bold text-sm flex items-center justify-center gap-2"
                    >
                      <img
                        src={huntedSig.photo_path}
                        alt={`Evidencia de ${huntedSig.tag}`}
                        className="h-12 w-12 rounded-lg object-cover"
                      />
                      <span>Ver foto</span>
                      <span className="absolute right-1.5 top-1.5 h-2.5 w-2.5 rounded-full bg-emerald-400 ring-2 ring-slate-950" />
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Legend: physical input vs PLC-program variable on the same row */}
          <div className="hidden md:flex flex-wrap items-center gap-x-4 gap-y-1.5 px-1 text-[11px] text-slate-400">
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
              Estado físico (<span className="font-mono-ind">%I...</span>)
            </span>
            <span className="inline-flex items-center gap-1.5">
              <PlcRefBadge plcRef="PLC.IN[X]" active={true} /> variable del PLC
            </span>
            <span className="inline-flex items-center gap-1.5">
              <PlcRefBadge plcRef="PLC.IN[X]" active={false} />
            </span>
          </div>

          {/* Searchable DI table (flat or grouped by zone) */}
          {(() => {
            const visibleDi = filterList(diSignals);
            const renderRow = (sig: Signal) => {
              const live = readings[sig.id]?.bool_value ?? false;
              const isExpected = expectedDiId === sig.id;
              const crossedAddress = sig.crossed_with_tag ? signalByTag.get(sig.crossed_with_tag)?.address : null;
              return (
                <div
                  key={sig.id}
                  data-signal-row={sig.id}
                  className={`flex flex-col md:flex-row md:flex-wrap md:items-center gap-2 md:gap-3 px-3 sm:px-4 ${
                    compactMode ? 'py-1.5' : 'py-3'
                  } transition [content-visibility:auto] ${
                    compactMode ? '[contain-intrinsic-size:54px]' : '[contain-intrinsic-size:78px]'
                  } ${activeRowId === sig.id ? 'ring-1 ring-inset ring-sky-400/70' : ''} ${
                    isExpected
                      ? 'bg-sky-500/15 border-l-4 border-sky-400'
                      : 'hover:bg-slate-800/40'
                  }`}
                >
                  <div className="flex w-full md:flex-1 md:min-w-[180px] items-start gap-2">
                    <input
                      type="checkbox"
                      checked={selectedIds.has(sig.id)}
                      onChange={() => toggleRowSelection(sig.id)}
                      onClick={(event) => event.stopPropagation()}
                      aria-label={`Seleccionar ${sig.tag}`}
                      className="mt-1 h-4 w-4 shrink-0 rounded border-slate-600 bg-slate-950 accent-sky-500"
                    />
                    <button
                      type="button"
                      onClick={() => selectExpectedDi(isExpected ? null : sig.id)}
                      title={
                        isExpected
                          ? 'Dejar de esperar esta señal (volver a modo libre)'
                          : 'Marcar como señal esperada en Signal Hunter'
                      }
                      className="flex flex-1 min-w-0 items-start md:items-center gap-3 text-left cursor-pointer"
                    >
                    <div
                      title={`Estado físico ${sig.address}: ${live ? 'ON' : 'OFF'}`}
                      className={`h-4 w-4 shrink-0 rounded-full border ${
                        live
                          ? 'border-emerald-300 bg-emerald-400 shadow-[0_0_10px_#34d399]'
                          : 'border-slate-600 bg-slate-800'
                      }`}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                        <span className="font-bold text-slate-100 text-sm">{sig.tag}</span>
                        {sig.plc_ref && (
                          <span className="inline-flex">
                            <PlcRefBadge plcRef={sig.plc_ref} active={plcStateFor(sig)} />
                          </span>
                        )}
                        <span className="font-mono-ind text-xs text-sky-300">{sig.address}</span>
                        <span className="inline-flex">
                          <NormalStateBadge state={sig.normal_state} />
                        </span>
                        {sig.is_safety && (
                          <span className="inline-flex">
                            <SafetyBadge ioType={sig.io_type} />
                          </span>
                        )}
                        <span className="inline-flex">
                          <BusBadge busType={sig.bus_type} node={sig.bus_node_address} />
                        </span>
                        {sig.crossed_with_tag && (
                          <span className="text-[11px] font-bold text-amber-300">
                            ↔ {sig.crossed_with_tag}
                            {crossedAddress ? ` (${crossedAddress})` : ''}
                          </span>
                        )}
                        <span className="sm:hidden">
                          <StatusBadge status={sig.check_status} />
                        </span>
                      </div>
                      <div className="text-xs text-slate-400 flex flex-wrap items-center gap-x-2">
                        <span>
                          {sig.description || 'Sin descripción'} · {[sig.cabinet, sig.module, sig.channel].filter(Boolean).join('/')}
                          {sig.wire_number ? ` · Hilo ${sig.wire_number}` : ''}
                        </span>
                        {sig.checked_by && (
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold text-slate-300">
                            por {sig.checked_by}
                          </span>
                        )}
                        {peers
                          .filter((p) => p.client_id !== clientId && p.focus_signal_id === sig.id)
                          .map((p) => (
                            <span
                              key={p.client_id}
                              className="rounded border border-emerald-500/40 bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-extrabold text-emerald-300"
                            >
                              {p.technician || 'Compañero'} probando
                            </span>
                          ))}
                      </div>
                    </div>
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() => selectExpectedDi(isExpected ? null : sig.id)}
                    className={`hidden md:inline-flex md:w-[108px] md:justify-center min-h-[34px] px-2.5 rounded-lg border text-[11px] font-bold items-center gap-1 transition ${
                      isExpected
                        ? 'border-sky-400 bg-sky-500 text-slate-950'
                        : 'border-slate-700 bg-slate-950 text-slate-300 hover:border-sky-500/60 hover:text-sky-300'
                    }`}
                    title={
                      isExpected
                        ? 'Señal fijada como esperada — clic para quitar'
                        : 'Fijar esta señal como esperada en el detector de cruces'
                    }
                  >
                    <Radar className="h-3.5 w-3.5" />
                    {isExpected ? 'Esperando' : 'Esperar'}
                  </button>
                  <span className="hidden sm:inline-flex w-[72px] justify-center">
                    <StatusBadge status={sig.check_status} />
                  </span>
                  <div className="flex w-full md:w-[240px] md:flex-none md:justify-end items-center gap-1.5">
                    <button
                      onClick={() => handleCheck(sig, 'OK')}
                      title={sig.check_status === 'OK' ? 'Volver a PENDIENTE' : 'Marcar OK'}
                      className={`flex-1 md:flex-none min-h-[40px] min-w-[44px] rounded-lg border font-bold text-xs ${
                        sig.check_status === 'OK'
                          ? 'bg-emerald-600 text-white border-emerald-400 ring-2 ring-emerald-400/40'
                          : 'bg-emerald-600/20 hover:bg-emerald-600 text-emerald-300 hover:text-white border-emerald-500/40'
                      }`}
                    >
                      OK
                    </button>
                    <button
                      onClick={() => handleCheck(sig, 'NOK')}
                      title={sig.check_status === 'NOK' ? 'Volver a PENDIENTE' : 'Marcar NOK'}
                      className={`flex-1 md:flex-none min-h-[40px] min-w-[44px] rounded-lg border font-bold text-xs ${
                        sig.check_status === 'NOK'
                          ? 'bg-rose-600 text-white border-rose-400 ring-2 ring-rose-400/40'
                          : 'bg-rose-600/20 hover:bg-rose-600 text-rose-300 hover:text-white border-rose-500/40'
                      }`}
                    >
                      NOK
                    </button>
                    {hasSchematics ? (
                      <button
                        onClick={() =>
                          openSchematicViewer({
                            query: sig.tag,
                            wireNumber: sig.wire_number,
                            busType: sig.bus_type,
                            busNode: sig.bus_node_address,
                          })
                        }
                        className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-lg border border-amber-500/35 bg-amber-500/10 hover:bg-amber-500/25 text-amber-300"
                        title="Ver en esquema PDF"
                      >
                        <FileText className="h-4 w-4" />
                      </button>
                    ) : (
                      <span className="hidden md:inline-block h-10 w-10" aria-hidden="true" />
                    )}
                    <label className="cursor-pointer min-h-[40px] min-w-[40px] flex items-center justify-center rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-300">
                      <Camera className="h-4 w-4" />
                      <input
                        type="file"
                        accept="image/*"
                        capture="environment"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) handlePhotoUpload(sig, f);
                        }}
                      />
                    </label>
                    {sig.photo_path ? (
                      <button
                        type="button"
                        onClick={() => setPhotoPreviewId(sig.id)}
                        title="Ver evidencia fotográfica"
                        aria-label={`Ver evidencia fotográfica de ${sig.tag}`}
                        className="relative min-h-[40px] min-w-[40px] overflow-hidden rounded-lg border border-emerald-500/50 bg-slate-950"
                      >
                        <img
                          src={sig.photo_path}
                          alt={`Evidencia de ${sig.tag}`}
                          className="h-10 w-10 object-cover"
                        />
                        <span className="absolute right-0.5 top-0.5 h-2 w-2 rounded-full bg-emerald-400 ring-2 ring-slate-900" />
                      </button>
                    ) : (
                      <span className="hidden md:inline-block h-10 w-10" aria-hidden="true" />
                    )}
                  </div>
                </div>
              );
            };

            if (!groupByZone) {
              return (
                <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
                  <div className="divide-y divide-slate-800">{visibleDi.map(renderRow)}</div>
                </div>
              );
            }

            const zoneMap = new Map<string, Signal[]>();
            for (const s of visibleDi) {
              const zone = s.cabinet || s.bus_master || s.module || 'General';
              const arr = zoneMap.get(zone) ?? [];
              arr.push(s);
              zoneMap.set(zone, arr);
            }
            const zones = Array.from(zoneMap.entries()).sort((a, b) => a[0].localeCompare(b[0]));

            return (
              <div className="space-y-3">
                {zones.map(([zone, items]) => {
                  const okCount = items.filter((x) => x.check_status === 'OK').length;
                  const pct = items.length > 0 ? Math.round((okCount / items.length) * 100) : 0;
                  return (
                    <div key={zone} className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
                      <div className="px-4 py-2.5 border-b border-slate-800 bg-slate-950/70 flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-center gap-2">
                          <Layers className="h-4 w-4 text-sky-400" />
                          <span className="text-sm font-extrabold text-white">{zone}</span>
                          <span className="text-xs font-mono-ind text-slate-400">
                            {okCount}/{items.length} OK ({pct}%)
                          </span>
                        </div>
                        <div className="w-40 h-2 rounded-full bg-slate-800 overflow-hidden">
                          <div
                            className={`h-full transition-all ${pct === 100 ? 'bg-emerald-500' : 'bg-sky-500'}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                      <div className="divide-y divide-slate-800">{items.map(renderRow)}</div>
                    </div>
                  );
                })}
              </div>
            );
          })()}
        </div>
      )}

      {/* ================== DO: SAFE OUTPUTS ================== */}
      {subTab === 'DO' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-orange-500/30 bg-orange-950/15 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-extrabold uppercase tracking-wider text-orange-300 flex items-center gap-1.5">
                <Zap className="h-4 w-4" /> Disparo con Watchdog:
              </span>
              <button
                onClick={() => setDoMode('pulse')}
                className={`min-h-[40px] px-3 rounded-lg text-xs font-bold border ${
                  doMode === 'pulse'
                    ? 'bg-orange-500 text-slate-950 border-orange-400'
                    : 'bg-slate-900 text-slate-300 border-slate-700'
                }`}
              >
                Pulso momentáneo
              </button>
              <button
                onClick={() => setDoMode('hold')}
                className={`min-h-[40px] px-3 rounded-lg text-xs font-bold border flex items-center gap-1.5 ${
                  doMode === 'hold'
                    ? 'bg-orange-500 text-slate-950 border-orange-400'
                    : 'bg-slate-900 text-slate-300 border-slate-700'
                }`}
              >
                <Hand className="h-3.5 w-3.5" /> Mantener (Deadman)
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              {doMode === 'pulse' && (
                <div className="flex items-center gap-2 text-xs text-slate-300">
                  <span>Duración:</span>
                  <SearchableSelect
                    value={String(pulseSec)}
                    onChange={(val) => setPulseSec(Number(val))}
                    options={[
                      { value: '0.5', label: '0.5 s' },
                      { value: '1', label: '1.0 s' },
                      { value: '2', label: '2.0 s' },
                      { value: '3', label: '3.0 s' },
                      { value: '5', label: '5.0 s' },
                    ]}
                    searchPlaceholder="Segundos..."
                    className="w-[96px]"
                    buttonClassName="min-h-[38px] px-2 py-1 text-xs font-mono-ind"
                    menuWidthClass="min-w-[140px]"
                    ariaLabel="Duración de pulso DO"
                  />
                </div>
              )}
              <label className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={confirmDo}
                  onChange={(e) => setConfirmDo(e.target.checked)}
                  className="accent-orange-500 h-4 w-4"
                />
                Pedir confirmación
              </label>
            </div>
          </div>

          <div className="hidden md:flex flex-wrap items-center gap-x-4 gap-y-2 px-1 text-[11px] text-slate-400">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-2.5 w-2.5 rounded-full bg-orange-400 shadow-[0_0_8px_#fb923c]" />
                Salida física (<span className="font-mono-ind">%Q...</span>)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <PlcRefBadge plcRef="PLC.OUT[X]" active={true} /> estado en el programa PLC
              </span>
              <span className="inline-flex items-center gap-1.5">
                <PlcRefBadge plcRef="PLC.OUT[X]" active={false} />
              </span>
            </div>
            <div className="ml-auto flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 p-0.5">
              <button
                type="button"
                onClick={() => setDoView('list')}
                title="Vista de lista compacta"
                className={`min-h-[30px] px-2.5 rounded-md text-[10px] font-bold flex items-center gap-1.5 ${
                  doView === 'list' ? 'bg-orange-500 text-slate-950' : 'text-slate-400 hover:text-slate-100'
                }`}
              >
                <List className="h-3.5 w-3.5" /> Lista
              </button>
              <button
                type="button"
                onClick={() => setDoView('cards')}
                title="Vista de tarjetas"
                className={`min-h-[30px] px-2.5 rounded-md text-[10px] font-bold flex items-center gap-1.5 ${
                  doView === 'cards' ? 'bg-orange-500 text-slate-950' : 'text-slate-400 hover:text-slate-100'
                }`}
              >
                <LayoutGrid className="h-3.5 w-3.5" /> Tarjetas
              </button>
            </div>
          </div>

          {(isDesktop ? doView : 'list') === 'list' ? (
            <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
              <div className="divide-y divide-slate-800">{filterList(doSignals).map(renderDoRow)}</div>
            </div>
          ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {filterList(doSignals).map((sig) => {
              const live = readings[sig.id]?.bool_value ?? false;
              const lease = leases.find((l) => l.signal_id === sig.id);
              const pctRemain =
                lease && lease.duration_ms > 0
                  ? Math.max(0, Math.min(100, (lease.remaining_ms / lease.duration_ms) * 100))
                  : 0;
              return (
                <div
                  key={sig.id}
                  className={`rounded-2xl border p-4 space-y-3 transition ${
                    live ? 'border-orange-400 bg-orange-950/20 shadow-lg shadow-orange-500/10' : 'border-slate-800 bg-slate-900'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-base font-extrabold text-white">{sig.tag}</span>
                        {sig.plc_ref && (
                          <span className="hidden sm:inline-flex">
                            <PlcRefBadge plcRef={sig.plc_ref} active={plcStateFor(sig)} />
                          </span>
                        )}
                        <span className="font-mono-ind text-xs text-orange-300">{sig.address}</span>
                        {sig.is_safety && (
                          <span className="hidden sm:inline-flex">
                            <SafetyBadge ioType={sig.io_type} />
                          </span>
                        )}
                        <span className="hidden sm:inline-flex">
                          <BusBadge busType={sig.bus_type} node={sig.bus_node_address} />
                        </span>
                      </div>
                      <div className="text-xs text-slate-400">{sig.description || 'Sin descripción'}</div>
                      <div className="text-[11px] font-mono-ind text-slate-500 mt-0.5">
                        {[sig.cabinet, sig.module, sig.channel].filter(Boolean).join('/')} · Hilo {sig.wire_number || '-'}
                      </div>
                    </div>
                      <div className="flex items-center gap-1.5">
                        {hasSchematics && (
                          <button
                            onClick={() =>
                              openSchematicViewer({
                                query: sig.tag,
                                wireNumber: sig.wire_number,
                                busType: sig.bus_type,
                                busNode: sig.bus_node_address,
                              })
                            }
                            className="min-h-[30px] px-2 flex items-center gap-1 rounded-lg border border-amber-500/35 bg-amber-500/10 hover:bg-amber-500/25 text-amber-300 text-[10px] font-bold"
                            title="Ver en esquema PDF"
                          >
                            <FileText className="h-3 w-3" />
                          </button>
                        )}
                        {sig.photo_path && (
                          <button
                            type="button"
                            onClick={() => setPhotoPreviewId(sig.id)}
                            title="Ver evidencia fotográfica"
                            aria-label={`Ver evidencia fotográfica de ${sig.tag}`}
                            className="relative h-8 w-8 overflow-hidden rounded-lg border border-emerald-500/50 bg-slate-950"
                          >
                            <img
                              src={sig.photo_path}
                              alt={`Evidencia de ${sig.tag}`}
                              className="h-8 w-8 object-cover"
                            />
                            <span className="absolute right-0 top-0 h-1.5 w-1.5 rounded-full bg-emerald-400" />
                          </button>
                        )}
                        <StatusBadge status={sig.check_status} />
                      </div>
                  </div>

                  {lease && (
                    <div className="space-y-1">
                      <div className="flex justify-between text-[11px] font-mono-ind text-orange-300">
                        <span>{lease.mode === 'hold' ? 'DEADMAN ACTIVO' : 'PULSO ACTIVO'}</span>
                        <span>{(lease.remaining_ms / 1000).toFixed(1)} s</span>
                      </div>
                      <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                        <div className="h-full bg-orange-400 transition-all duration-100" style={{ width: `${pctRemain}%` }} />
                      </div>
                    </div>
                  )}

                  {sig.is_safety ? (
                    <div className="w-full min-h-[54px] rounded-xl border border-amber-400/70 bg-amber-500/15 px-3 py-2 flex items-center justify-center gap-2 text-center text-xs font-extrabold text-amber-200">
                      <ShieldAlert className="h-4 w-4 shrink-0" />
                      F-DO (Safety) — Forzado directo bloqueado por seguridad
                    </div>
                  ) : doMode === 'pulse' ? (
                    <button
                      onClick={() => handleDoPulse(sig)}
                      className={`w-full min-h-[54px] rounded-xl font-extrabold text-sm uppercase tracking-wide flex items-center justify-center gap-2 active:scale-95 transition ${
                        live
                          ? 'bg-orange-500 text-slate-950'
                          : 'bg-orange-600/25 hover:bg-orange-600/40 border border-orange-500/50 text-orange-200'
                      }`}
                    >
                      <Power className="h-5 w-5" />
                      {live ? 'ACTIVADA (Auto-off)' : `Pulso (${pulseSec} s)`}
                    </button>
                  ) : (
                    <button
                      onPointerDown={() => startHold(sig)}
                      onPointerUp={() => stopHold(sig.id)}
                      onPointerLeave={() => stopHold(sig.id)}
                      onPointerCancel={() => stopHold(sig.id)}
                      className={`w-full min-h-[54px] select-none rounded-xl font-extrabold text-sm uppercase tracking-wide flex items-center justify-center gap-2 transition ${
                        live
                          ? 'bg-orange-500 text-slate-950 shadow-inner'
                          : 'bg-slate-800 hover:bg-slate-700 border-2 border-dashed border-orange-500/60 text-orange-200'
                      }`}
                    >
                      <Hand className="h-5 w-5" />
                      {live ? 'SUELTA PARA APAGAR' : 'MANTENER PULSADO (JOG)'}
                    </button>
                  )}

                  <div className="flex gap-2">
                    <button
                      onClick={() => handleCheck(sig, 'OK')}
                      title={sig.check_status === 'OK' ? 'Volver a PENDIENTE' : 'Marcar OK'}
                      className={`flex-1 min-h-[42px] rounded-lg border text-xs font-bold ${
                        sig.check_status === 'OK'
                          ? 'bg-emerald-600 text-white border-emerald-400 ring-2 ring-emerald-400/40'
                          : 'bg-emerald-600/20 hover:bg-emerald-600 border-emerald-500/40 text-emerald-300 hover:text-white'
                      }`}
                    >
                      {sig.check_status === 'OK' ? 'Quitar OK' : 'Marcar OK'}
                    </button>
                    <button
                      onClick={() => handleCheck(sig, 'NOK')}
                      title={sig.check_status === 'NOK' ? 'Volver a PENDIENTE' : 'Marcar NOK'}
                      className={`flex-1 min-h-[42px] rounded-lg border text-xs font-bold ${
                        sig.check_status === 'NOK'
                          ? 'bg-rose-600 text-white border-rose-400 ring-2 ring-rose-400/40'
                          : 'bg-rose-600/20 hover:bg-rose-600 border-rose-500/40 text-rose-300 hover:text-white'
                      }`}
                    >
                      {sig.check_status === 'NOK' ? 'Quitar NOK' : 'Marcar NOK'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
          )}
        </div>
      )}

      {/* ================== ANALOG: AI / AO ================== */}
      {subTab === 'ANALOG' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* List */}
          <div className="space-y-2">
            {filterList(analogSignals).map((sig) => {
              const r = readings[sig.id];
              const selected = sig.id === selectedAnalogId;
              return (
                <button
                  key={sig.id}
                  onClick={() => setSelectedAnalogId(sig.id)}
                  className={`w-full text-left rounded-xl border p-3 transition space-y-1 ${
                    selected
                      ? 'border-violet-400 bg-violet-950/25'
                      : 'border-slate-800 bg-slate-900 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-sm text-white truncate">{sig.tag}</span>
                    <StatusBadge status={sig.check_status} />
                  </div>
                  <div className="text-xs text-slate-400 truncate" title={sig.description}>
                    {sig.description || 'Sin descripción'}
                  </div>
                  <div className="flex items-center justify-between text-xs font-mono-ind">
                    <span className="text-slate-400 flex items-center gap-1.5 flex-wrap">
                      <span>{sig.io_type} · {sig.address} · {sig.plc_vendor}</span>
                      <BusBadge busType={sig.bus_type} node={sig.bus_node_address} />
                    </span>
                    <span className={r?.fault ? 'text-rose-400 font-bold' : 'text-violet-300 font-bold'}>
                      {r?.eng_value !== null && r?.eng_value !== undefined
                        ? `${r.eng_value.toFixed(2)} ${sig.eng_unit}`
                        : '-'}
                    </span>
                  </div>
                  {r?.fault && (
                    <div className="text-[11px] font-bold text-rose-400">
                      ⚠ {r.fault === 'WIRE_BREAK' ? 'ROTURA DE HILO (< 4 mA)' : 'SATURACIÓN (> 20 mA)'}
                    </div>
                  )}
                </button>
              );
            })}
          </div>

          {/* Detail panel */}
          <div className="lg:col-span-2">
            {!selectedAnalog ? (
              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-slate-500">
                Selecciona una señal analógica.
              </div>
            ) : (
              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-xl font-extrabold text-white">{selectedAnalog.tag}</h2>
                      {selectedAnalog.plc_ref && (
                        <PlcRefBadge plcRef={selectedAnalog.plc_ref} active={plcStateFor(selectedAnalog)} />
                      )}
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-xs font-mono-ind text-violet-300">
                        {selectedAnalog.io_type} · {selectedAnalog.plc_vendor.toUpperCase()}
                      </span>
                      <BusBadge busType={selectedAnalog.bus_type} node={selectedAnalog.bus_node_address} />
                      {hasSchematics && (
                        <button
                          onClick={() =>
                            openSchematicViewer({
                              query: selectedAnalog.tag,
                              wireNumber: selectedAnalog.wire_number,
                              busType: selectedAnalog.bus_type,
                              busNode: selectedAnalog.bus_node_address,
                            })
                          }
                          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded border border-amber-500/35 bg-amber-500/10 hover:bg-amber-500/25 text-amber-300 text-[11px] font-bold"
                        >
                          <FileText className="h-3 w-3" /> Esquema
                        </button>
                      )}
                    </div>
                    {selectedAnalog.device_model && (
                      <div className="text-[11px] font-mono-ind text-cyan-300/90 mt-0.5">
                        {selectedAnalog.bus_master ? `${selectedAnalog.bus_master} · ` : ''}
                        {selectedAnalog.device_model}
                        {selectedAnalog.bus_port_bit ? ` (${selectedAnalog.bus_port_bit})` : ''}
                      </div>
                    )}
                    <p className="text-xs text-slate-400 mt-0.5">
                      {selectedAnalog.description || 'Sin descripción'} · Rango crudo{' '}
                      <span className="font-mono-ind">
                        {Math.round(selectedAnalog.raw_min)}–{Math.round(selectedAnalog.raw_max)}
                      </span>{' '}
                      · Escalado{' '}
                      <span className="font-mono-ind">
                        {selectedAnalog.eng_min}–{selectedAnalog.eng_max} {selectedAnalog.eng_unit}
                      </span>
                    </p>
                  </div>
                  <StatusBadge status={selectedAnalog.check_status} />
                </div>

                {/* Fault banner */}
                {selectedReading?.fault && (
                  <div className="rounded-xl border-2 border-rose-500 bg-rose-950/50 p-3 flex items-center gap-3 text-rose-200 font-bold text-sm">
                    <ShieldAlert className="h-6 w-6 text-rose-400 shrink-0" />
                    {selectedReading.fault === 'WIRE_BREAK'
                      ? `ALERTA: Rotura de hilo o lazo abierto (${selectedReading.ma_value?.toFixed(2)} mA < ${selectedAnalog.wire_break_ma} mA)`
                      : `ALERTA: Saturación / fuera de rango (${selectedReading.ma_value?.toFixed(2)} mA > 20 mA)`}
                  </div>
                )}

                {/* Big numeric readouts */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 font-mono-ind">
                  <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                    <div className="text-[10px] uppercase text-slate-400">Ingeniería</div>
                    <div className="text-2xl font-black text-white">
                      {selectedReading?.eng_value?.toFixed(2) ?? '-'}
                      <span className="text-xs text-slate-400 ml-1">{selectedAnalog.eng_unit}</span>
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                    <div className="text-[10px] uppercase text-slate-400">Corriente</div>
                    <div
                      className={`text-2xl font-black ${
                        selectedReading?.fault ? 'text-rose-400' : 'text-violet-300'
                      }`}
                    >
                      {selectedReading?.ma_value?.toFixed(2) ?? '-'}
                      <span className="text-xs text-slate-400 ml-1">mA</span>
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                    <div className="text-[10px] uppercase text-slate-400">Crudo PLC</div>
                    <div className="text-2xl font-black text-sky-300">
                      {selectedReading ? Math.round(selectedReading.raw_value) : '-'}
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
                    <div className="text-[10px] uppercase text-slate-400">Porcentaje</div>
                    <div className="text-2xl font-black text-emerald-300">
                      {selectedReading?.percent?.toFixed(1) ?? '-'}%
                    </div>
                  </div>
                </div>

                {/* Live SVG Trend Chart (0..22 mA) */}
                <AnalogTrendChart values={selectedHistory} />

                {/* AO Setpoint control */}
                {selectedAnalog.io_type === 'AO' && (
                  <div className="rounded-xl border border-fuchsia-500/30 bg-fuchsia-950/15 p-3 space-y-2.5">
                    <div className="text-xs font-bold uppercase tracking-wider text-fuchsia-300">
                      Consigna Salida Analógica (AO)
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      step={1}
                      value={Math.max(0, Math.min(100, selectedReading?.percent ?? 0))}
                      onChange={(e) => handleWriteAO(selectedAnalog, 'percent', Number(e.target.value))}
                      className="w-full accent-fuchsia-500"
                    />
                    <div className="grid grid-cols-5 gap-2">
                      {[0, 25, 50, 75, 100].map((pct) => (
                        <button
                          key={pct}
                          onClick={() => handleWriteAO(selectedAnalog, 'percent', pct)}
                          className="min-h-[40px] rounded-lg border border-fuchsia-500/40 bg-slate-950 hover:bg-fuchsia-600/30 text-xs font-mono-ind font-bold text-fuchsia-200"
                        >
                          {pct}%
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* 3-Point Linearity Verification */}
                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
                      Prueba de linealidad (0% / 50% / 100%)
                    </div>
                    {selectedAnalog.linearity_max_error_pct !== null && (
                      <span
                        className={`rounded px-2 py-0.5 font-mono-ind text-xs font-bold ${
                          selectedAnalog.linearity_max_error_pct <= 1.0
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : 'bg-amber-500/20 text-amber-300'
                        }`}
                      >
                        Error máx: {selectedAnalog.linearity_max_error_pct.toFixed(2)}% FS
                      </span>
                    )}
                  </div>
                  <div className="grid grid-cols-3 gap-2.5">
                    {(
                      [
                        { p: 0 as const, val: selectedAnalog.measured_0, ma: '4 mA' },
                        { p: 50 as const, val: selectedAnalog.measured_50, ma: '12 mA' },
                        { p: 100 as const, val: selectedAnalog.measured_100, ma: '20 mA' },
                      ]
                    ).map((item) => (
                      <div key={item.p} className="rounded-lg border border-slate-800 bg-slate-900 p-2.5 text-center space-y-2">
                        <div className="text-xs font-bold text-slate-400">
                          {item.p}% ({item.ma})
                        </div>
                        <div className="font-mono-ind text-sm font-bold text-white">
                          {item.val !== null ? `${item.val.toFixed(2)} ${selectedAnalog.eng_unit}` : '—'}
                        </div>
                        <button
                          onClick={() => handleCaptureLinearity(selectedAnalog, item.p)}
                          className="w-full min-h-[38px] rounded-lg bg-violet-600/30 hover:bg-violet-600 border border-violet-500/50 text-xs font-bold text-violet-200 hover:text-white"
                        >
                          Capturar
                        </button>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    onClick={() => handleCheck(selectedAnalog, 'OK')}
                    title={selectedAnalog.check_status === 'OK' ? 'Volver a PENDIENTE' : 'Marcar OK'}
                    className={`flex-1 min-h-[48px] rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-extrabold text-sm ${
                      selectedAnalog.check_status === 'OK' ? 'ring-2 ring-emerald-300 ring-offset-2 ring-offset-slate-900' : ''
                    }`}
                  >
                    {selectedAnalog.check_status === 'OK' ? 'Quitar OK' : 'Marcar OK'}
                  </button>
                  <button
                    onClick={() => handleCheck(selectedAnalog, 'NOK')}
                    title={selectedAnalog.check_status === 'NOK' ? 'Volver a PENDIENTE' : 'Marcar NOK'}
                    className={`flex-1 min-h-[48px] rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-extrabold text-sm ${
                      selectedAnalog.check_status === 'NOK' ? 'ring-2 ring-rose-300 ring-offset-2 ring-offset-slate-900' : ''
                    }`}
                  >
                    {selectedAnalog.check_status === 'NOK' ? 'Quitar NOK' : 'Marcar NOK'}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
      {/* ================== NC & REBOTES QUICK CHECK ================== */}
      {subTab === 'NC_CHATTER' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900 p-4">
            <div>
              <h2 className="text-base font-extrabold text-white flex items-center gap-2">
                <ShieldCheck className="h-5 w-5 text-emerald-400" />
                Chequeo rápido de Seguridad NC en reposo & Rebotes
              </h2>
              <p className="text-xs text-slate-400">
                Verifica que las setas, relés y presostatos NC estén en <b>1</b> y detecta sensores con chattering sin salir de I/O Check.
              </p>
            </div>
            <button
              type="button"
              onClick={() => loadNcChatter(activeProjectId)}
              className="min-h-[40px] px-3.5 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 inline-flex items-center gap-1.5"
            >
              <RefreshCw className={`h-4 w-4 ${diagLoading ? 'animate-spin' : ''}`} />
              Refrescar
            </button>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-extrabold text-white flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-sky-400" />
                  Entradas NC en reposo
                </h3>
                {ncReport && (
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                      ncReport.fault_count > 0
                        ? 'bg-rose-600 text-white'
                        : 'bg-emerald-500/20 text-emerald-300'
                    }`}
                  >
                    {ncReport.healthy_count}/{ncReport.total_nc} sanas
                  </span>
                )}
              </div>
              {!ncReport ? (
                <div className="text-xs text-slate-500 py-4 text-center">Cargando estado NC...</div>
              ) : ncReport.items.length === 0 ? (
                <div className="text-xs text-slate-500 py-4 text-center">No hay entradas NC declaradas.</div>
              ) : (
                <div className="divide-y divide-slate-800 max-h-[480px] overflow-y-auto">
                  {ncReport.items.map((it) => (
                    <div
                      key={it.signal_id}
                      className={`py-2.5 px-2 flex items-center justify-between gap-2 text-xs ${
                        !it.healthy ? 'bg-rose-950/25 rounded-lg my-0.5' : ''
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="font-bold text-white flex items-center gap-2">
                          <span>{it.tag}</span>
                          <span className="font-mono-ind text-sky-300">{it.address}</span>
                        </div>
                        <div className="text-[11px] text-slate-400 truncate">{it.description}</div>
                      </div>
                      <span
                        className={`shrink-0 rounded px-2 py-0.5 text-[10px] font-black uppercase ${
                          it.healthy
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : 'bg-rose-600 text-white'
                        }`}
                      >
                        {it.healthy ? 'OK (1)' : 'ABIERTA (0)'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-extrabold text-white flex items-center gap-2">
                  <Activity className="h-4 w-4 text-amber-400" />
                  Detector de rebotes (Chattering)
                </h3>
                {chatterReport && (
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                      chatterReport.active_count > 0
                        ? 'bg-rose-600 text-white'
                        : chatterReport.alerts.length > 0
                          ? 'bg-amber-500 text-slate-950'
                          : 'bg-emerald-500/20 text-emerald-300'
                    }`}
                  >
                    {chatterReport.active_count} activos · {chatterReport.alerts.length} registrados
                  </span>
                )}
              </div>
              {!chatterReport ? (
                <div className="text-xs text-slate-500 py-4 text-center">Monitorizando flancos...</div>
              ) : chatterReport.alerts.length === 0 ? (
                <div className="py-8 text-center text-xs text-emerald-300 font-semibold flex flex-col items-center gap-2">
                  <CheckCircle2 className="h-7 w-7" />
                  Sin rebotes anómalos detectados en los últimos {chatterReport.window_sec} s.
                </div>
              ) : (
                <div className="space-y-1.5">
                  {chatterReport.alerts.map((f) => (
                    <div
                      key={f.id}
                      className={`py-2.5 px-3 flex flex-wrap items-center justify-between gap-2 text-xs rounded-lg border ${
                        f.active
                          ? 'border-rose-500/40 bg-rose-500/10'
                          : 'border-amber-500/30 bg-amber-500/5'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="font-bold text-white flex flex-wrap items-center gap-2">
                          <AlertTriangle className={`h-3.5 w-3.5 ${f.active ? 'text-rose-400' : 'text-amber-400'}`} />
                          <span>{f.tag}</span>
                          <span className="font-mono-ind text-sky-300">{f.address}</span>
                        </div>
                        <div className="text-[11px] text-slate-400">
                          {f.toggles} conmutaciones · ~{f.hz.toFixed(1)} Hz · último aviso{' '}
                          {f.last_detected_at ? new Date(f.last_detected_at).toLocaleString('es-ES') : '-'}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className={`rounded px-2 py-0.5 text-[10px] font-black ${
                          f.active ? 'bg-rose-600 text-white' : 'bg-amber-500 text-slate-950'
                        }`}>
                          {f.active ? 'SIGUE PASANDO' : 'HA PASADO'}
                        </span>
                        {!f.active && (
                          <button
                            type="button"
                            onClick={() => confirmChatteringAlert(f.id)}
                            className="min-h-[30px] rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 text-[10px] font-extrabold text-emerald-300 hover:bg-emerald-500/20"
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
        </div>
      )}
      {photoPreviewSignal && (
        <PhotoEvidenceModal
          signal={photoPreviewSignal}
          onClose={() => setPhotoPreviewId(null)}
        />
      )}
    </div>
  );
}

function AnalogTrendChart({ values }: { values: number[] }) {
  const width = 600;
  const height = 130;
  const pad = 14;
  const maxMa = 22;
  const minMa = 0;

  const yOf = (ma: number) =>
    height - pad - ((Math.max(minMa, Math.min(maxMa, ma)) - minMa) / (maxMa - minMa)) * (height - pad * 2);

  const points =
    values.length > 1
      ? values
          .map((v, i) => {
            const x = pad + (i / (values.length - 1)) * (width - pad * 2);
            return `${x.toFixed(1)},${yOf(v).toFixed(1)}`;
          })
          .join(' ')
      : '';

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
      <div className="flex justify-between text-[10px] font-mono-ind text-slate-500 mb-1">
        <span>TENDENCIA EN VIVO (0–22 mA)</span>
        <span>4 mA / 20 mA límites nominales</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-32">
        {/* Reference lines: 4 mA and 20 mA */}
        <line
          x1={pad}
          y1={yOf(20)}
          x2={width - pad}
          y2={yOf(20)}
          stroke="#f59e0b"
          strokeDasharray="5,5"
          strokeOpacity="0.45"
        />
        <line
          x1={pad}
          y1={yOf(4)}
          x2={width - pad}
          y2={yOf(4)}
          stroke="#f43f5e"
          strokeDasharray="5,5"
          strokeOpacity="0.5"
        />
        <line
          x1={pad}
          y1={yOf(12)}
          x2={width - pad}
          y2={yOf(12)}
          stroke="#475569"
          strokeDasharray="3,6"
          strokeOpacity="0.4"
        />
        {points && (
          <polyline
            fill="none"
            stroke="#a78bfa"
            strokeWidth="2.5"
            strokeLinejoin="round"
            strokeLinecap="round"
            points={points}
          />
        )}
      </svg>
    </div>
  );
}
