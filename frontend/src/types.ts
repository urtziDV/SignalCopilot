export type IOType = 'DI' | 'DO' | 'AI' | 'AO';
export type CheckStatus = 'PENDING' | 'OK' | 'NOK' | 'CROSSED';
export type VendorType = 'siemens' | 'omron' | 'rockwell';
export type DriverType = 'mock' | 'opcua' | 'siemens_s7' | 'omron_cip' | 'rockwell_logix';
export type BusType = 'HARDWIRED' | 'ASI' | 'IOLINK' | 'CONVEYLINX';
export type DriveVendor = 'siemens' | 'omron' | 'lenze';
export type DriveCategory = 'servo' | 'vfd';
export type DriveStatus = 'PENDING' | 'WIRING_OK' | 'TUNED' | 'FAULT';

export interface PLCConnection {
  id: number;
  project_id: number;
  name: string;
  driver_type: DriverType;
  vendor: VendorType;
  host: string;
  port: number;
  rack: number;
  slot: number;
  endpoint_url: string;
  username: string;
  password: string;
  is_active: boolean;
  config_json: string;
}

export interface Project {
  id: number;
  name: string;
  description: string;
  customer: string;
  machine_code: string;
  created_at: string;
  updated_at: string;
  connections: PLCConnection[];
  signal_count: number;
  checked_count: number;
}

export interface Signal {
  id: number;
  project_id: number;
  tag: string;
  address: string;
  io_type: IOType;
  data_type: string;
  description: string;
  cabinet: string;
  module: string;
  channel: string;
  wire_number: string;
  plc_ref?: string;
  normal_state: 'NO' | 'NC';
  is_safety?: boolean;
  plc_vendor: VendorType;
  bus_type: BusType;
  bus_master: string;
  bus_node_address: string;
  bus_port_bit: string;
  device_model: string;
  raw_min: number;
  raw_max: number;
  eng_min: number;
  eng_max: number;
  eng_unit: string;
  wire_break_ma: number;
  check_status: CheckStatus;
  crossed_with_tag: string | null;
  notes: string;
  photo_path: string | null;
  measured_0: number | null;
  measured_50: number | null;
  measured_100: number | null;
  linearity_max_error_pct: number | null;
  checked_at: string | null;
  checked_by: string;
}

export interface LiveReading {
  signal_id: number;
  tag: string;
  io_type: IOType;
  raw_value: number;
  bool_value: boolean | null;
  plc_bool_value?: boolean | null;
  eng_value: number | null;
  ma_value: number | null;
  percent: number | null;
  fault: 'WIRE_BREAK' | 'SATURATION' | null;
  timestamp: string;
}

export interface DIEdgeEvent {
  signal_id: number;
  tag: string;
  edge: 'RISING' | 'FALLING';
  from_value: boolean;
  to_value: boolean;
  toggles_3s: number;
  chattering_hint: boolean;
  timestamp: string;
}

export interface WatchdogLease {
  signal_id: number;
  mode: 'pulse' | 'hold';
  owner_client_id: string;
  remaining_ms: number;
  duration_ms: number;
}

export interface MockCrossWire {
  source_signal_id: number;
  source_tag: string;
  target_signal_id: number;
  target_tag: string;
}

export interface MockChattering {
  signal_id: number;
  tag: string;
  hz: number;
}

export interface MockCylinder {
  do_extend_id: number;
  do_extend_tag: string;
  di_retracted_id: number;
  di_retracted_tag: string;
  di_extended_id: number;
  di_extended_tag: string;
  travel_time_sec: number;
  inverted_sensors: boolean;
  position: number;
}

export interface MockSimState {
  noise_enabled: boolean;
  asi_address_zero?: boolean;
  asi_faults?: Array<{ master: string; node: string; status: string }>;
  iolink_faults?: Array<{ master: string; port: string; status: string; event_code: string; event_text: string }>;
  cross_wires: MockCrossWire[];
  chattering: MockChattering[];
  cylinders: MockCylinder[];
}

export interface ConnectionTestResult {
  driver_type: DriverType;
  vendor: VendorType;
  library_available: boolean;
  tcp: { reachable: boolean; host: string; port: number; latency_ms: number; error: string | null };
  driver_health: {
    driver_type: string;
    connected: boolean;
    latency_ms: number;
    last_error: string | null;
    extra: Record<string, unknown>;
  };
}

export interface NCRestReport {
  total_nc: number;
  healthy_count: number;
  fault_count: number;
  all_ok: boolean;
  checked_at: string;
  items: Array<{
    signal_id: number;
    tag: string;
    address: string;
    description: string;
    cabinet: string;
    wire_number: string;
    bus_type: BusType;
    bus_node_address: string;
    live_value: boolean | null;
    healthy: boolean;
  }>;
}

