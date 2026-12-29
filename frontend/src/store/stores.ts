import { create } from 'zustand';
import { api } from '../api/client';
import type {
  DIEdgeEvent,
  LiveReading,
  PeerPresence,
  Project,
  SchematicDocument,
  Signal,
  WatchdogLease,
} from '../types';

export type AppTab = 'projects' | 'layout' | 'network_hw' | 'iocheck' | 'motion' | 'diagnostics' | 'reports' | 'help';
export type ProjectSubTab = 'list' | 'import' | 'verification';
export type NetworkSubTab = 'hardware' | 'network' | 'scanner' | 'topology' | 'fieldbus' | 'asi_analyzer';
export type MotionSubTab = 'actuators' | 'motors' | 'drives' | 'robots' | 'handshake';
export type DiagOnlineSubTab = 'interlocks' | 'watch' | 'trace' | 'opcua' | 'nc_chatter' | 'wiring';
export type ReportsSubTab = 'readiness' | 'summary' | 'elements' | 'checklist';
export type VerificationSubTab = 'files' | 'project';

interface ProjectState {
  projects: Project[];
  activeProjectId: number | null;
  signals: Signal[];
  schematics: SchematicDocument[];
  loading: boolean;
  error: string | null;
  fetchProjects: () => Promise<void>;
  setActiveProject: (projectId: number | null) => Promise<void>;
  fetchSignals: (projectId: number) => Promise<void>;
  fetchSchematics: (projectId: number) => Promise<void>;
  upsertLocalSignal: (sig: Signal) => void;
  loadDemo: () => Promise<Project>;
}

export const useProjectStore = create<ProjectState>((set, get) => ({
  projects: [],
  activeProjectId: null,
  signals: [],
  schematics: [],
  loading: false,
  error: null,

  fetchProjects: async () => {
    set({ loading: true, error: null });
    try {
      const projects = await api.listProjects();
      const current = get().activeProjectId;
      let nextId = current;
      if (!nextId || !projects.some((p) => p.id === nextId)) {
        nextId = projects.length > 0 ? projects[0].id : null;
      }
      set({ projects, activeProjectId: nextId, loading: false });
      if (nextId) {
        await Promise.all([get().fetchSignals(nextId), get().fetchSchematics(nextId)]);
      } else {
        set({ signals: [], schematics: [] });
      }
    } catch (e) {
      set({ loading: false, error: (e as Error).message });
    }
  },

  setActiveProject: async (projectId) => {
    set({ activeProjectId: projectId });
    if (projectId) {
      await Promise.all([get().fetchSignals(projectId), get().fetchSchematics(projectId)]);
    } else {
      set({ signals: [], schematics: [] });
    }
  },

  fetchSchematics: async (projectId) => {
    try {
      const schematics = await api.listSchematics(projectId);
      set({ schematics });
    } catch {
      set({ schematics: [] });
    }
  },

  fetchSignals: async (projectId) => {
    try {
      const signals = await api.listSignals(projectId);
      set({ signals });
      // Also update project counts in list
      set((s) => ({
        projects: s.projects.map((p) =>
          p.id === projectId
            ? {
                ...p,
                signal_count: signals.length,
                checked_count: signals.filter((sig) => sig.check_status !== 'PENDING').length,
              }
            : p,
        ),
      }));
    } catch (e) {
      set({ error: (e as Error).message });
    }
  },

  upsertLocalSignal: (sig) => {
    set((s) => {
      const next = s.signals.map((x) => (x.id === sig.id ? sig : x));
      return {
        signals: next,
        projects: s.projects.map((p) =>
          p.id === sig.project_id
            ? {
                ...p,
                signal_count: next.length,
                checked_count: next.filter((x) => x.check_status !== 'PENDING').length,
              }
            : p,
        ),
      };
    });
  },

  loadDemo: async () => {
    set({ loading: true, error: null });
    try {
      const proj = await api.loadDemoProject(false);
      await get().fetchProjects();
      await get().setActiveProject(proj.id);
      set({ loading: false });
      return proj;
    } catch (e) {
      set({ loading: false, error: (e as Error).message });
      throw e;
    }
  },
}));

