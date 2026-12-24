import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  FileCode2,
  Plus,
  Power,
  RefreshCw,
  Save,
  Timer,
  Trash2,
  Upload,
  Wifi,
} from 'lucide-react';
import { api } from '../../api/client';
import { SearchableSelect } from '../common/SearchableSelect';
import { useProjectStore, useUiStore } from '../../store/stores';
import type {
  RobotAsset,
  RobotBackupPreview,
  RobotBackupSample,
  RobotBrandTemplate,
  RobotLiveResponse,
  RobotVariable,
} from '../../types';

const ROLE_OPTIONS: Array<{ id: string; label: string }> = [
  { id: 'state', label: 'Estado' },
  { id: 'program', label: 'Programa' },
  { id: 'error', label: 'Error' },
  { id: 'servo_on', label: 'Servo ON' },
  { id: 'sync', label: 'Sincronismo' },
  { id: 'cycle_time', label: 'Tiempo de ciclo' },
  { id: 'io', label: 'E/S' },
  { id: 'other', label: 'Otro' },
];

const ROLE_STATE_KEYS = ['state', 'program', 'error', 'servo_on', 'sync', 'cycle_time'];
const ROLE_LABEL: Record<string, string> = Object.fromEntries(ROLE_OPTIONS.map((r) => [r.id, r.label]));
const DIRECTION_OPTIONS = ['', 'DI', 'DO', 'AI', 'AO', 'GI', 'GO', 'RI', 'RO', 'UI', 'UO'];

const PROTOCOL_OPTIONS: Array<{ id: string; label: string }> = [
  { id: 'opcua', label: 'OPC UA' },
  { id: 'ethernet_ip', label: 'EtherNet/IP (CIP)' },
  { id: 'omron_cip', label: 'Omron CIP (EtherNet/IP)' },
  { id: 'rockwell_logix', label: 'Rockwell Logix CIP' },
  { id: 'mock', label: 'Simulación (demo)' },
];

interface RobotForm {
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
}

function emptyForm(brand = 'abb'): RobotForm {
  return {
    tag: '',
    name: '',
    brand,
    model: '',
    controller: '',
    protocol: 'opcua',
    host: '',
    port: 4840,
    endpoint_url: '',
    username: '',
    password: '',
    plc_ref: '',
    notes: '',
    variables: [],
  };
}

function toForm(r: RobotAsset): RobotForm {
  return {
    tag: r.tag,
    name: r.name,
    brand: r.brand || 'generic',
    model: r.model,
    controller: r.controller,
    protocol: r.protocol || 'opcua',
    host: r.host,
    port: r.port || 4840,
    endpoint_url: r.endpoint_url,
    username: r.username,
    password: r.password,
    plc_ref: r.plc_ref || '',
    notes: r.notes || '',
    variables: (r.variables || []).map((v) => ({
      name: v.name || '',
      role: v.role || 'io',
      io_direction: v.io_direction || '',
      address: v.address || '',
      data_type: v.data_type || '',
      description: v.description || '',
    })),
  };
}

function formatValue(value: boolean | number | string | null | undefined): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'boolean') return value ? 'ON' : 'OFF';
  if (typeof value === 'number') return Number.isInteger(value) ? String(value) : value.toFixed(2);
  return String(value);
}

function valueTone(role: string, value: boolean | number | string | null | undefined): string {
  if (value === null || value === undefined) return 'text-slate-500';
  if (role === 'error') return value ? 'text-rose-400' : 'text-emerald-300';
  if (role === 'servo_on' || role === 'sync' || role === 'state') {
    if (typeof value === 'boolean') return value ? 'text-emerald-300' : 'text-slate-400';
    const s = String(value).toLowerCase();
    if (['auto', 'run', 'running', 'ok', 'on', 'true', 'remote'].some((k) => s.includes(k))) return 'text-emerald-300';
  }
  if (typeof value === 'boolean') return value ? 'text-emerald-300' : 'text-slate-400';
  return 'text-sky-300';
}

