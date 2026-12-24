import { useState } from 'react';
import {
  Activity,
  Archive,
  Cpu,
  Eye,
  EyeOff,
  FileSpreadsheet,
  FileText,
  FolderKanban,
  HelpCircle,
  Pencil,
  Plus,
  Rocket,
  Trash2,
  CheckCircle2,
  Database,
  PlugZap,
  Radar,
  RefreshCw,
  Settings2,
  ShieldCheck,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import { useI18n } from '../i18n';
import { SearchableSelect } from '../components/common/SearchableSelect';
import { ImportPage } from './ImportPage';
import { AuditPage } from './AuditPage';
import { ConsistencyPage } from './ConsistencyPage';
import { type ProjectSubTab, useProjectStore, useUiStore } from '../store/stores';
import type {
  AutodetectPlcResult,
  ConnectionTestResult,
  DriverType,
  NetworkAdapter,
  Project,
  SchematicDocument,
  VendorType,
} from '../types';

export function ProjectsPage() {
  const { t } = useI18n();
  const {
    projects,
    activeProjectId,
    schematics,
    fetchSchematics,
    setActiveProject,
    fetchProjects,
    loadDemo,
    loading,
  } = useProjectStore();
  const {
    setActiveTab,
    projectSubTab,
    setProjectSubTab,
    showToast,
    openSchematicViewer,
    setHelpModalOpen,
    selectedSourceIp,
    setSelectedSourceIp,
  } = useUiStore();

  const [schBusy, setSchBusy] = useState(false);
  const [backupBusy, setBackupBusy] = useState(false);

  const handleImportBackupZip = async (file: File) => {
    setBackupBusy(true);
    try {
      const res = await api.importProjectZip(file);
      await fetchProjects();
      await setActiveProject(res.id);
      showToast(
        `Backup importado: ${res.name} (${res.signal_count} señales)`,
        'ok',
      );
    } catch (e) {
      showToast(`Error importando backup .zip: ${(e as Error).message}`, 'error');
    } finally {
      setBackupBusy(false);
    }
  };

  const handleUploadSchematic = async (file: File) => {
    if (!activeProjectId) return;
    setSchBusy(true);
    try {
      const doc = await api.uploadSchematic(activeProjectId, file);
      await fetchSchematics(activeProjectId);
      showToast(`Esquema indexado: ${doc.page_count} págs. · ${doc.bookmark_count} marcadores`, 'ok');
    } catch (e) {
      showToast(`Error indexando PDF: ${(e as Error).message}`, 'error');
    } finally {
      setSchBusy(false);
    }
  };

  const handleDeleteSchematic = async (doc: SchematicDocument) => {
    if (!activeProjectId) return;
    try {
      await api.deleteSchematic(doc.id);
      await fetchSchematics(activeProjectId);
      showToast(`Esquema eliminado: ${doc.filename}`, 'info');
    } catch (e) {
      showToast(`Error eliminando esquema: ${(e as Error).message}`, 'error');
    }
  };

  const [name, setName] = useState('');
  const [customer, setCustomer] = useState('');
  const [machineCode, setMachineCode] = useState('');
  const [vendor, setVendor] = useState<VendorType>('siemens');
  const [driverType, setDriverType] = useState<DriverType>('mock');
  const [host, setHost] = useState('192.168.0.1');
  const [newEndpoint, setNewEndpoint] = useState('');
  const [newUser, setNewUser] = useState('');
  const [newPass, setNewPass] = useState('');
  const [showNewPass, setShowNewPass] = useState(false);
  const [showForm, setShowForm] = useState(false);

  // Project edit / delete confirmation state
  const [editProj, setEditProj] = useState<Project | null>(null);
  const [editName, setEditName] = useState('');
  const [editCustomer, setEditCustomer] = useState('');
  const [editMachineCode, setEditMachineCode] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [editBusy, setEditBusy] = useState(false);
  const [deleteProj, setDeleteProj] = useState<Project | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);

  // Connection editor state
  const [editingProj, setEditingProj] = useState<Project | null>(null);
  const [cDriver, setCDriver] = useState<DriverType>('mock');
  const [cVendor, setCVendor] = useState<VendorType>('siemens');
  const [cHost, setCHost] = useState('192.168.0.1');
  const [cPort, setCPort] = useState(102);
  const [cRack, setCRack] = useState(0);
  const [cSlot, setCSlot] = useState(1);
  const [cEndpoint, setCEndpoint] = useState('');
  const [cUsername, setCUsername] = useState('');
  const [cPassword, setCPassword] = useState('');
  const [showCPass, setShowCPass] = useState(false);
  const [testResult, setTestResult] = useState<ConnectionTestResult | null>(null);
  const [busyConn, setBusyConn] = useState(false);
  const [adapters, setAdapters] = useState<NetworkAdapter[]>([]);
  const [detectBusy, setDetectBusy] = useState(false);
  const [detectResult, setDetectResult] = useState<AutodetectPlcResult | null>(null);

  const openConnEditor = (p: Project) => {
    const conn = p.connections[0];
    setEditingProj(p);
    setCDriver((conn?.driver_type || 'mock') as DriverType);
    setCVendor((conn?.vendor || 'siemens') as VendorType);
    setCHost(conn?.host || '192.168.0.1');
    setCPort(conn?.port || 102);
    setCRack(conn?.rack ?? 0);
    setCSlot(conn?.slot ?? 1);
    setCEndpoint(conn?.endpoint_url || `opc.tcp://${conn?.host || '192.168.0.1'}:4840`);
    setCUsername(conn?.username || '');
    setCPassword(conn?.password || '');
    setShowCPass(false);
    setTestResult(null);
    setDetectResult(null);
    api
      .listNetworkAdapters()
      .then((res) => setAdapters(res.adapters))
      .catch(() => setAdapters([]));
  };

  const handleAutodetect = async () => {
    const targetHost = cHost.trim();
    if (!targetHost) {
      showToast('Introduce primero la IP del PLC', 'warn');
      return;
    }
    setDetectBusy(true);
    setDetectResult(null);
    try {
      const res = await api.autodetectPlc({
        host: targetHost,
        vendor_hint: cVendor,
        source_ip: selectedSourceIp || undefined,
        timeout_ms: 1200,
        preferred_driver: cDriver,
      });
      setDetectResult(res);
      if (res.suggested) {
        showToast(`Protocolo sugerido: ${res.suggested.driver_type.toUpperCase()} (:${res.suggested.port})`, 'ok');
      } else {
        showToast('Sin puertos PLC abiertos detectados', 'warn');
      }
    } catch (e) {
      showToast(`Error autodetectando: ${(e as Error).message}`, 'error');
    } finally {
      setDetectBusy(false);
    }
  };

  const applyDetectedSuggestion = () => {
    const s = detectResult?.suggested;
    if (!s) return;
    setCDriver(s.driver_type);
    setCVendor(s.vendor);
    setCPort(s.port);
    if (s.endpoint_url) {
      setCEndpoint(s.endpoint_url);
    }
    showToast(`Aplicado: ${s.driver_type} (${s.vendor.toUpperCase()}) · puerto ${s.port}`, 'ok');
  };

  const connectionPayload = () => ({
    name: `PLC ${cVendor.toUpperCase()} (${cDriver})`,
    driver_type: cDriver,
    vendor: cVendor,
    host: cHost,
    port: cPort,
    rack: cRack,
    slot: cSlot,
    endpoint_url: cEndpoint,
    username: cUsername,
    password: cPassword,
  });

  const saveConnection = async () => {
    if (!editingProj) return;
    setBusyConn(true);
    try {
      await api.upsertConnection(editingProj.id, connectionPayload());
      await fetchProjects();
      showToast('Conexión PLC actualizada y driver reiniciado', 'ok');
    } catch (e) {
      showToast(`Error: ${(e as Error).message}`, 'error');
    } finally {
      setBusyConn(false);
    }
  };

  const handleTestConn = async (pid: number) => {
    setBusyConn(true);
    try {
      // Test the form values currently shown, not only the saved connection.
      const res = await api.testConnection(pid, {
        driver_type: cDriver,
        vendor: cVendor,
        host: cHost.trim(),
        port: cPort,
        rack: cRack,
        slot: cSlot,
        endpoint_url: cEndpoint,
        username: cUsername,
        password: cPassword,
      });
      setTestResult(res);
      showToast(
        res.tcp.reachable
          ? `TCP OK (${res.tcp.latency_ms} ms)`
          : `Sin respuesta TCP: ${res.tcp.error || 'timeout'}`,
        res.tcp.reachable ? 'ok' : 'warn',
      );
    } catch (e) {
      showToast(`Error: ${(e as Error).message}`, 'error');
    } finally {
      setBusyConn(false);
    }
  };

  const handleReconnect = async (pid: number) => {
    setBusyConn(true);
    try {
      // "Reconectar" aplica la configuración visible del formulario (driver incluido) y
      // reinicia el runtime para que el PLC real y el encabezado usen ese driver.
      await api.upsertConnection(pid, connectionPayload());
      await fetchProjects();
      showToast(`Reconectado con ${cDriver.toUpperCase()}`, 'ok');
    } catch (e) {
      showToast(`Error reconectando: ${(e as Error).message}`, 'error');
    } finally {
      setBusyConn(false);
    }
  };

  const handleLoadDemo = async () => {
    try {
      const p = await loadDemo();
      showToast(`Proyecto demo listo: ${p.name}`, 'ok');
      setActiveTab('iocheck');
    } catch (e) {
      showToast(`Error cargando demo: ${(e as Error).message}`, 'error');
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      const proj = await api.createProject({
        name: name.trim(),
        customer: customer.trim(),
        machine_code: machineCode.trim(),
        connection: {
          name: `PLC ${vendor.toUpperCase()}`,
          driver_type: driverType,
          vendor,
          host,
          port: driverType === 'omron_cip' ? 44818 : driverType === 'opcua' ? 4840 : 102,
          rack: 0,
          slot: 1,
          endpoint_url: driverType === 'opcua' ? newEndpoint || `opc.tcp://${host}:4840` : '',
          username: driverType === 'opcua' ? newUser : '',
          password: driverType === 'opcua' ? newPass : '',
        },
      });
      await fetchProjects();
      await setActiveProject(proj.id);
      setName('');
      setCustomer('');
      setMachineCode('');
      setNewEndpoint('');
      setNewUser('');
      setNewPass('');
      setShowForm(false);
      showToast(`Proyecto "${proj.name}" creado`, 'ok');
    } catch (err) {
      showToast(`Error: ${(err as Error).message}`, 'error');
    }
  };

  const openEditProject = (p: Project) => {
    setEditProj(p);
    setEditName(p.name);
    setEditCustomer(p.customer || '');
    setEditMachineCode(p.machine_code || '');
    setEditDescription(p.description || '');
  };

  const handleSaveProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editProj || !editName.trim()) return;
    setEditBusy(true);
    try {
      await api.updateProject(editProj.id, {
        name: editName.trim(),
        customer: editCustomer.trim(),
        machine_code: editMachineCode.trim(),
        description: editDescription.trim(),
      });
      await fetchProjects();
      setEditProj(null);
      showToast('Proyecto actualizado', 'ok');
    } catch (err) {
      showToast(`Error actualizando proyecto: ${(err as Error).message}`, 'error');
    } finally {
      setEditBusy(false);
    }
  };

  const handleDelete = (p: Project) => setDeleteProj(p);

  const confirmDeleteProject = async () => {
    if (!deleteProj) return;
    setDeleteBusy(true);
    try {
      await api.deleteProject(deleteProj.id);
      await fetchProjects();
      setDeleteProj(null);
      showToast('Proyecto eliminado', 'info');
    } catch (err) {
      showToast(`Error eliminando proyecto: ${(err as Error).message}`, 'error');
    } finally {
      setDeleteBusy(false);
    }
  };

  return (
    <div className="space-y-2">
      {/* Sub-navigation for Proyecto hub */}
      <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 pt-4">
        <div className="inline-flex flex-wrap rounded-xl border border-slate-800 bg-slate-900 p-1 gap-1">
          {[
            { id: 'list' as ProjectSubTab, label: t('proj.tab.list'), icon: FolderKanban },
            { id: 'import' as ProjectSubTab, label: t('proj.tab.import'), icon: Upload },
            { id: 'audit' as ProjectSubTab, label: t('proj.tab.audit'), icon: FileSpreadsheet },
            { id: 'check' as ProjectSubTab, label: t('proj.tab.check'), icon: ShieldCheck },
          ].map((st) => {
            const Icon = st.icon;
            const active = projectSubTab === st.id;
            return (
              <button
                key={st.id}
                type="button"
                onClick={() => setProjectSubTab(st.id)}
                className={`min-h-[42px] px-3.5 rounded-lg text-xs sm:text-sm font-bold flex items-center gap-2 transition ${
                  active ? 'bg-amber-500 text-slate-950 shadow' : 'text-slate-300 hover:bg-slate-800'
                }`}
              >
                <Icon className="h-4 w-4" />
                {st.label}
              </button>
            );
          })}
        </div>
      </div>

      {projectSubTab === 'import' && <ImportPage />}
      {projectSubTab === 'audit' && <AuditPage />}
      {projectSubTab === 'check' && <ConsistencyPage />}

      {projectSubTab === 'list' && (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 lg:py-5 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-white">{t('proj.title')}</h1>
          <p className="text-sm text-slate-400">
            Siemens S7-1200/1500, Omron NJ/NX, Rockwell Logix, redes ASi, IO-Link y ConveyLinx en una sola herramienta local.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={handleLoadDemo}
            disabled={loading}
            className="min-h-[48px] px-4 flex items-center gap-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold text-sm shadow-lg shadow-amber-500/20"
          >
            <Rocket className="h-5 w-5" />
            Cargar Proyecto Demo
          </button>
          <label className="cursor-pointer min-h-[48px] px-4 flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 font-bold text-sm">
            <Archive className="h-5 w-5" />
            {backupBusy ? 'Importando...' : 'Importar proyecto (.zip)'}
            <input
              type="file"
              accept=".zip,application/zip"
              disabled={backupBusy}
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleImportBackupZip(f);
                e.target.value = '';
              }}
            />
          </label>
          <button
            onClick={() => setShowForm(!showForm)}
            className="min-h-[48px] px-4 flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-100 font-bold text-sm"
          >
            <Plus className="h-5 w-5 text-sky-400" />
            {t('proj.new')}
          </button>
        </div>
      </div>

      <div className="flex items-start gap-2 rounded-xl border border-slate-800 bg-slate-900/70 px-3.5 py-2.5 text-[11px] text-slate-400">
        <Archive className="h-4 w-4 shrink-0 text-emerald-400" />
        <span>
          <b className="text-slate-200">Exportar .zip</b> genera un backup completo del proyecto (señales, conectores,
          robots, topología, fotos, PDFs y checklist). El botón <b className="text-slate-200">Importar proyecto (.zip)</b>{' '}
          lo restaura en este u otro equipo. Las contraseñas no se incluyen en el .zip.
        </span>
      </div>

      {showForm && (
        <form onSubmit={handleCreate} className="rounded-2xl border border-slate-700 bg-slate-900 p-5 space-y-4">
          <h2 className="text-base font-bold text-white">{t('proj.createTitle')}</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Nombre *</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Ej: Línea Paletizado L02"
                className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Cliente</label>
              <input
                value={customer}
                onChange={(e) => setCustomer(e.target.value)}
                placeholder="Ej: Planta Norte"
                className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Código Máquina</label>
              <input
                value={machineCode}
                onChange={(e) => setMachineCode(e.target.value)}
                placeholder="Ej: PAL-02"
                className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono-ind text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Plataforma PLC</label>
              <SearchableSelect
                value={vendor}
                onChange={(val) => setVendor(val as VendorType)}
                options={[
                  { value: 'siemens', label: 'Siemens (TIA Portal · 0–27648)' },
                  { value: 'omron', label: 'Omron (Sysmac · 0–8000)' },
                  { value: 'rockwell', label: 'Rockwell (Studio 5000 · 0–16383)' },
                ]}
                searchPlaceholder="Buscar plataforma..."
                buttonClassName="min-h-[44px]"
                ariaLabel="Plataforma PLC"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Driver</label>
              <SearchableSelect
                value={driverType}
                onChange={(val) => setDriverType(val as DriverType)}
                options={[
                  { value: 'mock', label: 'MockPLCDriver (Simulador)' },
                  { value: 'opcua', label: 'OPC UA (Siemens / Omron)' },
                  { value: 'siemens_s7', label: 'Siemens S7 (snap7)' },
                  { value: 'omron_cip', label: 'Omron EtherNet/IP CIP (pycomm3)' },
                  { value: 'rockwell_logix', label: 'Rockwell Logix CIP (pycomm3)' },
                ]}
                searchPlaceholder="Buscar driver..."
                buttonClassName="min-h-[44px]"
                ariaLabel="Driver PLC"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">IP PLC</label>
              <input
                value={host}
                onChange={(e) => setHost(e.target.value)}
                className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono-ind text-white"
              />
            </div>
            {driverType === 'opcua' && (
              <>
                <div className="md:col-span-1">
                  <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Endpoint OPC UA</label>
                  <input
                    value={newEndpoint}
                    onChange={(e) => setNewEndpoint(e.target.value)}
                    placeholder={`opc.tcp://${host}:4840`}
                    className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono-ind text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Usuario OPC UA</label>
                  <input
                    value={newUser}
                    onChange={(e) => setNewUser(e.target.value)}
                    placeholder="Opcional (vacío = anónimo)"
                    autoComplete="off"
                    className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Contraseña OPC UA</label>
                  <div className="relative">
                    <input
                      type={showNewPass ? 'text' : 'password'}
                      value={newPass}
                      onChange={(e) => setNewPass(e.target.value)}
                      placeholder="Contraseña"
                      autoComplete="new-password"
                      className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 pl-3 pr-10 text-sm text-white"
                    />
                    <button
                      type="button"
                      onClick={() => setShowNewPass(!showNewPass)}
                      className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-white"
                    >
                      {showNewPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="min-h-[44px] px-4 rounded-lg border border-slate-700 text-sm font-semibold text-slate-300"
            >
              Cancelar
            </button>
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 font-extrabold text-sm"
            >
              Guardar Proyecto
            </button>
          </div>
        </form>
      )}

      {/* PLC Connection Editor Modal */}
      {editingProj && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
          onClick={() => setEditingProj(null)}
        >
          <div
            className="w-full max-w-2xl max-h-[92vh] overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 p-6 space-y-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
                <Settings2 className="h-5 w-5 text-amber-400" />
                Conexión PLC — {editingProj.name}
              </h2>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setHelpModalOpen(true)}
                  className="min-h-[34px] px-2.5 rounded-lg border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-sky-300 text-xs font-bold inline-flex items-center gap-1"
                  title="Abrir guía de conexión Siemens / Omron / Rockwell"
                >
                  <HelpCircle className="h-3.5 w-3.5" /> Guía de conexión
                </button>
                <button
                  onClick={() => setEditingProj(null)}
                  className="rounded-lg px-2 py-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  ✕
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Driver</label>
                <SearchableSelect
                  value={cDriver}
                  onChange={(val) => {
                    const d = val as DriverType;
                    setCDriver(d);
                    if (d === 'siemens_s7') setCPort(102);
                    if (d === 'opcua') setCPort(4840);
                    if (d === 'omron_cip' || d === 'rockwell_logix') setCPort(44818);
                  }}
                  options={[
                    { value: 'mock', label: 'MockPLCDriver (Simulador)' },
                    { value: 'opcua', label: 'OPC UA (asyncua)' },
                    { value: 'siemens_s7', label: 'Siemens S7 clásico (snap7)' },
                    { value: 'omron_cip', label: 'Omron EtherNet/IP CIP (pycomm3)' },
                    { value: 'rockwell_logix', label: 'Rockwell Logix CIP (pycomm3)' },
                  ]}
                  searchPlaceholder="Buscar driver..."
                  buttonClassName="min-h-[42px]"
                  ariaLabel="Driver conexión PLC"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Fabricante</label>
                <SearchableSelect
                  value={cVendor}
                  onChange={(val) => setCVendor(val as VendorType)}
                  options={[
                    { value: 'siemens', label: 'Siemens (0–27648)' },
                    { value: 'omron', label: 'Omron (0–8000)' },
                    { value: 'rockwell', label: 'Rockwell (0–16383)' },
                  ]}
                  searchPlaceholder="Buscar fabricante..."
                  buttonClassName="min-h-[42px]"
                  ariaLabel="Fabricante PLC"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Host / IP</label>
                <input
                  value={cHost}
                  onChange={(e) => setCHost(e.target.value)}
                  className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono-ind text-white"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Puerto</label>
                <input
                  type="number"
                  value={cPort}
                  onChange={(e) => setCPort(Number(e.target.value))}
                  className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono-ind text-white"
                />
              </div>
              {(cDriver === 'siemens_s7' || cDriver === 'rockwell_logix') && (
                <>
                  {cDriver === 'siemens_s7' && (
                    <div>
                      <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Rack</label>
                      <input
                        type="number"
                        value={cRack}
                        onChange={(e) => setCRack(Number(e.target.value))}
                        className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono-ind text-white"
                      />
                    </div>
                  )}
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                      Slot {cDriver === 'rockwell_logix' ? '(0 CompactLogix)' : ''}
                    </label>
                    <input
                      type="number"
                      value={cSlot}
                      onChange={(e) => setCSlot(Number(e.target.value))}
                      className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono-ind text-white"
                    />
                  </div>
                </>
              )}
              {cDriver === 'opcua' && (
                <>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Endpoint URL</label>
                    <input
                      value={cEndpoint}
                      onChange={(e) => setCEndpoint(e.target.value)}
                      placeholder="opc.tcp://192.168.0.1:4840"
                      className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm font-mono-ind text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Usuario OPC UA</label>
                    <input
                      value={cUsername}
                      onChange={(e) => setCUsername(e.target.value)}
                      placeholder="Opcional (vacío = anónimo)"
                      autoComplete="off"
                      className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">Contraseña OPC UA</label>
                    <div className="relative">
                      <input
                        type={showCPass ? 'text' : 'password'}
                        value={cPassword}
                        onChange={(e) => setCPassword(e.target.value)}
                        placeholder="Contraseña"
                        autoComplete="new-password"
                        className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 pl-3 pr-10 text-sm text-white"
                      />
                      <button
                        type="button"
                        onClick={() => setShowCPass(!showCPass)}
                        className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-white"
                      >
                        {showCPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                      </button>
                    </div>
                  </div>
                </>
              )}
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold uppercase text-slate-400 mb-1">
                  Tarjeta de red (NIC / USB Wi-Fi) para pruebas y ping
                </label>
                <SearchableSelect
                  value={selectedSourceIp}
                  onChange={(val) => setSelectedSourceIp(val)}
                  options={[
                    { value: '', label: 'Automática (ruta por defecto de Windows)' },
                    ...adapters.map((a) => ({
                      value: a.ip,
                      label: a.label,
                      sublabel: a.status !== 'Up' ? `Estado: ${a.status}` : undefined,
                      keywords: `${a.name} ${a.ip} ${a.description}`,
                    })),
                  ]}
                  searchPlaceholder="Buscar adaptador o IP..."
                  buttonClassName="min-h-[42px] text-xs"
                  ariaLabel="Tarjeta de red para pruebas PLC"
                />
              </div>
            </div>

            {detectResult && (
              <div
                className={`rounded-xl border p-3.5 text-xs space-y-2.5 ${
                  detectResult.suggested
                    ? 'border-emerald-500/50 bg-emerald-950/25 text-emerald-100'
                    : detectResult.ping_ok
                      ? 'border-amber-500/50 bg-amber-950/25 text-amber-100'
                      : 'border-rose-500/50 bg-rose-950/25 text-rose-100'
                }`}
              >
                <div className="flex flex-wrap items-center gap-1.5 font-mono-ind">
                  <span
                    className={`rounded px-2 py-0.5 text-[10px] font-extrabold ${
                      detectResult.ping_ok
                        ? 'bg-emerald-500/25 text-emerald-300'
                        : 'bg-rose-600/25 text-rose-300'
                    }`}
                  >
                    ICMP {detectResult.ping_ok ? `OK (${detectResult.ping_latency_ms} ms)` : 'FAIL'}
                  </span>
                  {detectResult.ports.map((pr) => (
                    <span
                      key={pr.port}
                      title={pr.error || pr.label}
                      className={`rounded px-2 py-0.5 text-[10px] font-extrabold ${
                        pr.open
                          ? 'bg-emerald-500 text-slate-950'
                          : 'bg-slate-800 text-slate-400'
                      }`}
                    >
                      :{pr.port} {pr.label} {pr.open ? 'ABIERTO' : 'CERRADO'}
                    </span>
                  ))}
                </div>
                <div className="leading-snug text-slate-200">{detectResult.message}</div>
                {detectResult.suggested && (
                  <button
                    type="button"
                    onClick={applyDetectedSuggestion}
                    className="min-h-[34px] px-3 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-extrabold"
                  >
                    Aplicar sugerencia: {detectResult.suggested.driver_type.toUpperCase()} (:{detectResult.suggested.port})
                  </button>
                )}
              </div>
            )}

            {testResult && (
              <div
                className={`rounded-xl border p-3 text-xs font-mono-ind space-y-1 ${
                  testResult.tcp.reachable
                    ? 'border-emerald-500/50 bg-emerald-950/30 text-emerald-200'
                    : 'border-amber-500/50 bg-amber-950/30 text-amber-200'
                }`}
              >
                <div>
                  Librería instalada: <b>{testResult.library_available ? 'SÍ' : 'NO'}</b> · TCP:{' '}
                  <b>{testResult.tcp.reachable ? `OK (${testResult.tcp.latency_ms} ms)` : 'NO ALCANZABLE'}</b>
                </div>
                {testResult.tcp.error && <div>Error TCP: {testResult.tcp.error}</div>}
                {testResult.driver_health.last_error && (
                  <div>Driver: {testResult.driver_health.last_error}</div>
                )}
              </div>
            )}

            <div className="flex flex-wrap justify-between gap-2 pt-2">
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleAutodetect}
                  disabled={detectBusy || busyConn}
                  className="min-h-[42px] px-3 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/25 text-amber-200 text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Radar className={`h-4 w-4 ${detectBusy ? 'animate-spin' : ''}`} />
                  {detectBusy ? 'Escaneando...' : 'Autodetectar protocolo'}
                </button>
                <button
                  onClick={() => handleTestConn(editingProj.id)}
                  disabled={busyConn}
                  className="min-h-[42px] px-3 rounded-lg border border-sky-500/40 bg-sky-500/15 hover:bg-sky-500/25 text-sky-200 text-xs font-bold flex items-center gap-1.5"
                >
                  <PlugZap className="h-4 w-4" /> Probar TCP / Driver
                </button>
                <button
                  onClick={() => handleReconnect(editingProj.id)}
                  disabled={busyConn}
                  title="Aplica la configuración del formulario (incluido el driver) y reconecta"
                  className="min-h-[42px] px-3 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold flex items-center gap-1.5"
                >
                  <RefreshCw className="h-4 w-4" /> Reconectar
                </button>
              </div>
              <button
                onClick={saveConnection}
                disabled={busyConn}
                className="min-h-[42px] px-5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-extrabold"
              >
                Guardar y Aplicar
              </button>
            </div>
          </div>
        </div>
      )}

      {projects.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-900/50 p-10 text-center space-y-4">
          <Database className="mx-auto h-12 w-12 text-slate-600" />
          <div className="text-lg font-bold text-slate-200">{t('proj.noProjects')}</div>
          <p className="text-sm text-slate-400 max-w-md mx-auto">
            Pulsa <b>Cargar Proyecto Demo</b> para probar Signal Hunter, cruces de cables, redes ASi / IO-Link,
            salidas seguras, analógicas 4–20 mA, diagnóstico y auditoría XML al instante.
          </p>
          <button
            onClick={handleLoadDemo}
            className="min-h-[50px] px-6 inline-flex items-center gap-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold"
          >
            <Rocket className="h-5 w-5" />
            Empezar con Proyecto Demo
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {projects.map((p) => {
            const isActive = p.id === activeProjectId;
            const pct = p.signal_count > 0 ? Math.round((p.checked_count / p.signal_count) * 100) : 0;
            const conn = p.connections[0];
            return (
              <div
                key={p.id}
                className={`rounded-2xl border p-5 flex flex-col gap-4 transition ${
                  isActive
                    ? 'border-amber-500/70 bg-slate-900 shadow-lg shadow-amber-500/5'
                    : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-lg font-extrabold text-white">{p.name}</h3>
                      {isActive && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/20 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-300">
                          <CheckCircle2 className="h-3 w-3" /> Activo
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">
                      {p.customer || 'Sin cliente'} · <span className="font-mono-ind">{p.machine_code || '-'}</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => openEditProject(p)}
                      className="min-h-[38px] min-w-[38px] flex items-center justify-center rounded-lg text-slate-500 hover:bg-sky-500/15 hover:text-sky-300"
                      title="Editar proyecto"
                    >
                      <Pencil className="h-4 w-4" />
                    </button>
                    <button
                      onClick={() => handleDelete(p)}
                      className="min-h-[38px] min-w-[38px] flex items-center justify-center rounded-lg text-slate-500 hover:bg-rose-500/15 hover:text-rose-400"
                      title="Eliminar proyecto"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 text-xs">
                  <span className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-300 font-mono-ind">
                    <Cpu className="h-3.5 w-3.5 text-sky-400" />
                    {conn ? `${conn.vendor.toUpperCase()} · ${conn.driver_type}` : 'mock'}
                  </span>
                  <span className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-300 font-mono-ind">
                    {p.checked_count}/{p.signal_count} señales
                  </span>
                </div>

                <div>
                  <div className="flex justify-between text-xs text-slate-400 mb-1">
                    <span>{t('proj.progress')}</span>
                    <span className="font-mono-ind font-bold text-slate-200">{pct}%</span>
                  </div>
                  <div className="h-2.5 rounded-full bg-slate-800 overflow-hidden">
                    <div className="h-full bg-emerald-500 transition-all" style={{ width: `${pct}%` }} />
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 mt-auto">
                  <button
                    onClick={async () => {
                      await setActiveProject(p.id);
                      setActiveTab('iocheck');
                    }}
                    className="flex-1 min-h-[46px] flex items-center justify-center gap-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold text-sm"
                  >
                    <Activity className="h-4 w-4" />
                    I/O Check
                  </button>
                  <button
                    onClick={() => openConnEditor(p)}
                    className="min-h-[46px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-200 font-semibold text-sm flex items-center gap-1.5"
                    title="Configurar conexión PLC real"
                  >
                    <Settings2 className="h-4 w-4 text-amber-400" /> PLC
                  </button>
                  <button
                    onClick={async () => {
                      await setActiveProject(p.id);
                      setProjectSubTab('import');
                    }}
                    className="min-h-[46px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-200 font-semibold text-sm"
                    title="Importar señales desde CSV/XLSX/CAD (RESUMEN, TIA Portal, Sysmac, etc.)"
                  >
                    Importar señales
                  </button>
                  <a
                    href={api.exportProjectZipUrl(p.id)}
                    className="min-h-[46px] px-3 rounded-xl border border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 font-semibold text-sm flex items-center gap-1.5"
                    title={`${t('proj.exportTitle')} — incluye señales, conexiones, robots, topología, fotos, PDFs y checklist; sin contraseñas`}
                  >
                    <Archive className="h-4 w-4" /> Exportar .zip
                  </a>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Electrical Schematic PDFs for active project */}
      {activeProjectId && (
        <section className="rounded-2xl border border-amber-500/30 bg-slate-900/90 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-extrabold text-white flex items-center gap-2">
                <FileText className="h-5 w-5 text-amber-400" />
                Esquemas Eléctricos (PDF) — Proyecto activo
              </h2>
              <p className="text-xs text-slate-400">
                Adjunta los PDF exportados de SEE Electrical o EPLAN para indexar sus marcadores y saltar a la página del tag, servo o nodo ASi desde el I/O Check.
              </p>
            </div>
            <label className="cursor-pointer min-h-[42px] px-4 flex items-center gap-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold text-xs">
              <Upload className="h-4 w-4" />
              {schBusy ? 'Indexando...' : 'Subir esquema PDF'}
              <input
                type="file"
                accept=".pdf,application/pdf"
                disabled={schBusy}
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleUploadSchematic(f);
                  e.target.value = '';
                }}
              />
            </label>
          </div>

          {schematics.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-700 p-5 text-center text-xs text-slate-400">
              No hay ningún esquema PDF adjunto a este proyecto todavía.
            </div>
          ) : (
            <div className="divide-y divide-slate-800 rounded-xl border border-slate-800 bg-slate-950/60 overflow-hidden">
              {schematics.map((doc) => (
                <div key={doc.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-bold text-slate-100 truncate">{doc.filename}</div>
                    <div className="text-[11px] font-mono-ind text-slate-400">
                      {doc.page_count} páginas · {doc.bookmark_count} marcadores indexados ·{' '}
                      {(doc.file_size_bytes / (1024 * 1024)).toFixed(1)} MB
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => openSchematicViewer({ docId: doc.id, page: 1 })}
                      className="min-h-[36px] px-3 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/30 text-amber-200 text-xs font-bold flex items-center gap-1.5"
                    >
                      <FileText className="h-3.5 w-3.5" />
                      Abrir visor
                    </button>
                    <button
                      onClick={() => handleDeleteSchematic(doc)}
                      className="min-h-[36px] px-2.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-rose-950/60 text-slate-400 hover:text-rose-300"
                      title="Eliminar esquema"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
      )}

      {editProj && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
          onClick={() => {
            if (!editBusy) setEditProj(null);
          }}
        >
          <form
            onSubmit={handleSaveProject}
            className="w-full max-w-lg rounded-2xl border border-slate-700 bg-slate-900 p-5 space-y-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
                <Pencil className="h-5 w-5 text-sky-400" /> Editar proyecto
              </h2>
              <button
                type="button"
                disabled={editBusy}
                onClick={() => setEditProj(null)}
                className="rounded-lg px-2 py-1 text-slate-400 hover:bg-slate-800 hover:text-white disabled:opacity-40"
                title="Cerrar"
              >
                ✕
              </button>
            </div>

            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Nombre *</label>
              <input
                required
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
              />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Cliente</label>
                <input
                  value={editCustomer}
                  onChange={(e) => setEditCustomer(e.target.value)}
                  placeholder="Cliente / planta"
                  className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Código de máquina</label>
                <input
                  value={editMachineCode}
                  onChange={(e) => setEditMachineCode(e.target.value)}
                  placeholder="Ej: EMB-P01"
                  className="w-full min-h-[44px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-white font-mono-ind"
                />
              </div>
            </div>
            <div>
              <label className="block text-[10px] font-bold uppercase text-slate-500 mb-1">Descripción</label>
              <textarea
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
                rows={3}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <p className="text-[11px] text-slate-500">
              La conexión PLC se edita desde el botón <b className="text-slate-400">PLC</b> de la tarjeta.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                disabled={editBusy}
                onClick={() => setEditProj(null)}
                className="min-h-[42px] px-3 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold disabled:opacity-40"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={editBusy || !editName.trim()}
                className="min-h-[42px] px-4 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-40 text-slate-950 text-xs font-extrabold"
              >
                {editBusy ? 'Guardando...' : 'Guardar cambios'}
              </button>
            </div>
          </form>
        </div>
      )}

      {deleteProj && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
          onClick={() => {
            if (!deleteBusy) setDeleteProj(null);
          }}
        >
          <div
            className="w-full max-w-md rounded-2xl border border-rose-500/40 bg-slate-900 p-5 space-y-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
              <Trash2 className="h-5 w-5 text-rose-400" /> Eliminar proyecto
            </h2>
            <p className="text-sm text-slate-300">
              ¿Seguro que quieres eliminar <b className="text-white">{deleteProj.name}</b>?
            </p>
            <p className="text-xs text-slate-400">
              Se borrarán todas sus señales, comprobaciones, fotos, PDFs, robots, topología y checklist.
              Esta acción no se puede deshacer.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                disabled={deleteBusy}
                onClick={() => setDeleteProj(null)}
                className="min-h-[42px] px-3 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold disabled:opacity-40"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={deleteBusy}
                onClick={() => void confirmDeleteProject()}
                className="min-h-[42px] px-4 rounded-lg bg-rose-600 hover:bg-rose-500 disabled:opacity-40 text-white text-xs font-extrabold flex items-center gap-1.5"
              >
                <Trash2 className="h-4 w-4" /> {deleteBusy ? 'Eliminando...' : 'Eliminar proyecto'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