export interface ChatteringAlert {
  id: number;
  signal_id: number;
  tag: string;
  address: string;
  cabinet: string;
  bus_type: BusType;
  bus_node_address: string;
  description: string;
  toggles: number;
  hz: number;
  severity: 'WARNING' | 'CRITICAL';
  first_detected_at: string | null;
  last_detected_at: string | null;
  active: boolean;
}

export interface ChatteringReport {
  window_sec: number;
  min_toggles: number;
  count: number;
  active_count: number;
  checked_at: string;
  items: Array<{
    signal_id: number;
    tag: string;
    address: string;
    cabinet: string;
    bus_type: BusType;
    bus_node_address: string;
    description: string;
    toggles: number;
    hz: number;
    severity: 'WARNING' | 'CRITICAL';
  }>;
  alerts: ChatteringAlert[];
}

export interface FieldbusDiagnostics {
  asi: {
    total_slaves: number;
    fault_count: number;
    address_zero_detected: boolean;
    slaves: Array<{
      master: string;
      node: string;
      device_model: string;
      status: 'OK' | 'MISSING' | 'PERIPHERAL_FAULT' | 'CONFIG_ERROR';
      signals: Array<{
        signal_id: number;
        tag: string;
        address: string;
        io_type: IOType;
        bus_port_bit: string;
        bool_value: boolean | null;
        check_status: CheckStatus;
      }>;
    }>;
  };
  iolink: {
    total_ports: number;
    fault_count: number;
    ports: Array<{
      master: string;
      port: string;
      device_model: string;
      mode: string;
      status: 'OPERATE' | 'NO_DEVICE' | 'WRONG_DEVICE' | 'EVENT_WARNING';
      event_code: string;
      event_text: string;
      signals: Array<{
        signal_id: number;
        tag: string;
        address: string;
        io_type: IOType;
        bus_port_bit: string;
        bool_value: boolean | null;
        eng_value: number | null;
        eng_unit: string;
        ma_value: number | null;
        fault: string | null;
        check_status: CheckStatus;
      }>;
    }>;
  };
  checked_at: string;
}

export interface ActuatorItem {
  id: number;
  project_id: number;
  name: string;
  plc_ref?: string;
  actuator_type: 'cylinder_single' | 'cylinder_double';
  do_extend_id: number;
  do_extend_tag: string | null;
  do_extend_address?: string | null;
  do_extend_desc?: string | null;
  do_extend_plc_ref?: string;
  do_extend_wire?: string;
  do_retract_id: number | null;
  do_retract_tag: string | null;
  do_retract_address?: string | null;
  do_retract_desc?: string | null;
  do_retract_plc_ref?: string;
  di_retracted_id: number | null;
  di_retracted_tag: string | null;
  di_retracted_address?: string | null;
  di_retracted_desc?: string | null;
  di_retracted_plc_ref?: string;
  di_extended_id: number | null;
  di_extended_tag: string | null;
  di_extended_address?: string | null;
  di_extended_desc?: string | null;
  di_extended_plc_ref?: string;
  timeout_sec: number;
  last_extend_ms: number | null;
  last_retract_ms: number | null;
  last_result: string;
  last_message: string;
  last_tested_at: string | null;
}

export interface InterlockEvalNode {
  id: string;
  label: string;
  op?: 'AND' | 'OR';
  passing: boolean;
  children?: InterlockEvalNode[];
  signal_id?: number;
  tag?: string;
  plc_ref?: string;
  address?: string;
  bus_type?: BusType;
  bus_node_address?: string;
  expected_value?: boolean;
  actual_value?: boolean | null;
}

export interface InterlockTreeItem {
  id: number;
  project_id: number;
  name: string;
  description: string;
  tree: Record<string, unknown>;
}

export interface InterlockEvalResult {
  id: number;
  name: string;
  description: string;
  root: InterlockEvalNode;
  can_start: boolean;
  blocking_count: number;
  blocking_signals: InterlockEvalNode[];
  evaluated_at: string;
}

export interface AuditFinding {
  severity: 'CRITICAL' | 'WARNING' | 'INFO';
  category: string;
  tag: string;
  address: string;
  locations: string[];
  message: string;
  page?: number;
  doc_id?: number;
}

export interface AuditReport {
  id: number;
  source_type: string;
  filename: string;
  format?: string;
  summary: {
    total_findings: number;
    critical: number;
    warning: number;
    info: number;
    by_category: Record<string, number>;
    [k: string]: unknown;
  };
  findings: AuditFinding[];
  created_at: string;
}

