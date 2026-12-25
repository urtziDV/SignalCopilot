import { lazy, Suspense, useEffect } from 'react';
import { useLiveSocket } from './api/useLiveSocket';
import { QrModal } from './components/layout/QrModal';
import { TopBar } from './components/layout/TopBar';
import { HelpModal } from './components/common/HelpModal';
import { SchematicViewerModal } from './components/common/SchematicViewerModal';
import { MockSimulatorDrawer } from './components/mock/MockSimulatorDrawer';
import { applyThemeToDocument, useProjectStore, useUiStore } from './store/stores';

// Carga diferida por pestaña: el primer pintado no descarga todos los visores.
const ProjectsPage = lazy(() => import('./pages/ProjectsPage').then((m) => ({ default: m.ProjectsPage })));
const LayoutPage = lazy(() => import('./pages/LayoutPage').then((m) => ({ default: m.LayoutPage })));
const DiagnosticsPage = lazy(() =>
  import('./pages/DiagnosticsPage').then((m) => ({ default: m.DiagnosticsPage })),
);
const IOCheckPage = lazy(() => import('./pages/IOCheckPage').then((m) => ({ default: m.IOCheckPage })));
const ReportsPage = lazy(() => import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage })));
const HelpPage = lazy(() => import('./pages/HelpPage').then((m) => ({ default: m.HelpPage })));

export function App() {
  const { activeProjectId, fetchProjects } = useProjectStore();
  const { activeTab, theme, language, qrModalOpen, setQrModalOpen, helpModalOpen, setHelpModalOpen, toast, clearToast } = useUiStore();
  const { sendMessage } = useLiveSocket(activeProjectId);

  useEffect(() => {
    applyThemeToDocument(theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  useEffect(() => {
    fetchProjects();
  }, [fetchProjects]);

  const toastColor =
    toast?.kind === 'ok'
      ? 'border-emerald-500/60 bg-emerald-950 text-emerald-200'
      : toast?.kind === 'warn'
        ? 'border-amber-500/60 bg-amber-950 text-amber-200'
        : toast?.kind === 'error'
          ? 'border-rose-500/60 bg-rose-950 text-rose-200'
          : 'border-sky-500/60 bg-slate-900 text-slate-100';

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <TopBar sendWs={sendMessage} />

      <main className="flex-1 pb-10">
        <Suspense
          fallback={
            <div className="flex min-h-[50vh] items-center justify-center text-sm font-bold text-slate-400">
              Cargando visor…
            </div>
          }
        >
          {activeTab === 'projects' && <ProjectsPage />}
          {activeTab === 'layout' && <LayoutPage />}
          {activeTab === 'network_hw' && <DiagnosticsPage section="network_hw" />}
          {activeTab === 'iocheck' && <IOCheckPage sendWs={sendMessage} />}
          {activeTab === 'motion' && <DiagnosticsPage section="motion" />}
          {activeTab === 'diagnostics' && <DiagnosticsPage section="online" />}
          {activeTab === 'reports' && <ReportsPage />}
          {activeTab === 'help' && <HelpPage />}
        </Suspense>
      </main>

      <MockSimulatorDrawer />
      <QrModal open={qrModalOpen} onClose={() => setQrModalOpen(false)} />
      <HelpModal open={helpModalOpen} onClose={() => setHelpModalOpen(false)} />
      <SchematicViewerModal />

      {toast && (
        <button
          onClick={clearToast}
          className={`fixed bottom-4 left-1/2 -translate-x-1/2 z-50 rounded-xl border px-4 py-2.5 text-sm font-bold shadow-2xl ${toastColor}`}
        >
          {toast.message}
        </button>
      )}
    </div>
  );
}

export default App;
