import type {
  ActuatorItem,
  AuditReport,
  AutodetectPlcResult,
  ChatteringReport,
  CheckStatus,
  ChecklistItem,
  ChecklistResponse,
  ChecklistStatus,
  ConnectionTestResult,
  ConsistencyResponse,
  ElementsResponse,
  DeviceCategory,
  DriveAsset,
  DriveDetectionResponse,
  ElementAsset,
  PlcIn2ValuesResponse,
  DriveCategory,
  DriveFaultEntry,
  DriveFaultIntervention,
  DriveFaultMeta,
  DrivePlaybook,
  DriveSizingResult,
  DriveStatus,
  DriveVendor,
  DriverType,
  EthercatScanResponse,
  FieldbusDiagnostics,
  HardwareConfigResponse,
  PemReadinessResponse,
  ImportPreview,
  AsiAnalyzerResponse,
  InterlockEvalResult,
  InterlockTreeItem,
  LayoutImportResponse,
  LayoutResponse,
  IpScanResponse,
  MockSimState,
  NCRestReport,
  NetworkAdapter,
  NetworkCapabilities,
  NetworkDevice,
  NetworkDevicesResponse,
  NetworkInfo,
  OpcUaBrowseResponse,
  ProfinetScanResponse,
  Project,
  ProjectSummary,
  ResumenCommitResponse,
  ResumenPreview,
  RobotAsset,
  RobotBackupPreview,
  RobotBackupSample,
  RobotBrandTemplate,
  RobotLiveResponse,
  RobotVariable,
  SampleFileInfo,
  SchematicDocument,
  SchematicMatch,
  Signal,
  TopologyScanResponse,
  UpdateStatus,
  VendorType,
  WatchItem,
  WiringCheckResponse,
} from '../types';

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, { cache: 'no-store', ...init });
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
  listNetworkAdapters: () => request<{ adapters: NetworkAdapter[] }>('/api/system/network-adapters'),
  autodetectPlc: (payload: {
    host: string;
    vendor_hint?: string;
    source_ip?: string;
    timeout_ms?: number;
    preferred_driver?: string;
  }) =>
    request<AutodetectPlcResult>('/api/system/autodetect-plc', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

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
      username?: string;
      password?: string;
    };
  }) =>
    request<Project>('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateProject: (
    projectId: number,
    payload: { name?: string; description?: string; customer?: string; machine_code?: string },
  ) =>
    request<Project>(`/api/projects/${projectId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  loadDemoProject: (forceNew = false) =>
    request<Project>(`/api/projects/demo?force_new=${forceNew ? 'true' : 'false'}`, {
      method: 'POST',
    }),
  deleteProject: (projectId: number) =>
    request<void>(`/api/projects/${projectId}`, { method: 'DELETE' }),
  exportProjectZipUrl: (projectId: number) => `/api/projects/${projectId}/export-zip`,
  importProjectZip: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<Project>('/api/projects/import-zip', { method: 'POST', body: fd });
  },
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
      username?: string;
      password?: string;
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
      checked_by?: string;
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
  previewResumenImport: (
    projectId: number,
    file: File,
    includeSpares = false,
    includeIntralogistics = true,
    includeIoIntra = false,
  ) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('include_spares', includeSpares ? 'true' : 'false');
    fd.append('include_intralogistics', includeIntralogistics ? 'true' : 'false');
    fd.append('include_io_intra', includeIoIntra ? 'true' : 'false');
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
      includeIntralogistics?: boolean;
      includeIoIntra?: boolean;
      importTestStatus: boolean;
      updatePlcConnection: boolean;
      mode: 'merge' | 'replace';
    },
  ) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('include_spares', opts.includeSpares ? 'true' : 'false');
    fd.append('include_intralogistics', opts.includeIntralogistics === false ? 'false' : 'true');
    fd.append('include_io_intra', opts.includeIoIntra ? 'true' : 'false');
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
  getPemReadiness: (projectId: number) => request<PemReadinessResponse>(`/api/projects/${projectId}/readiness`),
  excelReportUrl: (projectId: number) => `/api/projects/${projectId}/reports/excel`,
  pdfReportUrl: (projectId: number) => `/api/projects/${projectId}/reports/pdf`,
  asBuiltExcelUrl: (projectId: number) => `/api/projects/${projectId}/reports/as-built-excel`,

  // OPC UA Node Browser
  browseOpcUa: (projectId: number, nodeId = 'i=85', simulate = false) =>
    request<OpcUaBrowseResponse>(
      `/api/projects/${projectId}/opcua/browse?node_id=${encodeURIComponent(nodeId)}&simulate=${simulate ? 'true' : 'false'}`,
    ),
  browsePlcDb: (projectId: number, nodeId = 'ns=3;s="PLC"', simulate = false) =>
    request<OpcUaBrowseResponse>(
      `/api/projects/${projectId}/opcua/browse?node_id=${encodeURIComponent(nodeId)}&simulate=${simulate ? 'true' : 'false'}&allow_shadow=true`,
    ),

  // Element inventory and PEM progress
  listElements: (projectId: number) => request<ElementsResponse>(`/api/projects/${projectId}/elements`),
  updateElement: (
    elementId: number,
    payload: { test_io?: boolean | null; test_prog?: boolean | null; test_hmi?: boolean | null },
  ) =>
    request<ElementAsset>(`/api/elements/${elementId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // RESUMEN <-> schematic consistency checker
  checkConsistency: (projectId: number) =>
    request<ConsistencyResponse>(`/api/projects/${projectId}/consistency/check`),

  // PLC.IN2 viewer
  getPlcIn2Values: (projectId: number, start = 1, end = 248) =>
    request<PlcIn2ValuesResponse>(
      `/api/projects/${projectId}/plc-in2/values?start=${start}&end=${end}`,
    ),

  // Phase 2: Connection test & reconnect
  testConnection: (
    projectId: number,
    payload?: {
      driver_type?: string;
      vendor?: string;
      host?: string;
      port?: number;
      rack?: number;
      slot?: number;
      endpoint_url?: string;
      username?: string;
      password?: string;
    },
  ) =>
    request<ConnectionTestResult>(`/api/projects/${projectId}/connection/test`, {
      method: 'POST',
      ...(payload
        ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }
        : {}),
    }),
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
  confirmChatteringAlert: (projectId: number, alertId: number) =>
    request<void>(`/api/projects/${projectId}/diagnostics/chattering/alerts/${alertId}`, {
      method: 'DELETE',
    }),
  getFieldbusDiag: (projectId: number) =>
    request<FieldbusDiagnostics>(`/api/projects/${projectId}/diagnostics/fieldbus`),
  getHardwareConfig: (projectId: number) =>
    request<HardwareConfigResponse>(`/api/projects/${projectId}/diagnostics/hardware`),
  setHardwareDesignation: (projectId: number, moduleKey: string, designation: string) =>
    request<{ module_key: string; designation: string }>(
      `/api/projects/${projectId}/diagnostics/hardware/designation`,
      {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ module_key: moduleKey, designation }),
      },
    ),
  mockHwFault: (projectId: number, moduleKey: string, fault: string | null) =>
    request<MockSimState>(`/api/projects/${projectId}/mock/hw-fault`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ module_key: moduleKey, fault }),
    }),
  listActuators: (projectId: number) =>
    request<ActuatorItem[]>(`/api/projects/${projectId}/diagnostics/actuators`),
  syncActuators: (projectId: number) =>
    request<{ added: number; total: number; actuators: ActuatorItem[] }>(
      `/api/projects/${projectId}/diagnostics/actuators/sync`,
      { method: 'POST' },
    ),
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
  updateActuator: (
    projectId: number,
    actuatorId: number,
    payload: Partial<{ name: string; plc_ref: string; timeout_sec: number }>,
  ) =>
    request<ActuatorItem>(`/api/projects/${projectId}/diagnostics/actuators/${actuatorId}`, {
      method: 'PATCH',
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
  updateInterlock: (
    projectId: number,
    treeId: number,
    payload: { name?: string; description?: string; tree?: Record<string, unknown> },
  ) =>
    request<InterlockTreeItem>(`/api/projects/${projectId}/diagnostics/interlocks/${treeId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteInterlock: (projectId: number, treeId: number) =>
    request<void>(`/api/projects/${projectId}/diagnostics/interlocks/${treeId}`, { method: 'DELETE' }),
  autoGenerateInterlock: (projectId: number) =>
    request<InterlockTreeItem & { condition_count: number }>(
      `/api/projects/${projectId}/diagnostics/interlocks/auto-generate`,
      { method: 'POST' },
    ),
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
  runSeePdfAudit: (projectId: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<AuditReport>(`/api/projects/${projectId}/audit/see-pdf`, { method: 'POST', body: fd });
  },
  runSeePdfAuditExisting: (projectId: number, docId: number) =>
    request<AuditReport>(`/api/projects/${projectId}/audit/see-pdf/existing?doc_id=${docId}`, {
      method: 'POST',
    }),
  listAuditHistory: (projectId: number) =>
    request<AuditReport[]>(`/api/projects/${projectId}/audit/history`),

  // Drives (Servos & VFDs)
  listDrives: (projectId: number) => request<DriveAsset[]>(`/api/projects/${projectId}/drives`),
  createDrive: (
    projectId: number,
    payload: {
      tag: string;
      name: string;
      drive_category: DriveCategory;
      vendor: DriveVendor;
      model: string;
      reference?: string;
      ip_address?: string;
      motor_power_kw?: number;
      rated_torque_nm?: number;
      peak_torque_nm?: number;
      rated_rpm?: number;
      motor_inertia_kgcm2?: number;
      load_inertia_kgcm2?: number;
      gear_ratio?: number;
      load_torque_nm?: number;
      accel_time_sec?: number;
      vertical_axis?: boolean;
    },
  ) =>
    request<DriveAsset>(`/api/projects/${projectId}/drives`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getDriveDetection: (projectId: number) =>
    request<DriveDetectionResponse>(`/api/projects/${projectId}/drives/detection`),
  updateDrive: (
    driveId: number,
    payload: Partial<{
      name: string;
      model: string;
      reference: string;
      ip_address: string;
      motor_power_kw: number;
      rated_torque_nm: number;
      peak_torque_nm: number;
      rated_rpm: number;
      motor_inertia_kgcm2: number;
      load_inertia_kgcm2: number;
      gear_ratio: number;
      load_torque_nm: number;
      accel_time_sec: number;
      vertical_axis: boolean;
      commissioning_status: DriveStatus;
      rated_current_a: number | null;
      measured_current_a: number | null;
      rotation_status: 'PENDING' | 'OK' | 'INVERTED';
      brake_ok: boolean | null;
      thermal_ok: boolean | null;
      motor_notes: string;
      checklist: Record<string, boolean>;
      notes: string;
    }>,
  ) =>
    request<DriveAsset>(`/api/drives/${driveId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteDrive: (driveId: number) =>
    request<void>(`/api/drives/${driveId}`, { method: 'DELETE' }),
  evaluateSizing: (payload: {
    motor_power_kw: number;
    rated_torque_nm: number;
    peak_torque_nm: number;
    rated_rpm: number;
    motor_inertia_kgcm2: number;
    load_inertia_kgcm2: number;
    gear_ratio: number;
    load_torque_nm: number;
    accel_time_sec: number;
    vertical_axis: boolean;
  }) =>
    request<DriveSizingResult>('/api/drives/sizing/evaluate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getDrivePlaybook: (category: DriveCategory, vendor: DriveVendor, model = '') =>
    request<DrivePlaybook>(
      `/api/drives/playbook?category=${encodeURIComponent(category)}&vendor=${encodeURIComponent(vendor)}&model=${encodeURIComponent(model)}`,
    ),
  searchDriveFaults: (q = '', vendor = '', category = '', family = '', eventType = '') =>
    request<DriveFaultEntry[]>(
      `/api/drives/faults?q=${encodeURIComponent(q)}&vendor=${encodeURIComponent(vendor)}&category=${encodeURIComponent(category)}&family=${encodeURIComponent(family)}&event_type=${encodeURIComponent(eventType)}`,
    ),
  getDriveFaultMeta: () => request<DriveFaultMeta>('/api/drives/faults/meta'),
  listDriveInterventions: (projectId: number, driveId?: number | null, faultId = '') => {
    const params = new URLSearchParams();
    if (driveId !== undefined && driveId !== null) params.set('drive_id', String(driveId));
    if (faultId) params.set('fault_id', faultId);
    const suffix = params.toString() ? `?${params.toString()}` : '';
    return request<DriveFaultIntervention[]>(`/api/projects/${projectId}/drive-interventions${suffix}`);
  },
  createDriveIntervention: (
    projectId: number,
    payload: {
      drive_id?: number | null;
      fault_id: string;
      checks: string[];
      resolution: string;
      notes: string;
      technician: string;
      resolved: boolean;
    },
  ) =>
    request<DriveFaultIntervention>(`/api/projects/${projectId}/drive-interventions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateDriveIntervention: (
    interventionId: number,
    payload: { checks?: string[]; resolution?: string; notes?: string; technician?: string; resolved?: boolean },
  ) =>
    request<DriveFaultIntervention>(`/api/drive-interventions/${interventionId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteDriveIntervention: (interventionId: number) =>
    request<void>(`/api/drive-interventions/${interventionId}`, { method: 'DELETE' }),

  // Schematics (PDF indexer & viewer)
  listSchematics: (projectId: number) =>
    request<SchematicDocument[]>(`/api/projects/${projectId}/schematics`),
  uploadSchematic: (projectId: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<SchematicDocument>(`/api/projects/${projectId}/schematics`, {
      method: 'POST',
      body: fd,
    });
  },
  deleteSchematic: (docId: number) =>
    request<{ deleted: boolean; id: number }>(`/api/schematics/${docId}`, { method: 'DELETE' }),
  listSchematicBookmarks: (docId: number, q = '', limit = 150) =>
    request<SchematicMatch[]>(
      `/api/schematics/${docId}/bookmarks?q=${encodeURIComponent(q)}&limit=${limit}`,
    ),
  lookupSchematics: (
    projectId: number,
    opts: { q?: string; wireNumber?: string; busType?: string; busNode?: string; limit?: number },
  ) => {
    const params = new URLSearchParams();
    if (opts.q) params.set('q', opts.q);
    if (opts.wireNumber) params.set('wire_number', opts.wireNumber);
    if (opts.busType) params.set('bus_type', opts.busType);
    if (opts.busNode) params.set('bus_node', opts.busNode);
    if (opts.limit) params.set('limit', String(opts.limit));
    return request<SchematicMatch[]>(`/api/projects/${projectId}/schematics/lookup?${params.toString()}`);
  },

  // Updates (GitHub Releases)
  getUpdateStatus: () => request<UpdateStatus>('/api/updates/status'),
  checkUpdates: (force = false) =>
    request<UpdateStatus>(`/api/updates/check?force=${force ? 'true' : 'false'}`),
  downloadUpdate: () => request<UpdateStatus>('/api/updates/download', { method: 'POST' }),
  applyUpdate: () => request<UpdateStatus>('/api/updates/apply', { method: 'POST' }),

  // Connection Mode Switcher (Simulator / Real PLC / Disconnect)
  setConnectionMode: (projectId: number, mode: 'simulator' | 'plc' | 'disconnect') =>
    request<{
      project_id: number;
      mode: 'simulator' | 'plc' | 'disconnected';
      driver_type: string;
      plc_connected: boolean;
      plc_error: string | null;
      can_simulate: boolean;
    }>(`/api/projects/${projectId}/connection/mode`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode }),
    }),

  // Network Device Connectivity Checker
  listNetworkDevices: (projectId: number) =>
    request<NetworkDevicesResponse>(`/api/projects/${projectId}/network/devices`),
  createNetworkDevice: (
    projectId: number,
    payload: {
      tag?: string;
      name?: string;
      category: DeviceCategory;
      vendor?: string;
      model?: string;
      ip_address: string;
      tcp_port?: number | null;
      notes?: string;
    },
  ) =>
    request<NetworkDevice>(`/api/projects/${projectId}/network/devices`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateNetworkDevice: (
    projectId: number,
    deviceId: number,
    payload: Partial<{
      tag: string;
      name: string;
      category: DeviceCategory;
      vendor: string;
      model: string;
      ip_address: string;
      tcp_port: number | null;
      notes: string;
    }>,
  ) =>
    request<NetworkDevice>(`/api/projects/${projectId}/network/devices/${deviceId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteNetworkDevice: (projectId: number, deviceId: number) =>
    request<void>(`/api/projects/${projectId}/network/devices/${deviceId}`, {
      method: 'DELETE',
    }),
  syncNetworkDevices: (projectId: number) =>
    request<NetworkDevicesResponse & { added: number; total: number }>(
      `/api/projects/${projectId}/network/sync`,
      { method: 'POST' },
    ),
  checkNetworkDevices: (
    projectId: number,
    payload: { device_ids?: number[]; timeout_ms?: number; simulate?: boolean; source_ip?: string } = {},
  ) =>
    request<NetworkDevicesResponse & { elapsed_ms: number; checked_count: number }>(
      `/api/projects/${projectId}/network/check`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),
  checkSingleNetworkDevice: (
    projectId: number,
    deviceId: number,
    opts: { timeout_ms?: number; simulate?: boolean; source_ip?: string } = {},
  ) => {
    const params = new URLSearchParams();
    if (opts.timeout_ms) params.set('timeout_ms', String(opts.timeout_ms));
    if (opts.simulate) params.set('simulate', 'true');
    if (opts.source_ip) params.set('source_ip', opts.source_ip);
    const qs = params.toString();
    return request<NetworkDevice>(
      `/api/projects/${projectId}/network/devices/${deviceId}/check${qs ? `?${qs}` : ''}`,
      { method: 'POST' },
    );
  },
  getNetworkCapabilities: (projectId: number) =>
    request<NetworkCapabilities>(`/api/projects/${projectId}/network/capabilities`),
  scanIpSubnet: (
    projectId: number,
    payload: { target: string; source_ip?: string; timeout_ms?: number; simulate?: boolean },
  ) =>
    request<IpScanResponse>(`/api/projects/${projectId}/network/scan-ip`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  scanProfinet: (
    projectId: number,
    payload: { source_ip?: string; listen_sec?: number; simulate?: boolean } = {},
  ) =>
    request<ProfinetScanResponse>(`/api/projects/${projectId}/network/scan-profinet`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  flashProfinetLed: (
    projectId: number,
    payload: { mac: string; source_ip?: string; simulate?: boolean },
  ) =>
    request<{ ok: boolean; simulated: boolean; mac: string; message: string }>(
      `/api/projects/${projectId}/network/profinet/flash-led`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),
  scanEthercat: (
    projectId: number,
    payload: { source_ip?: string; simulate?: boolean } = {},
  ) =>
    request<EthercatScanResponse>(`/api/projects/${projectId}/network/scan-ethercat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  setProfinetIp: (
    projectId: number,
    payload: {
      mac: string;
      ip: string;
      netmask?: string;
      gateway?: string;
      permanent?: boolean;
      source_ip?: string;
      simulate?: boolean;
    },
  ) =>
    request<{ ok: boolean; simulated: boolean; mac: string; ip: string; netmask: string; gateway: string; message: string }>(
      `/api/projects/${projectId}/network/profinet/set-ip`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),
  setProfinetName: (
    projectId: number,
    payload: {
      mac: string;
      name_of_station: string;
      permanent?: boolean;
      source_ip?: string;
      simulate?: boolean;
    },
  ) =>
    request<{ ok: boolean; simulated: boolean; mac: string; name_of_station: string; message: string }>(
      `/api/projects/${projectId}/network/profinet/set-name`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),

  // Watchtable
  listWatchItems: (projectId: number) => request<WatchItem[]>(`/api/projects/${projectId}/watch`),
  createWatchItem: (
    projectId: number,
    payload: { signal_id?: number | null; label?: string; address?: string; data_type?: string; plc_ref?: string; notes?: string },
  ) =>
    request<WatchItem>(`/api/projects/${projectId}/watch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteWatchItem: (projectId: number, itemId: number) =>
    request<void>(`/api/projects/${projectId}/watch/${itemId}`, { method: 'DELETE' }),
  writeWatchItem: (projectId: number, itemId: number, value: boolean | number) =>
    request<{ ok: boolean; item_id: number; signal_id: number; value: boolean | number }>(
      `/api/projects/${projectId}/watch/${itemId}/write`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ value }),
      },
    ),

  // Pre-start & Safety Checklist
  listChecklist: (projectId: number) =>
    request<ChecklistResponse>(`/api/projects/${projectId}/checklist`),
  createChecklistItem: (
    projectId: number,
    payload: { section: string; title: string; notes?: string },
  ) =>
    request<ChecklistItem>(`/api/projects/${projectId}/checklist`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateChecklistItem: (
    projectId: number,
    itemId: number,
    payload: Partial<{ section: string; title: string; status: ChecklistStatus; notes: string; checked_by: string }>,
  ) =>
    request<ChecklistItem>(`/api/projects/${projectId}/checklist/${itemId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteChecklistItem: (projectId: number, itemId: number) =>
    request<void>(`/api/projects/${projectId}/checklist/${itemId}`, { method: 'DELETE' }),

  // Robots
  getRobotTemplates: () => request<{ templates: RobotBrandTemplate[] }>('/api/robots/templates'),
  getRobotBackupSamples: () =>
    request<{ samples: RobotBackupSample[] }>('/api/robots/sample-backups'),
  listRobots: (projectId: number) => request<RobotAsset[]>(`/api/projects/${projectId}/robots`),
  createRobot: (
    projectId: number,
    payload: Partial<RobotAsset> & { tag: string },
  ) =>
    request<RobotAsset>(`/api/projects/${projectId}/robots`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateRobot: (robotId: number, payload: Partial<RobotAsset> & { variables?: RobotVariable[] }) =>
    request<RobotAsset>(`/api/robots/${robotId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteRobot: (robotId: number) => request<void>(`/api/robots/${robotId}`, { method: 'DELETE' }),
  getRobotLive: (robotId: number) => request<RobotLiveResponse>(`/api/robots/${robotId}/live`),
  importRobotBackupPreview: (projectId: number, files: File[], brand: string) => {
    const form = new FormData();
    files.forEach((f) => form.append('files', f, f.name));
    if (brand) form.append('brand', brand);
    return request<RobotBackupPreview>(`/api/projects/${projectId}/robots/import-backup-preview`, {
      method: 'POST',
      body: form,
    });
  },

  // Auto wiring check (DO -> DI)
  runWiringCheck: (
    projectId: number,
    payload: { pairs: Array<{ do_signal_id: number; di_signal_id: number }>; pulse_ms: number; stop_on_fail?: boolean },
  ) =>
    request<WiringCheckResponse>(`/api/projects/${projectId}/wiring-check/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Network topology (LLDP / SNMP)
  scanTopology: (
    projectId: number,
    payload: {
      source_ip?: string | null;
      community?: string;
      listen_sec?: number;
      simulate?: boolean;
      snmp_targets?: string[];
      snmp_version?: string;
      snmp_username?: string;
      snmp_auth_protocol?: string;
      snmp_auth_password?: string;
      snmp_priv_protocol?: string;
      snmp_priv_password?: string;
    },
  ) =>
    request<TopologyScanResponse>(`/api/projects/${projectId}/network/topology/scan`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  saveTopologyBaseline: (projectId: number, snapshot: TopologyScanResponse) =>
    request<{ saved: boolean; created_at: string; node_count: number; link_count: number }>(
      `/api/projects/${projectId}/network/topology/baseline`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ snapshot }),
      },
    ),
  getTopologyBaseline: (projectId: number) =>
    request<{ baseline: TopologyScanResponse | null; created_at?: string }>(
      `/api/projects/${projectId}/network/topology/baseline`,
    ),
  getTopologyLatest: (projectId: number) =>
    request<{ snapshot: TopologyScanResponse | null; is_baseline?: boolean; created_at?: string | null }>(
      `/api/projects/${projectId}/network/topology/latest`,
    ),

  // 3D layout
  getLayout: (projectId: number) => request<LayoutResponse>(`/api/projects/${projectId}/layout`),
  saveLayoutPositions: (
    projectId: number,
    positions: Array<{ node_key: string; x: number; y: number; z?: number }>,
  ) =>
    request<{ status: string; saved: number }>(`/api/projects/${projectId}/layout/positions`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ positions }),
    }),
  resetLayoutPositions: (projectId: number) =>
    request<{ status: string; deleted: number }>(`/api/projects/${projectId}/layout/positions`, {
      method: 'DELETE',
    }),
  importLayoutPdf: (projectId: number, payload: { doc_id?: number | null; pages?: number[] | null }) =>
    request<LayoutImportResponse>(`/api/projects/${projectId}/layout/import-pdf`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // ASimon backup analyzer (configuration + optional TIA tags export)
  analyzeAsiBackup: (files: File[]) => {
    const form = new FormData();
    files.forEach((file) => form.append('files', file, file.name));
    return request<AsiAnalyzerResponse>('/api/asi/analyzer', {
      method: 'POST',
      body: form,
    });
  },
};