export interface DriveSizingResult {
  reflected_inertia_kgcm2: number;
  total_inertia_kgcm2: number;
  inertia_ratio: number;
  inertia_status: 'OK' | 'WARNING' | 'CRITICAL';
  recommended_min_gear_ratio: number;
  accel_torque_nm: number;
  continuous_required_torque_nm: number;
  peak_required_torque_nm: number;
  continuous_torque_pct: number;
  peak_torque_pct: number;
  torque_status: 'OK' | 'WARNING' | 'CRITICAL';
  regen_brake_recommended: boolean;
  overall_status: 'OK' | 'WARNING' | 'CRITICAL';
  recommendations: string[];
}

export interface DriveAsset {
  id: number;
  project_id: number;
  tag: string;
  plc_ref?: string;
  name: string;
  drive_category: DriveCategory;
  vendor: DriveVendor;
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
  rated_current_a?: number | null;
  measured_current_a?: number | null;
  rotation_status?: 'PENDING' | 'OK' | 'INVERTED';
  brake_ok?: boolean | null;
  thermal_ok?: boolean | null;
  motor_notes?: string;
  checklist: Record<string, boolean>;
  notes: string;
  sizing: DriveSizingResult;
  updated_at: string | null;
}

export interface DrivePlaybook {
  title: string;
  category: DriveCategory;
  vendor: DriveVendor;
  models: string[];
  wiring_steps: Array<{ id: string; label: string }>;
  autotune_steps: string[];
  key_params: Array<{ param: string; desc: string }>;
}

export type DriveFaultEventType = 'fault' | 'warning' | 'symptom';

export interface DriveFaultEntry {
  id: string;
  vendor: DriveVendor;
  family: string;
  families: string[];
  category: DriveCategory;
  categories: DriveCategory[];
  event_type: DriveFaultEventType;
  code: string;
  title: string;
  meaning: string;
  causes: string[];
  checks: string[];
  resolution: string[];
  safety: string[];
  symptoms: string[];
  cause: string;
  action: string;
  source_title: string;
  source_url: string;
  source_version: string;
  source_section: string;
  source_kind: string;
  reviewed_at: string;
}

export interface DriveFaultMeta {
  total: number;
  vendors: DriveVendor[];
  categories: DriveCategory[];
  families: string[];
  event_types: DriveFaultEventType[];
  sources: Array<{ title: string; version: string; kind: string }>;
  reviewed_at: string;
}

export interface DriveFaultIntervention {
  id: number;
  project_id: number;
  drive_id: number | null;
  drive_tag: string;
  drive_name: string;
  drive_model: string;
  fault_id: string;
  fault_code: string;
  fault_title: string;
  fault_vendor: string;
  fault_family: string;
  fault_category: string;
  fault_event_type: string;
  source_title: string;
  source_url: string;
  source_version: string;
  checks: string[];
  resolution: string;
  notes: string;
  technician: string;
  resolved: boolean;
  created_at: string | null;
  updated_at: string | null;
  resolved_at: string | null;
}

export interface ImportPreview {
  filename: string;
  detected_profile: string;
  detected_vendor: VendorType;
  total_rows: number;
  headers: string[];
  suggested_mapping: Record<string, string | null>;
  sample_rows: Record<string, string>[];
  parsed_preview: Record<string, unknown>[];
  sheet_names: string[];
  active_sheet: string | null;
  is_resumen_workbook: boolean;
}

export interface ResumenPreview {
  filename: string;
  format: string;
  sheet_count: number;
  plc_detected: {
    host: string;
    vendor: VendorType;
    model: string;
    name: string;
    tag: string;
    port: number;
  } | null;
  asi_gateways: Array<{
    port: string;
    name: string;
    ip: string;
    equipo: string;
    fabricante: string;
    referencia: string;
    tag: string;
  }>;
  iolink_masters?: Array<{
    port: string;
    name: string;
    ip: string;
    equipo: string;
    fabricante: string;
    referencia: string;
    tag: string;
  }>;
  in_count: number;
  out_count: number;
  total_signals: number;
  spares_skipped: number;
  asi_enriched: number;
  iolink_enriched?: number;
  conveylinx_enriched?: number;
  elements_summary: {
    ev: number;
    mot: number;
    puerta: number;
    drives?: number;
    detectores?: number;
    motores_intra?: number;
    io_intra?: number;
    total?: number;
    by_type?: Record<string, number>;
  };
  ev_sample: Array<{ num: string; name: string; description: string; tag: string }>;
  mot_sample: Array<{ num: string; name: string; description: string; tag: string }>;
  preview_signals: Array<Record<string, unknown>>;
}

