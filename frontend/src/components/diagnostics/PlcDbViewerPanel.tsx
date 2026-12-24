import { useState } from 'react';
import { Database, Eye } from 'lucide-react';
import { OpcUaBrowserPanel } from './OpcUaBrowserPanel';
import { PlcIn2Panel } from './PlcIn2Panel';

type DbView = 'structures' | 'in2';

const TABS: Array<{ id: DbView; label: string; icon: typeof Database }> = [
  { id: 'structures', label: 'DB.PLC / SISTEMA / PROYECTO', icon: Database },
  { id: 'in2', label: 'PLC.IN2 (TRUE/FALSE)', icon: Eye },
];

export function PlcDbViewerPanel() {
  const [view, setView] = useState<DbView>('structures');

  return (
    <div className="space-y-4">
      <div className="flex max-w-full overflow-x-auto rounded-xl border border-slate-800 bg-slate-900 p-1 gap-1">
        {TABS.map((item) => {
          const Icon = item.icon;
          const active = view === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setView(item.id)}
              className={`min-h-[40px] shrink-0 px-3.5 rounded-lg flex items-center gap-2 text-xs font-bold transition ${
                active ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <Icon className="h-4 w-4" />
              {item.label}
            </button>
          );
        })}
      </div>

      {view === 'structures' ? <OpcUaBrowserPanel dbMode /> : <PlcIn2Panel />}
    </div>
  );
}
