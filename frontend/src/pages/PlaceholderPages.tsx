import {
  Activity,
  FileSearch,
  Gauge,
  GitBranch,
  RefreshCw,
  ShieldCheck,
  AlertTriangle,
} from 'lucide-react';

export function DiagnosticsPage() {
  const items = [
    {
      icon: Activity,
      title: 'Detector de rebotes (Chattering)',
      desc: 'Monitorización continua de frecuencia de conmutación para detectar fotocélulas o fines de carrera inestables.',
    },
    {
      icon: ShieldCheck,
      title: 'Chequeo de reposo (Lógica NC)',
      desc: 'Verificación en un clic de setas de emergencia, relés de seguridad, térmicos y presostatos NC en estado sano (1).',
    },
    {
      icon: RefreshCw,
      title: 'Banco de actuadores (Cilindros)',
      desc: 'Ciclos automáticos bobina + detectores de fin de carrera, medición de tiempos avance/retroceso y detección de sensores invertidos.',
    },
    {
      icon: GitBranch,
      title: 'Monitor «¿Por qué no arranca?»',
      desc: 'Árbol interactivo de condiciones de marcha y enclavamientos resaltando en rojo el bit que bloquea la secuencia.',
    },
  ];
  return (
    <div className="mx-auto max-w-5xl p-4 lg:p-6 space-y-5">
      <div className="rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 flex items-center gap-3">
        <AlertTriangle className="h-6 w-6 text-amber-400 shrink-0" />
        <div>
          <h1 className="text-lg font-extrabold text-amber-200">Diagnóstico Online y Banco de Actuadores — Fase 3</h1>
          <p className="text-xs text-slate-300">
            El simulador de rebotes y cilindro con sensores invertidos ya está disponible en el panel <b>Simulador</b> para ir probando.
          </p>
        </div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {items.map((it) => {
          const Icon = it.icon;
          return (
            <div key={it.title} className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-2">
              <Icon className="h-6 w-6 text-sky-400" />
              <h2 className="text-base font-bold text-white">{it.title}</h2>
              <p className="text-sm text-slate-400">{it.desc}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function AuditPage() {
  const items = [
    {
      icon: FileSearch,
      title: 'Analizador XML TIA Portal / PLCopen Sysmac',
      desc: 'Inspección offline de bloques exportados para detectar dobles escrituras sobre la misma salida física (%Q / DO).',
    },
    {
      icon: Gauge,
      title: 'E/S huérfanas y sin comentario',
      desc: 'Detección automática de variables declaradas nunca usadas en lógica o usadas sin asignación ni descripción.',
    },
    {
      icon: GitBranch,
      title: 'Cruce PLC vs. Esquema Eléctrico (Eplan)',
      desc: 'Comparativa automatizada entre tablas de variables del PLC y el listado Excel exportado desde Eplan.',
    },
  ];
  return (
    <div className="mx-auto max-w-5xl p-4 lg:p-6 space-y-5">
      <div className="rounded-2xl border border-sky-500/30 bg-sky-500/10 p-4 flex items-center gap-3">
        <FileSearch className="h-6 w-6 text-sky-400 shrink-0" />
        <div>
          <h1 className="text-lg font-extrabold text-sky-200">Auditoría Estática Offline — Fase 4</h1>
          <p className="text-xs text-slate-300">
            Revisión previa a planta de exportaciones XML de TIA Portal Openness, PLCopen XML de Sysmac Studio y tablas Eplan.
          </p>
        </div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {items.map((it) => {
          const Icon = it.icon;
          return (
            <div key={it.title} className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-2">
              <Icon className="h-6 w-6 text-amber-400" />
              <h2 className="text-base font-bold text-white">{it.title}</h2>
              <p className="text-sm text-slate-400">{it.desc}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