export interface ResumenCommitResponse {
  imported: number;
  updated: number;
  skipped: number;
  spares_skipped: number;
  total_project_signals: number;
  asi_enriched: number;
  iolink_enriched?: number;
  conveylinx_enriched?: number;
  plc_detected: ResumenPreview['plc_detected'];
  elements_imported?: number;
  elements_summary: ResumenPreview['elements_summary'];
}

export interface SampleFileInfo {
  filename: string;
  label: string;
  description: string;
  size: number;
}

export interface IOTypeStats {
  total: number;
  ok: number;
  nok: number;
  crossed: number;
  pending: number;
  progress_pct: number;
}

export interface ProjectSummary {
  project_id: number;
  project_name: string;
  customer: string;
  machine_code: string;
  total_signals: number;
  ok_count: number;
  nok_count: number;
  crossed_count: number;
  pending_count: number;
  progress_pct: number;
  by_type: Record<IOType, IOTypeStats>;
  punch_list: Array<{
    signal_id: number;
    tag: string;
    address: string;
    io_type: IOType;
    cabinet: string;
    module: string;
    channel: string;
    wire_number: string;
    check_status: CheckStatus;
    crossed_with_tag: string | null;
    crossed_with_address: string | null;
    notes: string;
    photo_path: string | null;
    checked_at: string | null;
  }>;
  analog_summary: Array<{
    signal_id: number;
    tag: string;
    address: string;
    io_type: IOType;
    plc_vendor: VendorType;
    raw_range: string;
    eng_range: string;
    measured_0: number | null;
    measured_50: number | null;
    measured_100: number | null;
    linearity_max_error_pct: number | null;
    check_status: CheckStatus;
  }>;
  recent_events: Array<{
    id: number;
    event_type: string;
    signal_id: number | null;
    message: string;
    photo_path: string | null;
    created_at: string;
  }>;
}

export type ReadinessStatus = 'OK' | 'PENDING' | 'ERROR' | 'NA';

export interface PemReadinessCheck {
  key: string;
  label: string;
  status: ReadinessStatus;
  done: number;
  total: number;
  missing: string[];
  target?: {
    page: string;
    subtab?: string;
    verification_subtab?: string;
  } | null;
}

export interface PemReadinessSection {
  key: string;
  title: string;
  description: string;
  status: ReadinessStatus;
  done: number;
  total: number;
  checks_done: number;
  checks_total: number;
  checks: PemReadinessCheck[];
  target?: {
    page: string;
    subtab?: string;
    verification_subtab?: string;
  } | null;
  in_pdf: boolean;
}

export interface PemReadinessResponse {
  project_id: number;
  project_name: string;
  generated_at: string;
  ready: boolean;
  overall_pct: number;
  sections: PemReadinessSection[];
}

export interface NetworkInterfaceInfo {
  name: string;
  description: string;
  ip: string;
  url: string;
  status: string;
  label: string;
}

export interface NetworkInfo {
  hostname: string;
  port: number;
  addresses: string[];
  urls: string[];
  interfaces: NetworkInterfaceInfo[];
}

export interface ConsistencyFinding {
  code: string;
  severity: 'warning' | 'info';
  title: string;
  detail: string;
  items: string[];
  count: number;
  page: number | null;
  doc_id: number | null;
  filename: string | null;
  sheet_code: string | null;
}

export interface ConsistencyCounts {
  signals: number;
  drives: number;
  schematic_docs: number;
  bookmarks: number;
  findings: number;
  warnings: number;
  info: number;
  modules_checked: number;
  module_findings: number;
  drive_findings: number;
  duplicate_findings: number;
}

export interface ConsistencyResponse {
  project_id: number;
  project_name: string;
  checked_at: string;
  counts: ConsistencyCounts;
  findings: ConsistencyFinding[];
}

export interface ElementAsset {
  id: number;
  project_id: number;
  element_type: string;
  element_group: string;
  number: string;
  name: string;
  description: string;
  hmi_tag: string;
  zone: string;
  zone_label?: string;
  program_ref: string;
  source_sheet: string;
  test_io: boolean | null;
  test_prog: boolean | null;
  test_hmi: boolean | null;
  updated_at?: string | null;
}

export interface ElementZoneSummary {
  zone: string;
  label: string;
  by_type: Record<string, number>;
  elements: number;
  tests_done: number;
  tests_total: number;
  pct: number;
}

