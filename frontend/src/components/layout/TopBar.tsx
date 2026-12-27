import { useEffect, useRef, useState } from 'react';
import {
  Activity,
  Box,
  ChevronDown,
  Cog,
  Download,
  FileText,
  FolderKanban,
  HelpCircle,
  Languages,
  Moon,
  Network,
  OctagonX,
  Plug,
  PowerOff,
  QrCode,
  Settings2,
  Sliders,
  Sun,
  User,
  Users,
  Volume2,
  VolumeX,
  Wrench,
} from 'lucide-react';
import { api } from '../../api/client';
import { type AppTab, useLiveStore, useProjectStore, useUiStore } from '../../store/stores';
import { useShowSimulatorControls } from '../../utils/simulatorAccess';
import type { NetworkAdapter, UpdateStatus } from '../../types';
import { sound } from '../../utils/sound';
import { UpdateModal } from '../common/UpdateModal';
import { SearchableSelect } from '../common/SearchableSelect';
import { useI18n } from '../../i18n';

const NAV_ITEMS: Array<{ id: AppTab; labelKey: string; icon: typeof FolderKanban }> = [
  { id: 'projects', labelKey: 'nav.projects', icon: FolderKanban },
  { id: 'layout', labelKey: 'nav.layout', icon: Box },
  { id: 'network_hw', labelKey: 'nav.network', icon: Network },
  { id: 'iocheck', labelKey: 'nav.iocheck', icon: Activity },
  { id: 'motion', labelKey: 'nav.motion', icon: Cog },
  { id: 'diagnostics', labelKey: 'nav.diagnostics', icon: Wrench },
  { id: 'reports', labelKey: 'nav.reports', icon: FileText },
  { id: 'help', labelKey: 'nav.help', icon: HelpCircle },
];

