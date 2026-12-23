import { useEffect, useState } from 'react';
import {
  Activity,
  Cog,
  Download,
  FileSpreadsheet,
  FileText,
  FolderKanban,
  Moon,
  OctagonX,
  QrCode,
  Sliders,
  Sun,
  Volume2,
  VolumeX,
  Wrench,
  Upload,
} from 'lucide-react';
import { api } from '../../api/client';
import { type AppTab, useLiveStore, useProjectStore, useUiStore } from '../../store/stores';
import type { UpdateStatus } from '../../types';
import { sound } from '../../utils/sound';
import { UpdateModal } from '../common/UpdateModal';

const NAV_ITEMS: Array<{ id: AppTab; label: string; icon: typeof FolderKanban }> = [
  { id: 'projects', label: 'Proyectos', icon: FolderKanban },
  { id: 'import', label: 'Importar', icon: Upload },
  { id: 'iocheck', label: 'I/O Check', icon: Activity },
  { id: 'drives', label: 'Servos / Variadores', icon: Cog },
  { id: 'diagnostics', label: 'Diagnóstico', icon: Wrench },
  { id: 'audit', label: 'Auditoría', icon: FileSpreadsheet },
  { id: 'reports', label: 'Informes FAT', icon: FileText },
];

export function TopBar({ sendWs }: { sendWs: (payload: Record<string, unknown>) => boolean }) {
  const { projects, activeProjectId, setActiveProject } = useProjectStore();
  const { connected, canSimulate, leases, driverType } = useLiveStore();
  const {
    activeTab,
    setActiveTab,
    theme,
    toggleTheme,
    soundEnabled,
    setSoundEnabled,
    mockDrawerOpen,
    setMockDrawerOpen,
    setQrModalOpen,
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
        <div className="flex items-center gap-2 mr-1">
          <img
            src="/icon-192.png"
            alt="SignalCopilot"
            className="h-10 w-10 rounded-xl shadow-lg shadow-amber-500/20"
          />
          <div className="hidden sm:block leading-tight">
            <div className="text-base font-extrabold tracking-tight text-white">SignalCopilot</div>
            <div className="text-[10px] font-semibold uppercase tracking-widest text-amber-400">
              Siemens · Omron · Rockwell
            </div>
          </div>
        </div>

        {/* Project selector */}
        <select
          value={activeProjectId ?? ''}
          onChange={(e) => setActiveProject(e.target.value ? Number(e.target.value) : null)}
          className="min-h-[44px] max-w-[230px] flex-1 sm:flex-none rounded-lg border border-slate-700 bg-slate-900 px-3 text-sm font-medium text-slate-100 focus:border-amber-500 focus:outline-none"
        >
          {projects.length === 0 && <option value="">Sin proyectos</option>}
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>

        {/* Connection badge */}
        <div
          className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-2 text-xs font-bold uppercase tracking-wide ${
            connected
              ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
              : 'border-slate-700 bg-slate-900 text-slate-400'
          }`}
          title="Estado WebSocket tiempo real"
        >
          <span className={`h-2.5 w-2.5 rounded-full ${connected ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500'}`} />
          <span className="hidden md:inline">
            {connected
              ? `Online · ${
                  driverType === 'opcua'
                    ? 'OPC UA'
                    : driverType === 'siemens_s7'
                      ? 'S7'
                      : driverType === 'omron_cip'
                        ? 'Omron CIP'
                        : driverType === 'rockwell_logix'
                          ? 'Logix'
                          : 'Mock'
                }`
              : 'Offline'}
          </span>
        </div>

        <div className="flex-1" />

        {/* Version / Auto-update pill */}
        {updateStatus && (
          <button
            onClick={() => setUpdateOpen(true)}
            title="Comprobar / instalar actualizaciones de GitHub"
            className={`min-h-[38px] px-2.5 flex items-center gap-1.5 rounded-lg border text-[11px] font-mono-ind font-bold transition ${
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
          onClick={toggleTheme}
          title={theme === 'dark' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
          aria-label={theme === 'dark' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
          className="min-h-[44px] min-w-[44px] flex items-center justify-center rounded-lg border border-slate-700 bg-slate-900 text-amber-300 hover:bg-slate-800 transition"
        >
          {theme === 'dark' ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5 text-slate-700" />}
        </button>

        <button
          onClick={toggleSound}
          title={soundEnabled ? 'Silenciar avisos' : 'Activar avisos sonoros'}
          className={`min-h-[44px] min-w-[44px] flex items-center justify-center rounded-lg border text-sm font-semibold transition ${
            soundEnabled
              ? 'border-slate-700 bg-slate-900 text-amber-300 hover:bg-slate-800'
              : 'border-slate-800 bg-slate-950 text-slate-500 hover:bg-slate-900'
          }`}
        >
          {soundEnabled ? <Volume2 className="h-5 w-5" /> : <VolumeX className="h-5 w-5" />}
        </button>

        <button
          onClick={() => setQrModalOpen(true)}
          title="Abrir en móvil/tablet por Wi-Fi"
          className="min-h-[44px] px-3 flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800 text-sm font-semibold"
        >
          <QrCode className="h-5 w-5 text-sky-400" />
          <span className="hidden xl:inline">QR Móvil</span>
        </button>

        {canSimulate && activeProjectId && (
          <button
            onClick={() => setMockDrawerOpen(!mockDrawerOpen)}
            className={`min-h-[44px] px-3 flex items-center gap-1.5 rounded-lg border text-sm font-bold transition ${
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
          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`min-h-[46px] shrink-0 flex items-center gap-2 px-3.5 text-sm font-semibold border-b-2 transition ${
                active
                  ? 'border-amber-400 text-amber-300 bg-slate-900/90'
                  : 'border-transparent text-slate-400 hover:text-slate-100 hover:bg-slate-800/40'
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label}</span>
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