export interface ElementsResponse {
  project_id: number;
  elements: ElementAsset[];
  zones: ElementZoneSummary[];
  summary: {
    elements: number;
    tests_done: number;
    tests_total: number;
    pct: number;
  };
}

export interface PlcIn2Value {
  index: number;
  value: boolean | null;
}

export interface PlcIn2ValuesResponse {
  start: number;
  end: number;
  opcua_connected: boolean;
  error: string | null;
  values: PlcIn2Value[];
}

export interface DriveDetectionSource {
  type: 'schematic' | 'signal';
  doc_id?: number;
  filename?: string;
  page?: number;
  title?: string;
  signal_id?: number;
  tag?: string;
  description?: string;
  evidence: string;
}

export interface DriveDetectionFeature {
  detected: boolean;
  confidence: 'high' | 'medium' | 'none';
  sources: DriveDetectionSource[];
  hints: string[];
}

export interface DriveSchematicLink {
  doc_id: number;
  filename: string;
  page: number;
  title: string;
  sheet_code: string;
  section: string;
}

export interface DriveDetection {
  drive_id: number;
  tag: string;
  schematic: DriveSchematicLink | null;
  brake: DriveDetectionFeature;
  thermal: DriveDetectionFeature;
}

export interface DriveDetectionResponse {
  drives: DriveDetection[];
  schematic_document_count: number;
}

export interface SchematicDocument {
  id: number;
  project_id: number;
  filename: string;
  file_size_bytes: number;
  page_count: number;
  bookmark_count: number;
  created_at: string | null;
  file_url: string;
}

export interface SchematicMatch {
  doc_id: number;
  filename: string;
  title: string;
  page: number;
  sheet_code: string;
  section: string;
  match_reason: string;
  score: number;
  file_url: string;
}

export interface UpdateStatus {
  current_version: string;
  latest_version: string;
  update_available: boolean;
  release_name: string;
  release_notes: string;
  release_url: string;
  asset_url: string;
  asset_name: string;
  state: 'idle' | 'checking' | 'downloading' | 'ready' | 'applying' | 'error';
  progress_pct: number;
  message: string;
  checked_at: string | null;
}

export type DeviceCategory =
  | 'plc'
  | 'servo'
  | 'vfd'
  | 'gateway'
  | 'iolink_master'
  | 'io_module'
  | 'conveylinx'
  | 'hmi'
  | 'switch'
  | 'robot'
  | 'other';

export type DeviceConnStatus = 'UNKNOWN' | 'ONLINE' | 'DEGRADED' | 'OFFLINE';

export interface NetworkDevice {
  id: number;
  project_id: number;
  tag: string;
  plc_ref?: string;
  name: string;
  category: DeviceCategory;
  vendor: string;
  model: string;
  ip_address: string;
  tcp_port: number | null;
  source: string;
  notes: string;
  last_status: DeviceConnStatus;
  last_latency_ms: number | null;
  last_ping_ok: boolean | null;
  last_tcp_ok: boolean | null;
  last_error: string;
  last_checked_at: string | null;
}

export interface NetworkDevicesSummary {
  total: number;
  online: number;
  degraded: number;
  offline: number;
  unknown: number;
}

export interface NetworkDevicesResponse {
  devices: NetworkDevice[];
  summary: NetworkDevicesSummary;
}

export type HardwareStatus = 'OK' | 'WARNING' | 'ERROR';

export interface HardwareChannel {
  signal_id: number;
  channel: string;
  tag: string;
  address: string;
  io_type: string;
  normal_state: string;
  is_safety: boolean;
  description: string;
  wire_number: string;
  plc_ref?: string;
  bool_value: boolean | null;
  ma_value: number | null;
  eng_value: number | null;
  eng_unit: string;
  fault: string | null;
  nc_fault: boolean;
  check_status: string;
}

export interface HardwareModule {
  module_key: string;
  slot: number;
  label: string;
  designation?: string;
  subtitle: string;
  cabinet: string;
  module_type: string;
  is_safety: boolean;
  bus_type: string;
  bus_node: string;
  address_range: string;
  ip_address: string;
  device_model: string;
  status: HardwareStatus;
  errors: string[];
  warnings: string[];
  simulated_fault: boolean;
  channel_count: number;
  ok_count: number;
  nok_count: number;
  crossed_count: number;
  channels: HardwareChannel[];
}

export interface HardwareRack {
  id: string;
  name: string;
  kind: 'plc_main' | 'fieldbus' | 'drives';
  vendor: string;
  master_ip: string;
  error_count: number;
  warning_count: number;
  modules: HardwareModule[];
}