export function TopBar({ sendWs }: { sendWs: (payload: Record<string, unknown>) => boolean }) {
  const { language, t } = useI18n();
  const { projects, activeProjectId, setActiveProject } = useProjectStore();
  const showSimulatorControls = useShowSimulatorControls();
  const { connected, canSimulate, leases, peers, clientId, driverType, plcConnected, plcError, connectionMode } =
    useLiveStore();
  const [connMenuOpen, setConnMenuOpen] = useState(false);
  const [techMenuOpen, setTechMenuOpen] = useState(false);
  const [peersMenuOpen, setPeersMenuOpen] = useState(false);
  const [connBusy, setConnBusy] = useState(false);
  const [adapters, setAdapters] = useState<NetworkAdapter[]>([]);
  const connMenuRef = useRef<HTMLDivElement | null>(null);
  const techMenuRef = useRef<HTMLDivElement | null>(null);
  const otherPeers = peers.filter((p) => p.client_id !== clientId);

  useEffect(() => {
    if (!techMenuOpen && !peersMenuOpen) return;
    const onDoc = (e: MouseEvent) => {
      if (techMenuRef.current && !techMenuRef.current.contains(e.target as Node)) {
        setTechMenuOpen(false);
        setPeersMenuOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setTechMenuOpen(false);
        setPeersMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onDoc);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDoc);
      document.removeEventListener('keydown', onKey);
    };
  }, [techMenuOpen, peersMenuOpen]);

  useEffect(() => {
    api
      .listNetworkAdapters()
      .then((res) => setAdapters(res.adapters))
      .catch(() => setAdapters([]));
  }, []);

  useEffect(() => {
    if (!connMenuOpen) return;
    const onDoc = (e: MouseEvent) => {
      if (connMenuRef.current && !connMenuRef.current.contains(e.target as Node)) {
        setConnMenuOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setConnMenuOpen(false);
    };
    document.addEventListener('mousedown', onDoc);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDoc);
      document.removeEventListener('keydown', onKey);
    };
  }, [connMenuOpen]);

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? null;
  const savedConn = activeProject?.connections?.[0] ?? null;

  const driverLabel =
    driverType === 'opcua'
      ? 'OPC UA'
      : driverType === 'siemens_s7'
        ? 'S7'
        : driverType === 'omron_cip'
          ? 'Omron CIP'
          : driverType === 'rockwell_logix'
            ? 'Logix'
            : 'Mock';

  const handleModeSwitch = async (mode: 'simulator' | 'plc' | 'disconnect') => {
    if (!activeProjectId) return;
    setConnBusy(true);
    try {
      const res = await api.setConnectionMode(activeProjectId, mode);
      useLiveStore.getState().applyDriverStatus({
        driver_type: res.driver_type,
        plc_connected: res.plc_connected,
        plc_error: res.plc_error,
        can_simulate: res.can_simulate,
        connection_mode: res.mode,
      });
      if (mode === 'simulator') {
        showToast('Conectado al simulador interno', 'ok');
      } else if (mode === 'disconnect') {
        showToast('Conexión PLC desconectada', 'info');
      } else if (res.plc_connected) {
        showToast(`Conectado al PLC real (${res.driver_type.toUpperCase()})`, 'ok');
      } else {
        showToast(
          `No se pudo conectar al PLC real${res.plc_error ? `: ${res.plc_error}` : ''}`,
          'error',
        );
      }
      setConnMenuOpen(false);
    } catch (e) {
      showToast(`Error cambiando conexión: ${(e as Error).message}`, 'error');
    } finally {
      setConnBusy(false);
    }
  };
  const {
    activeTab,
    setActiveTab,
    setProjectSubTab,
    setNetworkSubTab,
    technicianName,
    setTechnicianName,
    theme,
    toggleTheme,
    soundEnabled,
    setSoundEnabled,
    mockDrawerOpen,
    setMockDrawerOpen,
    setQrModalOpen,
    setHelpModalOpen,
    selectedSourceIp,
    setSelectedSourceIp,
    setLanguage,
    showToast,
  } = useUiStore();

  const [updateStatus, setUpdateStatus] = useState<UpdateStatus | null>(null);
  const [updateOpen, setUpdateOpen] = useState(false);

  useEffect(() => {
    api.checkUpdates(false).then(setUpdateStatus).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!updateStatus || updateStatus.state !== 'downloading') return;
    const t = window.setInterval(() => {
      api.getUpdateStatus().then(setUpdateStatus).catch(() => undefined);
    }, 1000);
    return () => window.clearInterval(t);
  }, [updateStatus?.state]);

  const handleStopAll = async () => {
    if (!activeProjectId) return;
    sound.playStopAll();
    sendWs({ type: 'stop_all_do' });
    try {
      const res = await api.stopAllDo(activeProjectId);
      showToast(`STOP ALL DO ejecutado (${res.count} salidas puestas a 0)`, 'warn');
    } catch (e) {
      showToast(`Error STOP ALL DO: ${(e as Error).message}`, 'error');
    }
  };

  const toggleSound = () => {
    const next = !soundEnabled;
    setSoundEnabled(next);
    sound.setEnabled(next);
    if (next) {
      sound.unlock();
      sound.playOkChime();
    }
  };

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/95 backdrop-blur">
      <div className="flex flex-wrap items-center gap-2 px-3 py-2 lg:px-5">
        {/* Brand */}
        <div className="hidden sm:flex items-center gap-2 mr-1">
          <img
            src="/icon-192.png"
            alt="SignalCopilot"
            className="h-10 w-10 rounded-xl shadow-lg shadow-amber-500/20"
          />
          <div className="hidden sm:block leading-tight">
            <div className="flex items-center gap-1.5 text-base font-extrabold tracking-tight text-white">
              SignalCopilot
              <span
                title="Versión beta: funciones en validación con equipos de campo"
                className="inline-flex items-center rounded-md border border-amber-400/60 bg-amber-500/15 px-1.5 py-0.5 text-[9px] font-extrabold uppercase tracking-widest text-amber-300"
              >
                BETA
              </span>
            </div>
            <div className="text-[10px] font-semibold uppercase tracking-widest text-amber-400">
              COMMISSIONING SUITE
            </div>
          </div>
        </div>

        {/* Project selector */}
        <SearchableSelect
          value={activeProjectId !== null ? String(activeProjectId) : ''}
          onChange={(val) => setActiveProject(val ? Number(val) : null)}
          options={projects.map((p) => ({
            value: String(p.id),
            label: p.name,
            sublabel: p.customer || p.machine_code || undefined,
            keywords: [p.name, p.customer, p.machine_code].filter(Boolean).join(' '),
          }))}
          placeholder={t('top.noProjects')}
          searchPlaceholder={t('top.searchProject')}
          className="max-w-[230px] flex-1 sm:flex-none"
          buttonClassName="min-h-[44px] bg-slate-900 font-medium"
          menuWidthClass="min-w-[240px]"
          ariaLabel="Seleccionar proyecto activo"
        />

        {/* Interactive PLC Connection badge + quick mode switcher */}
        <div ref={connMenuRef} className="relative">
          <button
            type="button"
            disabled={!activeProjectId}
            onClick={() => setConnMenuOpen((o) => !o)}
            className={`min-h-[44px] flex items-center gap-1.5 rounded-lg border px-2.5 py-2 text-xs font-bold uppercase tracking-wide transition disabled:opacity-50 ${
              !connected || connectionMode === 'disconnected'
                ? 'border-slate-700 bg-slate-900 text-slate-400 hover:bg-slate-800'
                : driverType === 'mock'
                  ? 'border-amber-500/50 bg-amber-500/15 text-amber-300 hover:bg-amber-500/25'
                  : plcConnected
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25'
                    : 'border-rose-500/50 bg-rose-500/15 text-rose-300 hover:bg-rose-500/25'
            }`}
            title={t('top.connectTitle')}
          >
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                !connected || connectionMode === 'disconnected'
                  ? 'bg-slate-500'
                  : driverType === 'mock'
                    ? 'bg-amber-400'
                    : plcConnected
                      ? 'bg-emerald-400 animate-pulse'
                      : 'bg-rose-500'
              }`}
            />
            <span className="hidden md:inline">
              {!connected
                ? 'WS Offline'
                : connectionMode === 'disconnected'
                  ? t('top.disconnected')
                  : driverType === 'mock'
                    ? 'Simulador'
                    : plcConnected
                      ? `PLC Online · ${driverLabel}`
                      : `Sin PLC · ${driverLabel}`}
            </span>
            <ChevronDown className="h-3.5 w-3.5 opacity-80" />
          </button>

          {connMenuOpen && (
            <div className="absolute left-0 mt-1.5 z-50 w-72 rounded-xl border border-slate-700 bg-slate-900 p-2 shadow-2xl space-y-1.5">
              <div className="px-2.5 py-1.5 rounded-lg bg-slate-950/60 border border-slate-800 text-[11px] space-y-0.5">
                <div className="font-bold text-slate-200">
                  Estado:{' '}
                  {connectionMode === 'disconnected'
                    ? t('top.disconnected')
                    : driverType === 'mock'
                      ? t('top.simulatorActive')
                      : plcConnected
                        ? `Conectado a PLC (${driverLabel})`
                        : `Sin conexión al PLC (${driverLabel})`}
                </div>
                {savedConn && (
                  <div className="font-mono-ind text-slate-400 truncate">
                    Config: {savedConn.driver_type.toUpperCase()} · {savedConn.endpoint_url || `${savedConn.host}:${savedConn.port}`}
                  </div>
                )}
                {plcError && connectionMode === 'plc' && !plcConnected && (
                  <div className="text-rose-300 text-[10px] break-words">{plcError}</div>
                )}
              </div>

              <button
                type="button"
                disabled={connBusy || !savedConn || savedConn.driver_type === 'mock'}
                onClick={() => handleModeSwitch('plc')}
                className="w-full min-h-[38px] px-3 rounded-lg flex items-center gap-2 text-xs font-bold text-emerald-300 hover:bg-emerald-500/15 border border-emerald-500/30 disabled:opacity-40"
              >
                <Plug className="h-4 w-4" />
                Conectar al PLC real
              </button>

              {showSimulatorControls && (
                <button
                  type="button"
                  disabled={connBusy}
                  onClick={() => handleModeSwitch('simulator')}
                  className="w-full min-h-[38px] px-3 rounded-lg flex items-center gap-2 text-xs font-bold text-amber-300 hover:bg-amber-500/15 border border-amber-500/30 disabled:opacity-40"
                >
                  <Sliders className="h-4 w-4" />
                  Usar Simulador interno
                </button>
              )}

              <button
                type="button"
                disabled={connBusy || connectionMode === 'disconnected'}
                onClick={() => handleModeSwitch('disconnect')}
                className="w-full min-h-[38px] px-3 rounded-lg flex items-center gap-2 text-xs font-bold text-slate-300 hover:bg-slate-800 border border-slate-700 disabled:opacity-40"
              >
                <PowerOff className="h-4 w-4" />
                Desconectar
              </button>

              <button
                type="button"
                onClick={() => {
                  setConnMenuOpen(false);
                  setProjectSubTab('list');
                  setActiveTab('projects');
                }}
                className="w-full min-h-[34px] px-3 rounded-lg flex items-center gap-2 text-[11px] font-semibold text-sky-300 hover:bg-slate-800"
              >
                <Settings2 className="h-3.5 w-3.5" />
                Configurar IP / credenciales PLC...
              </button>
            </div>
          )}
        </div>

        {/* Global network adapter: shared by IP devices, scanners, topology and QR */}
        <div title={t('top.networkAdapterHint')} className="flex items-center">
          <SearchableSelect
            value={selectedSourceIp}
            onChange={(val) => {
              setSelectedSourceIp(val);
              showToast(
                val ? `NIC global: ${val}` : 'NIC global en modo automático (Windows)',
                'info',
              );
            }}
            options={[
              {
                value: '',
                label: t('top.automaticWindows'),
                sublabel: t('top.automaticWindowsHint'),
              },
              ...adapters.map((a) => ({
                value: a.ip,
                label: `${a.name} · ${a.ip}`,
                sublabel:
                  a.description || (a.status !== 'Up' ? `Estado: ${a.status}` : undefined),
                keywords: `${a.name} ${a.ip} ${a.description}`,
              })),
            ]}
            searchPlaceholder={t('top.searchAdapter')}
            className="w-[155px] sm:w-[235px] max-w-[280px]"
            buttonClassName="min-h-[44px] bg-slate-900 text-[11px] font-bold"
            menuWidthClass="min-w-[280px]"
            ariaLabel={t('top.networkAdapter')}
            prefix={<Network className="h-4 w-4 text-sky-400" />}
          />
        </div>

        <div className="flex-1" />

        {/* Multi-Technician Name + Online Peers */}
        <div ref={techMenuRef} className="relative hidden md:flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              setTechMenuOpen((o) => !o);
              setPeersMenuOpen(false);
            }}
            title="Identificarte como técnico (para registrar quién verifica cada señal)"
            className={`min-h-[38px] px-2.5 flex items-center gap-1.5 rounded-lg border text-xs font-bold transition ${
              technicianName
                ? 'border-sky-500/40 bg-sky-500/15 text-sky-300'
                : 'border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800'
            }`}
          >
            <User className="h-3.5 w-3.5" />
            <span className="hidden sm:inline max-w-[96px] truncate">
              {technicianName || t('top.technician')}
            </span>
          </button>

          {otherPeers.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setPeersMenuOpen((o) => !o);
                setTechMenuOpen(false);
              }}
              title="Otros técnicos conectados en este proyecto"
              className="min-h-[38px] px-2 flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/15 text-emerald-300 text-xs font-bold"
            >
              <Users className="h-3.5 w-3.5" />
              <span className="font-mono-ind">{otherPeers.length}</span>
            </button>
          )}

          {techMenuOpen && (
            <div className="absolute right-0 top-full mt-1.5 z-50 w-64 rounded-xl border border-slate-700 bg-slate-900 p-3 shadow-2xl space-y-2">
              <div className="text-[11px] font-extrabold uppercase tracking-wide text-slate-300">
                Tu nombre / iniciales
              </div>
              <input
                value={technicianName}
                onChange={(e) => setTechnicianName(e.target.value)}
                placeholder="Ej. Urtzi / Aitor"
                className="w-full min-h-[36px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 text-xs text-white focus:border-sky-400 focus:outline-none"
              />
              <div className="text-[10px] text-slate-400 leading-snug">
                Se guarda en este dispositivo y etiqueta automáticamente tus verificaciones en I/O Check y Checklist.
              </div>
            </div>
          )}

          {peersMenuOpen && otherPeers.length > 0 && (
            <div className="absolute right-0 top-full mt-1.5 z-50 w-72 rounded-xl border border-slate-700 bg-slate-900 p-2.5 shadow-2xl space-y-1.5">
              <div className="px-1 text-[10px] font-extrabold uppercase tracking-wide text-emerald-300">
                Compañeros en vivo ({otherPeers.length})
              </div>
              {otherPeers.map((p) => (
                <div
                  key={p.client_id}
                  className="rounded-lg border border-slate-800 bg-slate-950/80 px-2.5 py-2 text-xs space-y-0.5"
                >
                  <div className="font-bold text-white flex items-center justify-between gap-2">
                    <span>{p.technician || t('top.technician')}</span>
                    <span className="text-[10px] uppercase text-slate-400">{p.active_tab}</span>
                  </div>
                  {p.focus_signal_tag && (
                    <div className="text-[11px] font-mono-ind text-amber-300">
                      Probando: {p.focus_signal_tag}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Version / Auto-update pill */}
        {updateStatus && (
          <button
            onClick={() => setUpdateOpen(true)}
            title="Comprobar / instalar actualizaciones de GitHub"
            className={`hidden md:flex min-h-[38px] px-2.5 items-center gap-1.5 rounded-lg border text-[11px] font-mono-ind font-bold transition ${
              updateStatus.state === 'ready'
                ? 'border-emerald-400 bg-emerald-500/20 text-emerald-200 animate-pulse'
                : updateStatus.update_available || updateStatus.state === 'downloading'
                  ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                  : 'border-slate-800 bg-slate-900 text-slate-400 hover:text-slate-200'
            }`}
          >
            {(updateStatus.update_available ||
              updateStatus.state === 'downloading' ||
              updateStatus.state === 'ready') && <Download className="h-3.5 w-3.5" />}
            <span>
              {updateStatus.state === 'ready'
                ? `Instalar v${updateStatus.latest_version}`
                : updateStatus.state === 'downloading'
                  ? `${updateStatus.progress_pct}%`
                  : updateStatus.update_available
                    ? `v${updateStatus.latest_version} disp.`
                    : `v${updateStatus.current_version}`}
            </span>
          </button>
        )}

        {/* Utility actions */}
        <button
          onClick={() => setLanguage(language === 'es' ? 'en' : 'es')}
          title={t('top.languageTitle')}
          aria-label={t('top.languageTitle')}
          className="hidden md:flex min-h-[44px] min-w-[44px] items-center justify-center gap-1 rounded-lg border border-slate-700 bg-slate-900 text-sky-300 hover:bg-slate-800 transition text-xs font-extrabold"
        >
          <Languages className="h-5 w-5" />
          <span>{language.toUpperCase()}</span>
        </button>

        <button
          onClick={toggleTheme}
          title={theme === 'dark' ? t('top.themeLight') : t('top.themeDark')}
          aria-label={theme === 'dark' ? t('top.themeLight') : t('top.themeDark')}
          className="hidden md:flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg border border-slate-700 bg-slate-900 text-amber-300 hover:bg-slate-800 transition"
        >
          {theme === 'dark' ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5 text-slate-700" />}
        </button>

        <button
          onClick={toggleSound}
          title={soundEnabled ? t('top.mute') : t('top.unmute')}
          className={`hidden sm:flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg border text-sm font-semibold transition ${
            soundEnabled
              ? 'border-slate-700 bg-slate-900 text-amber-300 hover:bg-slate-800'
              : 'border-slate-800 bg-slate-950 text-slate-500 hover:bg-slate-900'
          }`}
        >
          {soundEnabled ? <Volume2 className="h-5 w-5" /> : <VolumeX className="h-5 w-5" />}
        </button>

        <button
          onClick={() => setHelpModalOpen(true)}
          title={t('top.help')}
          aria-label={t('top.help')}
          className="hidden md:flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg border border-slate-700 bg-slate-900 text-sky-400 hover:bg-slate-800 transition"
        >
          <HelpCircle className="h-5 w-5" />
        </button>

        <button
          onClick={() => setQrModalOpen(true)}
          title="Abrir en móvil/tablet por Wi-Fi"
          className="hidden md:flex min-h-[44px] px-3 items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800 text-sm font-semibold"
        >
          <QrCode className="h-5 w-5 text-sky-400" />
          <span className="hidden xl:inline">{t('top.qrMobile')}</span>
        </button>

        {canSimulate && activeProjectId && showSimulatorControls && (
          <button
            onClick={() => setMockDrawerOpen(!mockDrawerOpen)}
            className={`hidden sm:flex min-h-[44px] px-3 items-center gap-1.5 rounded-lg border text-sm font-bold transition ${
              mockDrawerOpen
                ? 'border-amber-400 bg-amber-500/20 text-amber-200'
                : 'border-amber-500/40 bg-slate-900 text-amber-300 hover:bg-amber-500/10'
            }`}
          >
            <Sliders className="h-5 w-5" />
            <span className="hidden sm:inline">Simulador</span>
          </button>
        )}

        {/* Safety STOP ALL DO */}
        <button
          onClick={handleStopAll}
          disabled={!activeProjectId}
          className={`min-h-[44px] px-3 sm:px-4 flex items-center gap-2 rounded-lg border-2 font-extrabold tracking-wide text-xs sm:text-sm uppercase transition active:scale-95 disabled:opacity-40 ${
            leases.length > 0
              ? 'border-rose-300 bg-rose-600 text-white shadow-lg shadow-rose-600/40 animate-pulse'
              : 'border-rose-500/70 bg-rose-700/90 hover:bg-rose-600 text-white'
          }`}
        >
          <OctagonX className="h-5 w-5" />
          <span>STOP ALL DO</span>
          {leases.length > 0 && (
            <span className="rounded bg-black/30 px-1.5 py-0.5 font-mono-ind text-xs">{leases.length}</span>
          )}
        </button>
      </div>

      {/* Navigation bar */}
      <nav className="flex overflow-x-auto border-t border-slate-800/80 bg-slate-900/60 px-2 lg:px-5 gap-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          const desktopOnly = item.id === 'projects' || item.id === 'reports';
          return (
            <button
              key={item.id}
              onClick={() => {
                if (item.id === 'network_hw') setNetworkSubTab('hardware');
                setActiveTab(item.id);
              }}
              title={t(item.labelKey)}
              aria-label={t(item.labelKey)}
              className={`${desktopOnly ? 'hidden md:flex' : 'flex'} min-h-[46px] shrink-0 items-center gap-2 px-3.5 text-sm font-semibold border-b-2 transition ${
                active
                  ? 'border-amber-400 text-amber-300 bg-slate-900/90'
                  : 'border-transparent text-slate-400 hover:text-slate-100 hover:bg-slate-800/40'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span className="hidden sm:inline">{t(item.labelKey)}</span>
            </button>
          );
        })}
      </nav>

      <UpdateModal
        open={updateOpen}
        status={updateStatus}
        onStatusChange={setUpdateStatus}
        onClose={() => setUpdateOpen(false)}
      />
    </header>
  );
}
