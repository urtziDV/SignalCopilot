import type {
  ActuatorItem,
  AuditReport,
  ChatteringReport,
  CheckStatus,
  ConnectionTestResult,
  DriverType,
  FieldbusDiagnostics,
  ImportPreview,
  InterlockEvalResult,
  InterlockTreeItem,
  MockSimState,
  NCRestReport,
  NetworkInfo,
  Project,
  ProjectSummary,
  ResumenCommitResponse,
  ResumenPreview,
  SampleFileInfo,
  Signal,
  VendorType,
} from '../types';

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  getNetworkInfo: () => request<NetworkInfo>('/api/system/network-info'),

  // Projects
  listProjects: () => request<Project[]>('/api/projects'),
  createProject: (payload: {
    name: string;
    description?: string;
    customer?: string;
    machine_code?: string;
    connection?: {
      name?: string;
      driver_type: DriverType;
      vendor: VendorType;
      host?: string;
      port?: number;
      rack?: number;
      slot?: number;
      endpoint_url?: string;
    };
  }) =>
    request<Project>('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  loadDemoProject: (forceNew = false) =>
    request<Project>(`/api/projects/demo?force_new=${forceNew ? 'true' : 'false'}`, {
      method: 'POST',
    }),
  deleteProject: (projectId: number) =>
    request<void>(`/api/projects/${projectId}`, { method: 'DELETE' }),
  upsertConnection: (
    projectId: number,
    payload: {
      name: string;
      driver_type: DriverType;
      vendor: VendorType;
      host: string;
      port: number;
      rack: number;
      slot: number;
      endpoint_url: string;
      is_active?: boolean;
    },
  ) =>
    request(`/api/projects/${projectId}/connections`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Signals
  listSignals: (projectId: number) => request<Signal[]>(`/api/projects/${projectId}/signals`),
  checkSignal: (
    signalId: number,
    payload: {
      check_status: CheckStatus;
      notes?: string;
      crossed_with_tag?: string | null;
      also_mark_other_id?: number | null;
    },
  ) =>
    request<Signal>(`/api/signals/${signalId}/check`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  uploadSignalPhoto: (signalId: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<Signal>(`/api/signals/${signalId}/photo`, { method: 'POST', body: fd });
  },

  // Import
  listSamples: () => request<SampleFileInfo[]>('/api/import/samples'),
  fetchSampleAsFile: async (filename: string): Promise<File> => {
    const res = await fetch(`/api/import/samples/${encodeURIComponent(filename)}`);
    if (!res.ok) throw new Error('No se pudo cargar la plantilla');
    const blob = await res.blob();
    return new File([blob], filename, { type: blob.type || 'application/octet-stream' });
  },
  previewImport: (projectId: number, file: File, sheetName?: string) => {
    const fd = new FormData();
    fd.append('file', file);
    if (sheetName) fd.append('sheet_name', sheetName);
    return request<ImportPreview>(`/api/projects/${projectId}/import/preview`, {
      method: 'POST',
      body: fd,
    });
  },
  commitImport: (
    projectId: number,
    file: File,
    mapping: Record<string, string | null>,
    vendor: VendorType,
    mode: 'merge' | 'replace',
    sheetName?: string,
  ) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('mapping_json', JSON.stringify(mapping));
    fd.append('vendor', vendor);
    fd.append('mode', mode);
    if (sheetName) fd.append('sheet_name', sheetName);
    return request<{
      imported: number;
      updated: number;
      skipped: number;
      total_project_signals: number;
      warnings: string[];
    }>(`/api/projects/${projectId}/import/commit`, { method: 'POST', body: fd });
  },
  previewResumenImport: (projectId: number, file: File, includeSpares = false) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('include_spares', includeSpares ? 'true' : 'false');
    return request<ResumenPreview>(`/api/projects/${projectId}/import/resumen/preview`, {
      method: 'POST',
      body: fd,
    });
  },
  commitResumenImport: (
    projectId: number,
    file: File,
    opts: {
      includeSpares: boolean;
      importTestStatus: boolean;
      updatePlcConnection: boolean;
      mode: 'merge' | 'replace';
    },
  ) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('include_spares', opts.includeSpares ? 'true' : 'false');
    fd.append('import_test_status', opts.importTestStatus ? 'true' : 'false');
    fd.append('update_plc_connection', opts.updatePlcConnection ? 'true' : 'false');
    fd.append('mode', opts.mode);
    return request<ResumenCommitResponse>(`/api/projects/${projectId}/import/resumen/commit`, {
      method: 'POST',
      body: fd,
    });
  },

  // I/O Control
  doPulse: (projectId: number, signalId: number, durationSec: number) =>
    request(`/api/projects/${projectId}/do/${signalId}/pulse`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ duration_sec: durationSec }),
    }),
  doHold: (projectId: number, signalId: number, clientId: string) =>
    request(`/api/projects/${projectId}/do/${signalId}/hold`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ client_id: clientId }),
    }),
  doRelease: (projectId: number, signalId: number) =>
    request(`/api/projects/${projectId}/do/${signalId}/release`, { method: 'POST' }),
  stopAllDo: (projectId: number) =>
    request<{ status: string; count: number }>(`/api/projects/${projectId}/do/stop-all`, {
      method: 'POST',
    }),
  aoWrite: (projectId: number, signalId: number, mode: 'raw' | 'ma' | 'eng' | 'percent', value: number) =>
    request(`/api/projects/${projectId}/ao/${signalId}/write`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode, value }),
    }),
  captureLinearity: (signalId: number, point: 0 | 50 | 100, measuredEng: number, note?: string) =>
    request<Signal>(`/api/signals/${signalId}/linearity`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ point, measured_eng: measuredEng, note }),
    }),

  // Mock simulator
  getMockState: (projectId: number) => request<MockSimState>(`/api/projects/${projectId}/mock/state`),
  mockDI: (
    projectId: number,
    signalId: number,
    payload: { action: 'set' | 'toggle' | 'pulse'; value?: boolean; duration_sec?: number },
  ) =>
    request(`/api/projects/${projectId}/mock/di/${signalId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  mockSetCrossWire: (projectId: number, sourceSignalId: number, targetSignalId: number) =>
    request<MockSimState>(`/api/projects/${projectId}/mock/cross-wire`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_signal_id: sourceSignalId, target_signal_id: targetSignalId }),
    }),
  mockClearCrossWire: (projectId: number, sourceId: number) =>
    request<MockSimState>(`/api/projects/${projectId}/mock/cross-wire/${sourceId}`, {
      method: 'DELETE',
    }),
  mockChattering: (projectId: number, signalId: number, enabled: boolean, hz = 4.0) =>
    request<MockSimState>(`/api/projects/${projectId}/mock/chattering`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ signal_id: signalId, enabled, hz }),
    }),
  mockAnalog: (
    projectId: number,
    signalId: number,
    payload: { mode: 'raw' | 'ma' | 'eng' | 'preset'; value?: number; preset?: string },
  ) =>
    request(`/api/projects/${projectId}/mock/analog/${signalId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  mockNoise: (projectId: number, enabled: boolean) =>
    request<MockSimState>(`/api/projects/${projectId}/mock/noise`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled }),
    }),
  mockCylinder: (
    projectId: number,
    payload: {
      do_extend_id: number;
      di_retracted_id: number;
      di_extended_id: number;
      travel_time_sec: number;
      inverted_sensors: boolean;
    },
  ) =>
    request<MockSimState>(`/api/projects/${projectId}/mock/cylinder`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Reports
  getSummary: (projectId: number) => request<ProjectSummary>(`/api/projects/${projectId}/summary`),
  excelReportUrl: (projectId: number) => `/api/projects/${projectId}/reports/excel`,
  pdfReportUrl: (projectId: number) => `/api/projects/${projectId}/reports/pdf`,

  // Phase 2: Connection test & reconnect
  testConnection: (projectId: number) =>
    request<ConnectionTestResult>(`/api/projects/${projectId}/connection/test`, { method: 'POST' }),
  reconnectDriver: (projectId: number) =>
    request(`/api/projects/${projectId}/connection/reconnect`, { method: 'POST' }),

  // Mock ASi & IO-Link controls
  mockAsiSlave: (projectId: number, master: string, node: string, status: string) =>
    request<MockSimState>(`/api/projects/${projectId}/mock/asi/slave`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ master, node, status }),
    }),
  mockAsiAddrZero: (projectId: number, detected: boolean) =>
    request<MockSimState>(`/api/projects/${projectId}/mock/asi/address-zero`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ detected }),
    }),
  mockIOLinkPort: (projectId: number, master: string, port: string, status: string, eventText = '') =>
    request<MockSimState>(`/api/projects/${projectId}/mock/iolink/port`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ master, port, status, event_text: eventText }),
    }),

  // Phase 3: Diagnostics
  getNCRest: (projectId: number) =>
    request<NCRestReport>(`/api/projects/${projectId}/diagnostics/nc-rest`),
  getChattering: (projectId: number) =>
    request<ChatteringReport>(`/api/projects/${projectId}/diagnostics/chattering`),
  getFieldbusDiag: (projectId: number) =>
    request<FieldbusDiagnostics>(`/api/projects/${projectId}/diagnostics/fieldbus`),
  listActuators: (projectId: number) =>
    request<ActuatorItem[]>(`/api/projects/${projectId}/diagnostics/actuators`),
  createActuator: (
    projectId: number,
    payload: {
      name: string;
      actuator_type: 'cylinder_single' | 'cylinder_double';
      do_extend_id: number;
      do_retract_id?: number | null;
      di_retracted_id?: number | null;
      di_extended_id?: number | null;
      timeout_sec?: number;
    },
  ) =>
    request<ActuatorItem>(`/api/projects/${projectId}/diagnostics/actuators`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteActuator: (projectId: number, actuatorId: number) =>
    request<void>(`/api/projects/${projectId}/diagnostics/actuators/${actuatorId}`, { method: 'DELETE' }),
  testActuator: (projectId: number, actuatorId: number) =>
    request<ActuatorItem>(`/api/projects/${projectId}/diagnostics/actuators/${actuatorId}/test`, {
      method: 'POST',
    }),
  listInterlocks: (projectId: number) =>
    request<InterlockTreeItem[]>(`/api/projects/${projectId}/diagnostics/interlocks`),
  createInterlock: (projectId: number, payload: { name: string; description?: string; tree: Record<string, unknown> }) =>
    request<InterlockTreeItem>(`/api/projects/${projectId}/diagnostics/interlocks`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteInterlock: (projectId: number, treeId: number) =>
    request<void>(`/api/projects/${projectId}/diagnostics/interlocks/${treeId}`, { method: 'DELETE' }),
  evaluateInterlock: (projectId: number, treeId: number) =>
    request<InterlockEvalResult>(`/api/projects/${projectId}/diagnostics/interlocks/${treeId}/evaluate`),

  // Phase 4: Offline Audit
  listAuditSamples: () => request<SampleFileInfo[]>('/api/audit/samples'),
  fetchAuditSampleAsFile: async (filename: string): Promise<File> => {
    const res = await fetch(`/api/audit/samples/${encodeURIComponent(filename)}`);
    if (!res.ok) throw new Error('No se pudo cargar la plantilla de auditoría');
    const blob = await res.blob();
    return new File([blob], filename, { type: blob.type || 'application/octet-stream' });
  },
  runXmlAudit: (projectId: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<AuditReport>(`/api/projects/${projectId}/audit/xml`, { method: 'POST', body: fd });
  },
  runEplanAudit: (projectId: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<AuditReport>(`/api/projects/${projectId}/audit/eplan`, { method: 'POST', body: fd });
  },
  listAuditHistory: (projectId: number) =>
    request<AuditReport[]>(`/api/projects/${projectId}/audit/history`),
};