export interface HardwareConfigResponse {
  project_name: string;
  vendor: string;
  summary: {
    total_racks: number;
    total_modules: number;
    ok_modules: number;
    warning_modules: number;
    error_modules: number;
  };
  racks: HardwareRack[];
  checked_at: string;
}

export interface NetworkAdapter {
  name: string;
  description: string;
  ip: string;
  prefix_len: number;
  status: string;
  label: string;
}

export interface AutodetectPortResult {
  port: number;
  label: string;
  open: boolean;
  latency_ms: number | null;
  error: string;
}

export interface AutodetectPlcResult {
  host: string;
  valid_host: boolean;
  source_ip: string;
  ping_ok: boolean;
  ping_latency_ms: number | null;
  ping_error: string;
  ports: AutodetectPortResult[];
  suggested: {
    driver_type: DriverType;
    vendor: VendorType;
    port: number;
    endpoint_url: string;
    reason: string;
  } | null;
  message: string;
}

export interface NetworkCapabilities {
  npcap_available: boolean;
  npcap_path: string | null;
  npcap_error: string | null;
  interfaces: Array<{
    pcap_name: string;
    description: string;
    ips: string[];
  }>;
}

export interface NetworkDiagnosticIssue {
  severity: 'CRITICAL' | 'WARNING' | 'INFO';
  code: string;
  title: string;
  detail: string;
  recommendation: string;
  affected: string[];
}

export interface MissingProjectDevice {
  ip: string;
  tag: string;
  plc_ref?: string;
  name: string;
  category: DeviceCategory;
}

export interface IpScanHost {
  ip: string;
  alive: boolean;
  latency_ms: number | null;
  mac: string;
  vendor: string;
  open_ports: number[];
  port_labels: string[];
  category: DeviceCategory;
  default_tcp_port: number | null;
  in_project: boolean;
  suggested_name: string;
  anomalies?: string[];
}

export interface IpScanResponse {
  target: string;
  simulated: boolean;
  source_ip: string;
  scanned_count: number;
  alive_count: number;
  anomaly_count?: number;
  elapsed_ms: number;
  diagnostics?: NetworkDiagnosticIssue[];
  missing_project_devices?: MissingProjectDevice[];
  hosts: IpScanHost[];
}

export interface ProfinetDevice {
  mac: string;
  name_of_station: string;
  device_type: string;
  ip: string;
  netmask: string;
  gateway: string;
  vendor_id: string;
  device_id: string;
  vendor: string;
  role: string;
  anomalies: string[];
  in_project: boolean;
}

export interface ProfinetScanResponse {
  simulated: boolean;
  interface: string;
  elapsed_ms: number;
  device_count: number;
  anomaly_count: number;
  issues: string[];
  diagnostics?: NetworkDiagnosticIssue[];
  devices: ProfinetDevice[];
}

export interface EthercatPortLink {
  port: number;
  link: boolean;
  comm: boolean;
}

export interface EthercatPortError {
  port: number;
  invalid_frames: number;
  rx_errors: number;
}

export interface EthercatSlave {
  position: number;
  auto_inc_addr: string;
  station_addr: string;
  name: string;
  vendor: string;
  vendor_id: string;
  product_code: string;
  esc_type: string;
  al_state: string;
  al_error_flag: boolean;
  al_status_code: string;
  al_status_text: string;
  dl_ports: EthercatPortLink[];
  rx_errors: EthercatPortError[];
  total_rx_errors: number;
  anomalies?: string[];
}

export interface EthercatScanResponse {
  simulated: boolean;
  interface: string;
  elapsed_ms: number;
  slave_count: number;
  op_count: number;
  error_count: number;
  total_rx_errors: number;
  diagnostics?: NetworkDiagnosticIssue[];
  slaves: EthercatSlave[];
}

export interface WatchItem {
  id: number;
  project_id: number;
  signal_id: number | null;
  label: string;
  description: string;
  address: string;
  io_type: string;
  data_type: string;
  plc_ref: string;
  is_safety: boolean;
  notes: string;
  bool_value: boolean | null;
  raw_value: number | null;
  eng_value: number | null;
  eng_unit: string;
  ma_value: number | null;
  can_write: boolean;
}

export type ChecklistStatus = 'PENDING' | 'OK' | 'NOK' | 'NA';

export interface ChecklistItem {
  id: number;
  project_id: number;
  section: string;
  title: string;
  status: ChecklistStatus;
  notes: string;
  checked_by: string;
  checked_at: string | null;
  sort_order: number;
}