const MAX_HISTORY = 80;

interface LiveState {
  connected: boolean;
  clientId: string | null;
  driverType: string;
  canSimulate: boolean;
  plcConnected: boolean;
  plcError: string | null;
  connectionMode: 'simulator' | 'plc' | 'disconnected';
  readings: Record<number, LiveReading>;
  analogHistory: Record<number, number[]>;
  lastEdge: DIEdgeEvent | null;
  recentEdges: DIEdgeEvent[];
  leases: WatchdogLease[];
  peers: PeerPresence[];
  setConnected: (connected: boolean) => void;
  applySnapshot: (payload: {
    client_id: string;
    driver_type: string;
    can_simulate: boolean;
    plc_connected?: boolean;
    plc_error?: string | null;
    connection_mode?: 'simulator' | 'plc' | 'disconnected';
    values: Record<string, LiveReading>;
    leases: WatchdogLease[];
    peers?: PeerPresence[];
  }) => void;
  applyDriverStatus: (payload: {
    driver_type: string;
    plc_connected: boolean;
    plc_error?: string | null;
    can_simulate: boolean;
    connection_mode: 'simulator' | 'plc' | 'disconnected';
  }) => void;
  applyValues: (values: Record<string, LiveReading>) => void;
  applyEdge: (edge: DIEdgeEvent) => void;
  clearLastEdge: () => void;
  setLeases: (leases: WatchdogLease[]) => void;
  setPeers: (peers: PeerPresence[]) => void;
  resetLive: () => void;
}

export const useLiveStore = create<LiveState>((set) => ({
  connected: false,
  clientId: null,
  driverType: 'mock',
  canSimulate: true,
  plcConnected: false,
  plcError: null,
  connectionMode: 'simulator',
  readings: {},
  analogHistory: {},
  lastEdge: null,
  recentEdges: [],
  leases: [],
  peers: [],

  setConnected: (connected) => set({ connected }),

  applySnapshot: (payload) => {
    const readings: Record<number, LiveReading> = {};
    const analogHistory: Record<number, number[]> = {};
    for (const [k, v] of Object.entries(payload.values)) {
      const id = Number(k);
      readings[id] = v;
      if ((v.io_type === 'AI' || v.io_type === 'AO') && v.ma_value !== null) {
        analogHistory[id] = [v.ma_value];
      }
    }
    set({
      connected: true,
      clientId: payload.client_id,
      driverType: payload.driver_type,
      canSimulate: payload.can_simulate,
      plcConnected: payload.plc_connected ?? (payload.driver_type === 'mock'),
      plcError: payload.plc_error ?? null,
      connectionMode: payload.connection_mode ?? (payload.driver_type === 'mock' ? 'simulator' : 'plc'),
      readings,
      analogHistory,
      leases: payload.leases || [],
      peers: payload.peers || [],
    });
  },

  applyDriverStatus: (payload) =>
    set({
      driverType: payload.driver_type,
      plcConnected: payload.plc_connected,
      plcError: payload.plc_error ?? null,
      canSimulate: payload.can_simulate,
      connectionMode: payload.connection_mode,
    }),

  applyValues: (values) =>
    set((state) => {
      const readings = { ...state.readings };
      const analogHistory = { ...state.analogHistory };
      const isSameReading = (previous: LiveReading | undefined, next: LiveReading) => {
        if (!previous) return false;
        return (
          previous.signal_id === next.signal_id &&
          previous.io_type === next.io_type &&
          previous.raw_value === next.raw_value &&
          previous.bool_value === next.bool_value &&
          (previous.plc_bool_value ?? null) === (next.plc_bool_value ?? null) &&
          previous.eng_value === next.eng_value &&
          previous.ma_value === next.ma_value &&
          previous.percent === next.percent &&
          previous.fault === next.fault
        );
      };
      let changed = false;
      for (const [k, v] of Object.entries(values)) {
        const id = Number(k);
        const previous = state.readings[id];
        if (isSameReading(previous, v)) continue;
        changed = true;
        readings[id] = v;
        if ((v.io_type === 'AI' || v.io_type === 'AO') && v.ma_value !== null && previous?.ma_value !== v.ma_value) {
          const prev = analogHistory[id] || [];
          const next = prev.length >= MAX_HISTORY ? [...prev.slice(prev.length - MAX_HISTORY + 1), v.ma_value] : [...prev, v.ma_value];
          analogHistory[id] = next;
        }
      }
      return changed ? { readings, analogHistory } : state;
    }),

  applyEdge: (edge) =>
    set((state) => ({
      lastEdge: edge,
      recentEdges: [edge, ...state.recentEdges].slice(0, 20),
    })),

  clearLastEdge: () => set({ lastEdge: null }),

  setLeases: (leases) => set({ leases }),
  setPeers: (peers) => set({ peers }),

  resetLive: () =>
    set({
      connected: false,
      clientId: null,
      readings: {},
      analogHistory: {},
      lastEdge: null,
      recentEdges: [],
      leases: [],
      peers: [],
    }),
}));

