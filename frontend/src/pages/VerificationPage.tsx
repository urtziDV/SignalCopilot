import { FileCode2, ShieldCheck } from 'lucide-react';
import { AuditPage } from './AuditPage';
import { ConsistencyPage } from './ConsistencyPage';
import { type VerificationSubTab, useUiStore } from '../store/stores';

const SUB_TABS: Array<{
  id: VerificationSubTab;
  label: string;
  description: string;
  icon: typeof FileCode2;
}> = [
  {
    id: 'files',
    label: 'Archivos externos',
    description: 'Programa PLC XML/L5X, listas EPLAN/SEE y PDF SEE Electrical',
    icon: FileCode2,
  },
  {
    id: 'project',
    label: 'Proyecto ↔ Esquema',
    description: 'RESUMEN y proyecto frente a los esquemas PDF ya cargados',
    icon: ShieldCheck,
  },
];

export function VerificationPage() {
  const { verificationSubTab: tab, setVerificationSubTab: setTab } = useUiStore();

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 lg:py-6 space-y-5">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-white flex items-center gap-2">
          <ShieldCheck className="h-6 w-6 text-amber-400" /> Verificación
        </h1>
        <p className="text-sm text-slate-400">
          Dos comprobaciones distintas: revisa exportaciones externas o cruza los datos del proyecto con sus esquemas PDF cargados.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-2 rounded-xl border border-slate-800 bg-slate-900 p-1 md:grid-cols-2">
        {SUB_TABS.map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`min-h-[52px] rounded-lg px-3.5 py-2 text-left transition ${
                active ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <span className="flex items-center gap-2 text-sm font-extrabold">
                <Icon className="h-4 w-4" /> {item.label}
              </span>
              <span className={`mt-0.5 block text-[10px] ${active ? 'text-slate-900/80' : 'text-slate-400'}`}>
                {item.description}
              </span>
            </button>
          );
        })}
      </div>

      {tab === 'files' ? <AuditPage embedded /> : <ConsistencyPage embedded />}
    </div>
  );
}