export interface ChecklistResponse {
  items: ChecklistItem[];
  summary: {
    total: number;
    ok: number;
    nok: number;
    na: number;
    pending: number;
    progress_pct: number;
  };
}

export interface OpcUaBrowseNode {
  node_id: string;
  browse_name: string;
  display_name: string;
  node_class: 'Object' | 'Variable';
  data_type: string;
  has_children: boolean;
  value: boolean | number | string | null;
  signal_id?: number;
  plc_ref?: string;
}

export interface OpcUaBrowseResponse {
  node_id: string;
  simulated: boolean;
  nodes: OpcUaBrowseNode[];
}

export interface PeerPresence {
  client_id: string;
  technician: string;
  active_tab: string;
  focus_signal_id: number | null;
  focus_signal_tag: string;
  updated_at: string;
}

export interface RobotVariable {
  name: string;
  role: string;
  io_direction: string;
  address: string;
  data_type: string;
  description: string;
}

export interface RobotAsset {
  id: number;
  project_id: number;
  tag: string;
  name: string;
  brand: string;
  model: string;
  controller: string;
  protocol: string;
  host: string;
  port: number;
  endpoint_url: string;
  username: string;
  password: string;
  plc_ref: string;
  notes: string;
  variables: RobotVariable[];
  variable_count?: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface RobotBrandTemplate {
  id: string;
  label: string;
  default_protocol?: string;
  default_port?: number;
  connection_note?: string;
  backup_extensions: string[];
  io_prefixes: Record<string, string>;
  role_hints: Record<string, string>;
  role_patterns: Record<string, string[]>;
  notes: string;
}

export interface RobotBackupSample {
  id: string;
  brand: string;
  label: string;
  filename: string;
  content: string;
}

export interface RobotBackupSignal {
  name: string;
  io_type: string;
  address: string;
  index: number | null;
  source_file: string;
  description?: string;
  inferred_role: string;
  match_score: number;
  match_status: 'MATCHED' | 'PARTIAL' | 'UNMATCHED';
  matched_signal_id: number | null;
  matched_tag: string;
  matched_plc_ref: string;
  matched_plc_io_type: string;
}

export interface RobotBackupPreview {
  brand: string;
  brand_label: string;
  files: string[];
  file_count: number;
  programs?: string[];
  signals: RobotBackupSignal[];
  summary: {
    robot_signals: number;
    matched: number;
    partial: number;
    unmatched: number;
    duplicate_names: number;
    duplicate_addresses: number;
    plc_signals: number;
  };
  warnings: string[];
}

export interface RobotLiveResponse {
  robot_id: number;
  protocol: string;
  connected: boolean;
  error: string | null;
  read_at: string;
  values: Record<string, boolean | number | string | null>;
}

export interface TopologyNode {
  id: string;
  name: string;
  ip?: string;
  mac?: string;
  kind: string;
  source?: string;
  in_project?: boolean;
  matched_device_id?: string | null;
  category?: string;
  sys_desc?: string;
}

export interface TopologyLink {
  local_node: string;
  local_port: string;
  local_port_desc?: string;
  remote_node: string;
  remote_port: string;
  remote_port_desc?: string;
  discovered_by?: string;
}

export interface TopologyInventoryItem {
  id: string;
  tag: string;
  name: string;
  ip: string;
  category: string;
  vendor?: string;
  model?: string;
  seen?: boolean;
}

export interface TopologyChanges {
  baseline_available: boolean;
  baseline_at?: string | null;
  added_nodes: TopologyNode[];
  removed_nodes: TopologyNode[];
  added_links: TopologyLink[];
  removed_links: TopologyLink[];
}

export interface WiringCheckResult {
  do_signal_id: number;
  do_tag: string;
  do_address: string;
  di_signal_id: number;
  di_tag: string;
  di_address: string;
  status: 'OK' | 'NOK' | 'ALREADY_ON' | 'ERROR';
  response_ms: number | null;
  di_before: boolean | null;
  di_after: boolean | null;
  detail: string;
}

export interface WiringCheckResponse {
  project_id: number;
  pulse_ms: number;
  results: WiringCheckResult[];
  ok_count: number;
  nok_count: number;
}

export interface TopologyScanResponse {
  simulated: boolean;
  source_ip: string;
  interface: string;
  local_mac: string;
  elapsed_ms: number;
  nodes: TopologyNode[];
  links: TopologyLink[];
  inventory: TopologyInventoryItem[];
  matched_count: number;
  unexpected_count: number;
  missing_count: number;
  missing_in_project: TopologyInventoryItem[];
  unexpected: TopologyNode[];
  changes: TopologyChanges;
  diagnostics?: NetworkDiagnosticIssue[];
  scanned_at: string;
}

export type LayoutNodeKind = 'signal' | 'element' | 'drive' | 'robot';

export interface LayoutNode {
  node_key: string;
  kind: LayoutNodeKind;
  subtype: string;
  tag: string;
  name: string;
  description: string;
  zone: string;
  x: number;
  y: number;
  z: number;
  source: string;
  page: number | null;
  doc_id: number | null;
  // Signal metadata
  signal_id?: number;
  io_type?: 'DI' | 'DO' | 'AI' | 'AO';
  address?: string;
  plc_ref?: string;
  data_type?: string;
  normal_state?: string;
  is_safety?: boolean;
  bus_type?: string;
  bus_master?: string;
  bus_node_address?: string;
  wire_number?: string;
  module?: string;
  channel?: string;
  check_status?: string;
  // Element metadata
  element_id?: number;
  element_type?: string;
  element_group?: string;
  number?: string;
  hmi_tag?: string;
  program_ref?: string;
  source_sheet?: string;
  test_io?: boolean | null;
  test_prog?: boolean | null;
  test_hmi?: boolean | null;
  // Drive metadata
  drive_id?: number;
  drive_category?: string;
  vendor?: string;
  model?: string;
  // Robot metadata
  robot_id?: number;
  brand?: string;
  protocol?: string;
  host?: string;
  port?: number;
}

export interface LayoutPage {
  doc_id: number;
  filename: string;
  page: number;
  title: string;
  section: string;
}

export interface LayoutResponse {
  nodes: LayoutNode[];
  pages: LayoutPage[];
  summary: {
    total: number;
    signals: number;
    elements: number;
    drives: number;
    robots: number;
    positioned: number;
  };
  has_schematic_pages: boolean;
}

export interface LayoutImportResponse {
  matched: number;
  positions_saved: number;
  pages_scanned: number;
  page_stats: Array<{ doc_id: number; page: number; title: string; matches: number }>;
  message: string;
}

export type AsiFindingSeverity = 'error' | 'warning' | 'info' | 'ok';

export interface AsiFinding {
  id: string;
  severity: AsiFindingSeverity;
  category: string;
  title: string;
  cause: string;
  recommendation: string;
  evidence: string;
  circuit: number | null;
  address: number | null;
}

export interface AsiSlave {
  circuit: number;
  address: number;
  address_index?: number | null;
  type: string;
  type_label: string;
  device: string;
  vendor_id?: number | null;
  safety: boolean;
  profile?: string;
  deactivated: boolean;
  error_filter: boolean;
  use_standard_inputs_in_safety: boolean;
  use_standard_outputs_in_safety: boolean;
  hide_aux_periphery_errors: boolean;
  pre_addressing_required: boolean;
  watchdog_ms?: number | null;
  min_asi_current_ma: number;
  max_asi_current_ma: number;
  max_aux_current_ma: number;
}

export interface AsiCircuit {
  index: number;
  label: string;
  slaves: number;
  safety_slaves: number;
  asi5_slaves: number;
  asi3_slaves: number;
  addresses: number[];
  current_ma: number;
  aux_current_ma: number;
  current_limit_ma: number | null;
  current_pct: number | null;
}

export interface AsiTiaExport {
  filename: string;
  tags: number;
  inputs: number;
  outputs: number;
  diagnostic_flags: number;
  duplicate_addresses: Array<{ address: string; count: number; names: string[] }>;
  paths: string[];
  error: string;
}

export interface AsiAnalyzerResponse {
  sources: string[];
  workspace: Record<string, unknown>;
  master: {
    name?: string;
    order_number?: string;
    description?: string;
    circuits?: number;
    ip_address?: string;
    netmask?: string;
    gateway?: string;
    ip_config_type?: string;
    profinet_name?: string;
    download_profinet_name?: boolean;
    profisafe_address?: number | null;
    max_ossds?: number | null;
    reserved_ossds?: number | null;
    hide_inactive_fieldbus_errors?: boolean;
    asi5_safety_max_safety_slaves?: number | null;
    asi5_safety_max_standard_slaves?: number | null;
    package_version?: string;
    program_version?: string;
    internal_max_current_ma?: number[];
  };
  circuits: AsiCircuit[];
  slaves: AsiSlave[];
  tia_exports: AsiTiaExport[];
  findings: AsiFinding[];
  summary: {
    errors: number;
    warnings: number;
    infos: number;
    oks: number;
    slaves: number;
    safety_slaves: number;
    circuits: number;
    tia_tags: number;
  };
  analyzed_at: string;
}