interface SchematicViewerState {
  open: boolean;
  query: string;
  wireNumber: string;
  busType: string;
  busNode: string;
  docId?: number;
  page?: number;
}

export type AppTheme = 'dark' | 'light';

function loadInitialTheme(): AppTheme {
  try {
    return window.localStorage.getItem('signalcopilot_theme') === 'light' ? 'light' : 'dark';
  } catch {
    return 'dark';
  }
}

export type AppLanguage = 'es' | 'en';

export function loadInitialLanguage(): AppLanguage {
  try {
    return window.localStorage.getItem('signalcopilot_language') === 'en' ? 'en' : 'es';
  } catch {
    return 'es';
  }
}

export function applyThemeToDocument(theme: AppTheme): void {
  const root = document.documentElement;
  root.classList.toggle('light', theme === 'light');
  root.classList.toggle('dark', theme === 'dark');
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute('content', theme === 'light' ? '#f8fafc' : '#0f172a');
  }
}

function loadInitialSourceIp(): string {
  try {
    return window.localStorage.getItem('signalcopilot_source_ip') || '';
  } catch {
    return '';
  }
}

function loadInitialTechnician(): string {
  try {
    return window.localStorage.getItem('signalcopilot_technician') || '';
  } catch {
    return '';
  }
}

function initialActiveTab(): AppTab {
  try {
    // On phones the app is a remote testing tool: skip the project/file hub.
    if (window.matchMedia('(max-width: 767px)').matches) return 'iocheck';
  } catch {
    // Ignore environments without matchMedia.
  }
  return 'projects';
}

interface UiState {
  activeTab: AppTab;
  projectSubTab: ProjectSubTab;
  networkSubTab: NetworkSubTab;
  motionSubTab: MotionSubTab;
  diagSubTab: DiagOnlineSubTab;
  reportsSubTab: ReportsSubTab;
  verificationSubTab: VerificationSubTab;
  technicianName: string;
  theme: AppTheme;
  language: AppLanguage;
  soundEnabled: boolean;
  mockDrawerOpen: boolean;
  qrModalOpen: boolean;
  helpModalOpen: boolean;
  selectedSourceIp: string;
  expectedDiId: number | null;
  schematicViewer: SchematicViewerState;
  toast: { message: string; kind: 'info' | 'ok' | 'warn' | 'error' } | null;
  setActiveTab: (tab: AppTab) => void;
  setProjectSubTab: (sub: ProjectSubTab) => void;
  setNetworkSubTab: (sub: NetworkSubTab) => void;
  setMotionSubTab: (sub: MotionSubTab) => void;
  setDiagSubTab: (sub: DiagOnlineSubTab) => void;
  setReportsSubTab: (sub: ReportsSubTab) => void;
  setVerificationSubTab: (sub: VerificationSubTab) => void;
  setTechnicianName: (name: string) => void;
  setTheme: (theme: AppTheme) => void;
  toggleTheme: () => void;
  setLanguage: (language: AppLanguage) => void;
  setSoundEnabled: (val: boolean) => void;
  setMockDrawerOpen: (val: boolean) => void;
  setQrModalOpen: (val: boolean) => void;
  setHelpModalOpen: (val: boolean) => void;
  setSelectedSourceIp: (ip: string) => void;
  setExpectedDiId: (id: number | null) => void;
  openSchematicViewer: (opts?: Partial<Omit<SchematicViewerState, 'open'>>) => void;
  closeSchematicViewer: () => void;
  showToast: (message: string, kind?: 'info' | 'ok' | 'warn' | 'error') => void;
  clearToast: () => void;
}