export function RobotsPanel() {
  const { activeProjectId, signals } = useProjectStore();
  const { showToast } = useUiStore();
  const [templates, setTemplates] = useState<RobotBrandTemplate[]>([]);
  const [robots, setRobots] = useState<RobotAsset[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [form, setForm] = useState<RobotForm>(emptyForm());
  const [live, setLive] = useState<RobotLiveResponse | null>(null);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);
  const [showAdd, setShowAdd] = useState(false);
  const [newTag, setNewTag] = useState('');
  const [newBrand, setNewBrand] = useState('abb');
  const [importing, setImporting] = useState(false);
  const [preview, setPreview] = useState<RobotBackupPreview | null>(null);
  const [samples, setSamples] = useState<RobotBackupSample[]>([]);

  const selected = useMemo(() => robots.find((r) => r.id === selectedId) ?? null, [robots, selectedId]);
  const template = useMemo(
    () => templates.find((t) => t.id === form.brand) ?? templates.find((t) => t.id === 'generic') ?? null,
    [templates, form.brand],
  );
  const signalCount = signals.length;

  const protocolForBrand = (brand: string): string => {
    const tpl = templates.find((t) => t.id === brand);
    return tpl?.default_protocol || 'opcua';
  };
  const portForBrandProtocol = (brand: string, protocol: string): number => {
    const tpl = templates.find((t) => t.id === brand);
    if (tpl?.default_port && (!tpl.default_protocol || tpl.default_protocol === protocol)) {
      return tpl.default_port;
    }
    return protocol === 'opcua' ? 4840 : 44818;
  };

  const loadRobots = async (projectId: number, select?: number) => {
    setLoading(true);
    try {
      const list = await api.listRobots(projectId);
      setRobots(list);
      if (select) setSelectedId(select);
      else if (!selectedId && list.length > 0) setSelectedId(list[0].id);
      else if (selectedId && !list.some((r) => r.id === selectedId)) setSelectedId(list[0]?.id ?? null);
    } catch (e) {
      showToast(`Error cargando robots: ${(e as Error).message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    api
      .getRobotTemplates()
      .then((res) => setTemplates(res.templates))
      .catch(() => setTemplates([]));
    api
      .getRobotBackupSamples()
      .then((res) => setSamples(res.samples))
      .catch(() => setSamples([]));
  }, []);

  useEffect(() => {
    if (!activeProjectId) {
      setRobots([]);
      setSelectedId(null);
      return;
    }
    setSelectedId(null);
    setPreview(null);
    void loadRobots(activeProjectId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProjectId]);

  useEffect(() => {
    if (selected) {
      setForm(toForm(selected));
      setPreview(null);
    } else {
      setForm(emptyForm(newBrand));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, robots]);

  useEffect(() => {
    if (!selected) {
      setLive(null);
      return;
    }
    let cancelled = false;
    let timer: number | undefined;
    const tick = async () => {
      try {
        const res = await api.getRobotLive(selected.id);
        if (!cancelled) setLive(res);
      } catch (e) {
        if (!cancelled) {
          setLive({
            robot_id: selected.id,
            protocol: selected.protocol,
            connected: false,
            error: (e as Error).message,
            read_at: new Date().toISOString(),
            values: {},
          });
        }
      } finally {
        if (!cancelled) timer = window.setTimeout(tick, 1500);
      }
    };
    void tick();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected?.id, selected?.updated_at, selected?.protocol, selected?.host, selected?.port, selected?.endpoint_url]);

  const updateForm = (patch: Partial<RobotForm>) => setForm((prev) => ({ ...prev, ...patch }));

  const updateVariable = (index: number, patch: Partial<RobotVariable>) =>
    setForm((prev) => ({
      ...prev,
      variables: prev.variables.map((v, i) => (i === index ? { ...v, ...patch } : v)),
    }));

  const addVariable = (role = 'io') => {
    const v: RobotVariable = {
      name: role === 'io' ? `E/S ${form.variables.length + 1}` : ROLE_LABEL[role] || role,
      role,
      io_direction: role === 'io' ? 'DI' : '',
      address: '',
      data_type: role === 'io' ? 'BOOL' : '',
      description: '',
    };
    setForm((prev) => ({ ...prev, variables: [...prev.variables, v] }));
  };

  const removeVariable = (index: number) =>
    setForm((prev) => ({ ...prev, variables: prev.variables.filter((_v, i) => i !== index) }));

  const addTemplateStateVars = () => {
    setForm((prev) => {
      const existing = new Set(prev.variables.map((v) => v.role));
      const additions: RobotVariable[] = ROLE_STATE_KEYS.filter((r) => !existing.has(r)).map((r) => ({
        name: ROLE_LABEL[r] || r,
        role: r,
        io_direction: '',
        address: '',
        data_type: '',
        description: template?.role_hints?.[r] || '',
      }));
      if (additions.length === 0) {
        showToast('Las variables de estado de la plantilla ya están añadidas', 'info');
        return prev;
      }
      showToast(`Añadidas ${additions.length} variables de plantilla; completa sus direcciones`, 'info');
      return { ...prev, variables: [...prev.variables, ...additions] };
    });
  };

  const createRobot = async () => {
    if (!activeProjectId) return;
    if (!newTag.trim()) {
      showToast('Indica un tag para el robot', 'warn');
      return;
    }
    try {
      const brandProtocol = protocolForBrand(newBrand);
      const created = await api.createRobot(activeProjectId, {
        tag: newTag.trim(),
        name: newTag.trim(),
        brand: newBrand,
        protocol: brandProtocol,
        port: portForBrandProtocol(newBrand, brandProtocol),
      });
      setNewTag('');
      setShowAdd(false);
      await loadRobots(activeProjectId, created.id);
      showToast(`Robot ${created.tag} creado`, 'ok');
    } catch (e) {
      showToast(`Error creando robot: ${(e as Error).message}`, 'error');
    }
  };

  const saveRobot = async () => {
    if (!selected) return;
    setSaving(true);
    try {
      const updated = await api.updateRobot(selected.id, {
        ...form,
        port: Number(form.port) || 4840,
        variables: form.variables,
      });
      setRobots((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      showToast(`Robot ${updated.tag} guardado`, 'ok');
    } catch (e) {
      showToast(`Error guardando robot: ${(e as Error).message}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  const deleteRobot = async () => {
    if (!selected) return;
    if (!window.confirm(`¿Eliminar el robot ${selected.tag} y sus variables?`)) return;
    try {
      await api.deleteRobot(selected.id);
      setSelectedId(null);
      if (activeProjectId) await loadRobots(activeProjectId);
      showToast('Robot eliminado', 'info');
    } catch (e) {
      showToast(`Error eliminando robot: ${(e as Error).message}`, 'error');
    }
  };

  const applyBackupFiles = async (files: File[], brandHint?: string) => {
    if (!activeProjectId || files.length === 0) return;
    setImporting(true);
    setPreview(null);
    try {
      const hint = brandHint ?? (form.brand === 'generic' ? '' : form.brand);
      const res = await api.importRobotBackupPreview(activeProjectId, files, hint);
      setPreview(res);
      showToast(
        `Backup ${res.brand_label}: ${res.summary.robot_signals} señales (${res.summary.matched} coinciden)`,
        'ok',
      );
    } catch (e) {
      showToast(`Error leyendo backup: ${(e as Error).message}`, 'error');
    } finally {
      setImporting(false);
    }
  };

  const handleBackupFiles = async (fileList: FileList | null) => {
    if (!fileList) return;
    await applyBackupFiles(Array.from(fileList));
  };

  const loadBackupSample = async (sample: RobotBackupSample) => {
    const file = new File([sample.content], sample.filename, { type: 'text/plain' });
    await applyBackupFiles([file], sample.brand);
  };

  const applyBackup = () => {
    if (!preview) return;
    const existing = new Set(form.variables.map((v) => `${v.name.toLowerCase()}|${v.address.toLowerCase()}`));
    const additions: RobotVariable[] = preview.signals
      .filter((s) => !existing.has(`${s.name.toLowerCase()}|${s.address.toLowerCase()}`))
      .map((s) => ({
        name: s.name,
        role: s.inferred_role || 'io',
        io_direction: s.io_type,
        address: s.address,
        data_type: ['AI', 'AO', 'GI', 'GO'].includes(s.io_type) ? 'INT' : 'BOOL',
        description: `Backup ${s.source_file}${s.matched_tag ? ` · PLC ${s.matched_tag}` : ''}`,
      }));
    setForm((prev) => ({ ...prev, variables: [...prev.variables, ...additions] }));
    setPreview(null);
    showToast(`${additions.length} señales añadidas al robot; revisa y pulsa Guardar`, 'ok');
  };

  const liveValue = (index: number): boolean | number | string | null | undefined => {
    if (!live) return undefined;
    return live.values[String(index)];
  };

  if (!activeProjectId) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
        Selecciona un proyecto para gestionar robots.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
            <Bot className="h-5 w-5 text-amber-400" /> Robots
          </h2>
          <p className="text-xs text-slate-400">
            Panel genérico OPC UA / CIP, variables de estado y E/S, plantillas por marca e importador de backups.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowAdd((v) => !v)}
          className="min-h-[42px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-extrabold flex items-center gap-2"
        >
          <Plus className="h-4 w-4" /> Añadir robot
        </button>
      </div>

      {showAdd && (
        <div className="rounded-2xl border border-amber-500/40 bg-slate-900 p-4 flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[160px]">
            <label className="block text-[11px] font-bold uppercase text-slate-400 mb-1">Tag del robot</label>
            <input
              value={newTag}
              onChange={(e) => setNewTag(e.target.value)}
              placeholder="ROB1"
              className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
            />
          </div>
          <div className="w-[190px]">
            <label className="block text-[11px] font-bold uppercase text-slate-400 mb-1">Marca</label>
            <SearchableSelect
              value={newBrand}
              onChange={setNewBrand}
              options={templates.map((t) => ({ value: t.id, label: t.label }))}
              buttonClassName="min-h-[42px] text-xs"
              ariaLabel="Marca del robot"
            />
          </div>
          <button
            type="button"
            onClick={() => void createRobot()}
            className="min-h-[42px] px-4 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-extrabold"
          >
            Crear
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-[280px_minmax(0,1fr)] gap-4">
        <div className="space-y-2">
          {loading && robots.length === 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 text-xs text-slate-400">
              Cargando robots...
            </div>
          )}
          {!loading && robots.length === 0 && (
            <div className="rounded-xl border border-dashed border-slate-700 bg-slate-900/60 p-5 text-center text-xs text-slate-400">
              Sin robots registrados. Añade uno para mapear sus variables o importar un backup.
            </div>
          )}
          {robots.map((r) => {
            const active = r.id === selectedId;
            return (
              <button
                key={r.id}
                type="button"
                onClick={() => setSelectedId(r.id)}
                className={`w-full text-left rounded-xl border p-3 transition ${
                  active
                    ? 'border-amber-400 bg-amber-500/10'
                    : 'border-slate-800 bg-slate-900 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-extrabold text-sm text-white truncate">{r.tag}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold text-slate-300">
                    {r.variable_count ?? r.variables?.length ?? 0} vars
                  </span>
                </div>
                <div className="text-[11px] text-slate-400 truncate">
                  {r.brand.toUpperCase()} · {r.protocol.replace('_', ' ')}
                  {r.host ? ` · ${r.host}` : ''}
                </div>
              </button>
            );
          })}
        </div>

        {selected && (
          <div className="space-y-4 min-w-0">
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-base font-extrabold text-white">{selected.tag}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-bold text-slate-300">
                    {template?.label || selected.brand}
                  </span>
                  <span className="rounded border border-slate-700 px-2 py-0.5 text-[10px] font-bold text-slate-300">
                    {PROTOCOL_OPTIONS.find((p) => p.id === form.protocol)?.label || form.protocol}
                  </span>
                  {live && (
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-extrabold ${
                        live.connected
                          ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                          : 'border-rose-500/50 bg-rose-500/15 text-rose-300'
                      }`}
                    >
                      <span className={`h-1.5 w-1.5 rounded-full ${live.connected ? 'bg-emerald-400' : 'bg-rose-400'}`} />
                      {live.connected ? 'Conectado' : 'Sin conexión'}
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void saveRobot()}
                    disabled={saving}
                    className="min-h-[38px] px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-extrabold flex items-center gap-1.5"
                  >
                    <Save className="h-4 w-4" /> {saving ? 'Guardando...' : 'Guardar'}
                  </button>
                  <button
                    type="button"
                    onClick={() => void deleteRobot()}
                    className="min-h-[38px] px-2.5 rounded-lg border border-rose-500/40 bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 text-xs font-bold"
                    title="Eliminar robot"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                <div>
                  <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Tag</label>
                  <input
                    value={form.tag}
                    onChange={(e) => updateForm({ tag: e.target.value })}
                    className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Marca</label>
                  <SearchableSelect
                    value={form.brand}
                    onChange={(v) => {
                      const proto = protocolForBrand(v);
                      updateForm({ brand: v, protocol: proto, port: portForBrandProtocol(v, proto) });
                    }}
                    options={templates.map((t) => ({ value: t.id, label: t.label }))}
                    buttonClassName="min-h-[38px] text-xs"
                    ariaLabel="Marca"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Modelo</label>
                  <input
                    value={form.model}
                    onChange={(e) => updateForm({ model: e.target.value })}
                    placeholder="IRB 2600 / KR 10 / M-20iD..."
                    className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Controlador</label>
                  <input
                    value={form.controller}
                    onChange={(e) => updateForm({ controller: e.target.value })}
                    className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Protocolo</label>
                  <SearchableSelect
                    value={form.protocol}
                    onChange={(v) => updateForm({ protocol: v, port: portForBrandProtocol(form.brand, v) })}
                    options={PROTOCOL_OPTIONS.map((p) => ({ value: p.id, label: p.label }))}
                    buttonClassName="min-h-[38px] text-xs"
                    ariaLabel="Protocolo"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Host / IP</label>
                  <input
                    value={form.host}
                    onChange={(e) => updateForm({ host: e.target.value })}
                    placeholder="192.168.0.20"
                    className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs font-mono-ind text-white"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Puerto</label>
                  <input
                    type="number"
                    value={form.port}
                    onChange={(e) => updateForm({ port: Number(e.target.value) || 0 })}
                    className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs font-mono-ind text-white"
                  />
                </div>
                <div>
                  <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Ref. PLC</label>
                  <input
                    value={form.plc_ref}
                    onChange={(e) => updateForm({ plc_ref: e.target.value })}
                    placeholder="PLC.PROFINET / ROB[1]"
                    className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs font-mono-ind text-white"
                  />
                </div>
                {form.protocol === 'opcua' && (
                  <>
                    <div className="sm:col-span-2 lg:col-span-2">
                      <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Endpoint OPC UA (opcional)</label>
                      <input
                        value={form.endpoint_url}
                        onChange={(e) => updateForm({ endpoint_url: e.target.value })}
                        placeholder="opc.tcp://192.168.0.20:4840"
                        className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs font-mono-ind text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Usuario</label>
                      <input
                        value={form.username}
                        onChange={(e) => updateForm({ username: e.target.value })}
                        className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Contraseña</label>
                      <input
                        type="password"
                        value={form.password}
                        onChange={(e) => updateForm({ password: e.target.value })}
                        className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs text-white"
                      />
                    </div>
                  </>
                )}
              </div>

              {live?.error && (
                <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 px-3 py-2 text-[11px] text-rose-200 flex items-start gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" /> {live.error}
                </div>
              )}
            </div>

            {/* Live status cards */}
            <div className="grid grid-cols-2 md:grid-cols-3 gap-2.5">
              {ROLE_STATE_KEYS.map((role) => {
                const idx = form.variables.findIndex((v) => v.role === role);
                const variable = idx >= 0 ? form.variables[idx] : null;
                const value = idx >= 0 ? liveValue(idx) : undefined;
                return (
                  <div key={role} className="rounded-xl border border-slate-800 bg-slate-900 p-3">
                    <div className="flex items-center justify-between gap-2 text-[10px] font-extrabold uppercase tracking-wide text-slate-500">
                      <span className="flex items-center gap-1.5">
                        {role === 'state' && <Activity className="h-3.5 w-3.5 text-sky-400" />}
                        {role === 'program' && <FileCode2 className="h-3.5 w-3.5 text-amber-400" />}
                        {role === 'error' && <AlertTriangle className="h-3.5 w-3.5 text-rose-400" />}
                        {role === 'servo_on' && <Power className="h-3.5 w-3.5 text-emerald-400" />}
                        {role === 'sync' && <RefreshCw className="h-3.5 w-3.5 text-sky-400" />}
                        {role === 'cycle_time' && <Timer className="h-3.5 w-3.5 text-violet-400" />}
                        {ROLE_LABEL[role] || role}
                      </span>
                      {variable?.address && <span className="normal-case font-mono-ind text-[9px] text-slate-600">{variable.name}</span>}
                    </div>
                    <div className={`mt-1 text-xl font-black font-mono-ind truncate ${valueTone(role, value)}`}>
                      {!variable ? '—' : formatValue(value)}
                    </div>
                    {!variable && <div className="text-[10px] text-slate-600">Sin variable asignada</div>}
                  </div>
                );
              })}
            </div>

            {/* Template hints */}
            {template && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-[11px] text-slate-400 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-extrabold text-slate-200 flex items-center gap-1.5">
                    <Cpu className="h-3.5 w-3.5 text-amber-400" /> Plantilla {template.label}
                  </span>
                  <button
                    type="button"
                    onClick={addTemplateStateVars}
                    className="min-h-[32px] px-2.5 rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 text-[11px] font-bold"
                  >
                    Añadir variables de estado de la plantilla
                  </button>
                </div>
                {template.connection_note && (
                  <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-2.5 py-1.5 text-[11px] text-sky-200">
                    {template.connection_note}
                  </div>
                )}
                <div>{template.notes}</div>
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(template.role_hints || {}).map(([role, hint]) => (
                    <span key={role} className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px]">
                      <b className="text-slate-300">{ROLE_LABEL[role] || role}:</b> {hint}
                    </span>
                  ))}
                </div>
                <div className="text-[10px] text-slate-500">
                  Prefijos E/S: {Object.entries(template.io_prefixes || {}).map(([k, v]) => `${k}=${v}`).join(' · ')}
                </div>
              </div>
            )}

            {/* Backup import */}
            <div className="hidden md:block rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-extrabold text-white flex items-center gap-2">
                    <Upload className="h-4 w-4 text-sky-400" /> Importar backup del robot
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    Sube los archivos del backup (o un ZIP). Se extraen las E/S y se cruzan con las {signalCount} señales del PLC.
                  </p>
                </div>
                <label className="cursor-pointer min-h-[38px] px-3 rounded-lg border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-sky-300 text-xs font-bold flex items-center gap-2">
                  {importing ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
                  {importing ? 'Analizando...' : 'Seleccionar backup'}
                  <input
                    type="file"
                    multiple
                    accept=".zip,.cfg,.mod,.sys,.src,.dat,.ls,.kl,.vr,.as,.pg,.txt,.csv"
                    className="hidden"
                    onChange={(e) => {
                      void handleBackupFiles(e.target.files);
                      e.target.value = '';
                    }}
                  />
                </label>
              </div>

              {samples.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
                    Ejemplos demo:
                  </span>
                  {samples.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      disabled={importing}
                      onClick={() => void loadBackupSample(s)}
                      className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-[10px] font-bold text-slate-300 hover:border-sky-500/50 hover:bg-sky-500/10 hover:text-sky-200 disabled:opacity-40"
                    >
                      {s.label}
                    </button>
                  ))}
                </div>
              )}

              {preview && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono-ind">
                    <span className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 font-extrabold text-amber-300">
                      {preview.brand_label}
                    </span>
                    <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-emerald-300">
                      {preview.summary.matched} coinciden
                    </span>
                    <span className="rounded bg-amber-500/20 px-2 py-0.5 text-amber-300">
                      {preview.summary.partial} parciales
                    </span>
                    <span className="rounded bg-rose-500/20 px-2 py-0.5 text-rose-300">
                      {preview.summary.unmatched} sin coincidencia
                    </span>
                    {preview.summary.duplicate_names > 0 && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                        {preview.summary.duplicate_names} nombres duplicados
                      </span>
                    )}
                  </div>
                  {preview.programs && preview.programs.length > 0 && (
                    <div className="rounded-lg border border-slate-700 bg-slate-950/60 px-3 py-2 text-[11px] text-slate-300">
                      <b className="text-slate-200">Programas detectados ({preview.programs.length}):</b>{' '}
                      {preview.programs.slice(0, 12).join(', ')}
                      {preview.programs.length > 12 ? ` … +${preview.programs.length - 12}` : ''}
                    </div>
                  )}
                  {preview.warnings.length > 0 && (
                    <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-200">
                      {preview.warnings.map((w, i) => (
                        <div key={i}>· {w}</div>
                      ))}
                    </div>
                  )}
                  {preview.signals.length > 0 && (
                    <div className="max-h-64 overflow-auto rounded-xl border border-slate-800">
                      <table className="w-full text-left text-[11px]">
                        <thead className="sticky top-0 bg-slate-950 text-[10px] uppercase text-slate-400">
                          <tr>
                            <th className="px-2.5 py-2">Señal robot</th>
                            <th className="px-2.5 py-2">Tipo</th>
                            <th className="px-2.5 py-2">Dirección</th>
                            <th className="px-2.5 py-2">Rol sugerido</th>
                            <th className="px-2.5 py-2">PLC</th>
                            <th className="px-2.5 py-2">Estado</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800">
                          {preview.signals.map((s, i) => (
                            <tr key={`${s.name}-${i}`} className="hover:bg-slate-800/30">
                              <td className="px-2.5 py-1.5 font-bold text-slate-100" title={s.description || s.name}>
                                {s.name}
                                {s.description ? <div className="text-[10px] font-normal text-slate-500 truncate max-w-[220px]">{s.description}</div> : null}
                              </td>
                              <td className="px-2.5 py-1.5 font-mono-ind text-slate-300">{s.io_type}</td>
                              <td className="px-2.5 py-1.5 font-mono-ind text-sky-300">{s.address}</td>
                              <td className="px-2.5 py-1.5 text-slate-300">{ROLE_LABEL[s.inferred_role] || s.inferred_role}</td>
                              <td className="px-2.5 py-1.5 text-slate-300">
                                {s.matched_tag ? (
                                  <span title={s.matched_plc_ref || ''}>
                                    {s.matched_tag}
                                    {s.matched_plc_ref ? ` · ${s.matched_plc_ref}` : ''}
                                  </span>
                                ) : (
                                  <span className="text-slate-600">—</span>
                                )}
                              </td>
                              <td className="px-2.5 py-1.5">
                                <span
                                  className={`rounded px-1.5 py-0.5 text-[10px] font-extrabold ${
                                    s.match_status === 'MATCHED'
                                      ? 'bg-emerald-500/20 text-emerald-300'
                                      : s.match_status === 'PARTIAL'
                                        ? 'bg-amber-500/20 text-amber-300'
                                        : 'bg-rose-500/20 text-rose-300'
                                  }`}
                                >
                                  {s.match_status}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={applyBackup}
                      disabled={preview.signals.length === 0}
                      className="min-h-[38px] px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-extrabold flex items-center gap-1.5"
                    >
                      <CheckCircle2 className="h-4 w-4" /> Añadir {preview.signals.length} E/S al robot
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Variables */}
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-extrabold text-white flex items-center gap-2">
                  <Wifi className="h-4 w-4 text-amber-400" /> Variables del robot
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold text-slate-300">
                    {form.variables.length}
                  </span>
                </h3>
                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => addVariable('io')}
                    className="min-h-[34px] px-2.5 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-200 text-[11px] font-bold"
                  >
                    + E/S
                  </button>
                  <button
                    type="button"
                    onClick={() => addVariable('state')}
                    className="min-h-[34px] px-2.5 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-200 text-[11px] font-bold"
                  >
                    + Estado
                  </button>
                </div>
              </div>

              {form.variables.length === 0 ? (
                <div className="text-xs text-slate-500">
                  Sin variables. Añade variables de estado, E/S manualmente o importa un backup.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11px]">
                    <thead className="text-[10px] uppercase text-slate-500">
                      <tr>
                        <th className="px-2 py-1.5">Nombre</th>
                        <th className="px-2 py-1.5">Rol</th>
                        <th className="px-2 py-1.5">Dir.</th>
                        <th className="px-2 py-1.5">Dirección / NodeId / Tag</th>
                        <th className="px-2 py-1.5">Tipo</th>
                        <th className="px-2 py-1.5">Valor</th>
                        <th className="px-2 py-1.5" />
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800">
                      {form.variables.map((v, idx) => (
                        <tr key={idx} className="align-middle">
                          <td className="px-2 py-1.5">
                            <input
                              value={v.name}
                              onChange={(e) => updateVariable(idx, { name: e.target.value })}
                              className="w-full min-w-[120px] min-h-[32px] rounded border border-slate-700 bg-slate-950 px-2 text-[11px] text-white"
                            />
                          </td>
                          <td className="px-2 py-1.5">
                            <select
                              value={v.role}
                              onChange={(e) => updateVariable(idx, { role: e.target.value })}
                              className="min-h-[32px] rounded border border-slate-700 bg-slate-950 px-1.5 text-[11px] text-white"
                            >
                              {ROLE_OPTIONS.map((r) => (
                                <option key={r.id} value={r.id}>
                                  {r.label}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="px-2 py-1.5">
                            <select
                              value={v.io_direction}
                              onChange={(e) => updateVariable(idx, { io_direction: e.target.value })}
                              className="min-h-[32px] rounded border border-slate-700 bg-slate-950 px-1.5 text-[11px] text-white"
                            >
                              {DIRECTION_OPTIONS.map((d) => (
                                <option key={d || 'none'} value={d}>
                                  {d || '—'}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="px-2 py-1.5">
                            <input
                              value={v.address}
                              onChange={(e) => updateVariable(idx, { address: e.target.value })}
                              placeholder={
                                v.role === 'io'
                                  ? 'DI[1] / $IN[1] / di_Start'
                                  : template?.role_hints?.[v.role] || 'ns=2;s="..."'
                              }
                              className="w-full min-w-[180px] min-h-[32px] rounded border border-slate-700 bg-slate-950 px-2 text-[11px] font-mono-ind text-white"
                            />
                          </td>
                          <td className="px-2 py-1.5">
                            <input
                              value={v.data_type}
                              onChange={(e) => updateVariable(idx, { data_type: e.target.value })}
                              placeholder="BOOL"
                              className="w-[74px] min-h-[32px] rounded border border-slate-700 bg-slate-950 px-2 text-[11px] font-mono-ind text-white"
                            />
                          </td>
                          <td className={`px-2 py-1.5 font-mono-ind font-bold whitespace-nowrap ${valueTone(v.role, liveValue(idx))}`}>
                            {formatValue(liveValue(idx))}
                          </td>
                          <td className="px-2 py-1.5">
                            <button
                              type="button"
                              onClick={() => removeVariable(idx)}
                              className="min-h-[30px] min-w-[30px] rounded border border-rose-500/30 bg-rose-500/10 text-rose-300"
                              title="Eliminar variable"
                            >
                              <Trash2 className="h-3.5 w-3.5 mx-auto" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="flex justify-end text-[10px] text-slate-500">
                Los valores se actualizan cada ~1,5 s. Pulsa Guardar para persistir cambios.
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