export const useUiStore = create<UiState>((set) => ({
  activeTab: initialActiveTab(),
  projectSubTab: 'list',
  networkSubTab: 'hardware',
  motionSubTab: 'actuators',
  diagSubTab: 'interlocks',
  reportsSubTab: 'readiness',
  verificationSubTab: 'files',
  technicianName: loadInitialTechnician(),
  theme: loadInitialTheme(),
  language: loadInitialLanguage(),
  soundEnabled: true,
  mockDrawerOpen: false,
  qrModalOpen: false,
  helpModalOpen: false,
  selectedSourceIp: loadInitialSourceIp(),
  expectedDiId: null,
  schematicViewer: { open: false, query: '', wireNumber: '', busType: '', busNode: '' },
  toast: null,
  setActiveTab: (activeTab) => set({ activeTab }),
  setProjectSubTab: (projectSubTab) => set({ projectSubTab }),
  setNetworkSubTab: (networkSubTab) => set({ networkSubTab }),
  setMotionSubTab: (motionSubTab) => set({ motionSubTab }),
  setDiagSubTab: (diagSubTab) => set({ diagSubTab }),
  setReportsSubTab: (reportsSubTab) => set({ reportsSubTab }),
  setVerificationSubTab: (verificationSubTab) => set({ verificationSubTab }),
  setTechnicianName: (technicianName) => {
    const clean = technicianName.trim().slice(0, 60);
    try {
      window.localStorage.setItem('signalcopilot_technician', clean);
    } catch {
      // ignore storage errors
    }
    set({ technicianName: clean });
  },
  setTheme: (theme) => {
    try {
      window.localStorage.setItem('signalcopilot_theme', theme);
    } catch {
      // Ignore storage errors
    }
    applyThemeToDocument(theme);
    set({ theme });
  },
  toggleTheme: () =>
    set((s) => {
      const next: AppTheme = s.theme === 'dark' ? 'light' : 'dark';
      try {
        window.localStorage.setItem('signalcopilot_theme', next);
      } catch {
        // Ignore storage errors
      }
      applyThemeToDocument(next);
      return { theme: next };
    }),
  setLanguage: (language) => {
    try {
      window.localStorage.setItem('signalcopilot_language', language);
    } catch {
      // Ignore storage errors
    }
    document.documentElement.lang = language;
    set({ language });
  },
  setSoundEnabled: (soundEnabled) => set({ soundEnabled }),
  setMockDrawerOpen: (mockDrawerOpen) => set({ mockDrawerOpen }),
  setQrModalOpen: (qrModalOpen) => set({ qrModalOpen }),
  setHelpModalOpen: (helpModalOpen) => set({ helpModalOpen }),
  setSelectedSourceIp: (selectedSourceIp) => {
    try {
      window.localStorage.setItem('signalcopilot_source_ip', selectedSourceIp);
    } catch {
      // Ignore storage errors
    }
    set({ selectedSourceIp });
  },
  setExpectedDiId: (expectedDiId) => set({ expectedDiId }),
  openSchematicViewer: (opts = {}) =>
    set({
      schematicViewer: {
        open: true,
        query: opts.query || '',
        wireNumber: opts.wireNumber || '',
        busType: opts.busType || '',
        busNode: opts.busNode || '',
        docId: opts.docId,
        page: opts.page,
      },
    }),
  closeSchematicViewer: () =>
    set((s) => ({ schematicViewer: { ...s.schematicViewer, open: false } })),
  showToast: (message, kind = 'info') => {
    set({ toast: { message, kind } });
    window.setTimeout(() => {
      set((s) => (s.toast?.message === message ? { toast: null } : s));
    }, 3500);
  },
  clearToast: () => set({ toast: null }),
}));
