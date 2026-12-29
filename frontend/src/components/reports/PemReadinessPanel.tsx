import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  MinusCircle,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import {
  type AppTab,
  type MotionSubTab,
  type NetworkSubTab,
  type ProjectSubTab,
  type ReportsSubTab,
  type VerificationSubTab,
  useUiStore,
} from '../../store/stores';
import type { PemReadinessCheck, PemReadinessResponse, PemReadinessSection, ReadinessStatus } from '../../types';

const STATUS_LABEL: Record<ReadinessStatus, string> = {
  OK: 'Completo',
  PENDING: 'Pendiente',
  ERROR: 'Con incidencias',
  NA: 'No aplica',
};

function StatusIcon({ status, className = 'h-4 w-4 shrink-0' }: { status: ReadinessStatus; className?: string }) {
  if (status === 'OK') return <CheckCircle2 className={`${className} text-emerald-400`} />;
  if (status === 'ERROR') return <XCircle className={`${className} text-rose-400`} />;
  if (status === 'PENDING') return <AlertTriangle className={`${className} text-amber-400`} />;
  return <MinusCircle className={`${className} text-slate-500`} />;
}

function statusBorder(status: ReadinessStatus): string {
  if (status === 'ERROR') return 'border-rose-500/50 bg-rose-950/10';
  if (status === 'PENDING') return 'border-amber-500/40 bg-slate-900';
  if (status === 'NA') return 'border-slate-800 bg-slate-900/70';
  return 'border-emerald-500/30 bg-slate-900';
}

function targetLabel(target: NonNullable<PemReadinessCheck['target']>): string {
  switch (target.page) {
    case 'iocheck':
      return 'Abrir I/O Check';
    case 'motion':
      if (target.subtab === 'motors') return 'Abrir Motores';
      if (target.subtab === 'actuators') return 'Abrir Actuadores';
      if (target.subtab === 'robots') return 'Abrir Robots';
      return 'Abrir Actuadores & Motion';
    case 'network_hw':
      if (target.subtab === 'network') return 'Abrir Dispositivos IP';
      if (target.subtab === 'topology') return 'Abrir Topología';
      return 'Abrir Redes & Hardware';
    case 'projects':
      if (target.subtab === 'verification') return 'Abrir Proyecto ↔ Esquema';
      return 'Abrir Proyectos';
    case 'reports':
      if (target.subtab === 'elements') return 'Abrir Elementos';
      if (target.subtab === 'checklist') return 'Abrir Checklist';
      return 'Abrir Informe PEM';
    default:
      return 'Abrir';
  }
}

function CheckRow({ check }: { check: PemReadinessCheck }) {
  const showMissing = check.missing.length > 0 && check.status !== 'OK';
  return (
    <div
      className={`rounded-xl border px-3 py-2.5 ${
        check.status === 'ERROR'
          ? 'border-rose-500/35 bg-rose-950/20'
          : check.status === 'PENDING'
            ? 'border-amber-500/30 bg-amber-950/10'
            : check.status === 'NA'
              ? 'border-slate-800 bg-slate-950/50'
              : 'border-emerald-500/20 bg-emerald-950/10'
      }`}
    >
      <div className="flex items-start gap-2">
        <StatusIcon status={check.status} className="mt-0.5 h-4 w-4 shrink-0" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span
              className={`text-xs font-bold ${
                check.status === 'ERROR'
                  ? 'text-rose-200'
                  : check.status === 'PENDING'
                    ? 'text-amber-100'
                    : check.status === 'NA'
                      ? 'text-slate-400'
                      : 'text-emerald-200'
              }`}
            >
              {check.label}
            </span>
            {check.total > 0 && (
              <span className="font-mono-ind text-[11px] font-bold text-slate-400">
                {check.done}/{check.total}
              </span>
            )}
          </div>
          {showMissing && (
            <ul className="mt-1.5 space-y-1 text-[11px] leading-snug text-slate-300">
              {check.missing.map((item, index) => (
                <li key={`${check.key}-${index}`} className="flex gap-1.5">
                  <span className="text-slate-500">•</span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

function SectionCard({ section, onOpen }: { section: PemReadinessSection; onOpen: (target: PemReadinessSection['target']) => void }) {
  const target = section.target;
  return (
    <section className={`rounded-2xl border p-4 space-y-3 ${statusBorder(section.status)}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-2.5">
          <StatusIcon status={section.status} className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-extrabold text-white">{section.title}</h3>
              <span
                className={`rounded px-1.5 py-0.5 text-[9px] font-extrabold uppercase ${
                  section.status === 'ERROR'
                    ? 'bg-rose-600 text-white'
                    : section.status === 'PENDING'
                      ? 'bg-amber-500 text-slate-950'
                      : section.status === 'NA'
                        ? 'bg-slate-700 text-slate-300'
                        : 'bg-emerald-500/20 text-emerald-300'
                }`}
              >
                {STATUS_LABEL[section.status]}
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[9px] font-bold ${
                  section.in_pdf ? 'bg-sky-500/15 text-sky-300' : 'bg-slate-800 text-slate-400'
                }`}
                title={
                  section.in_pdf
                    ? 'Este apartado se incluye en el informe PDF.'
                    : 'Este apartado se revisa en la guía, pero no se incluye en el PDF.'
                }
              >
                <FileText className="h-3 w-3" /> {section.in_pdf ? 'En PDF' : 'Solo guía'}
              </span>
            </div>
            <p className="mt-0.5 text-[11px] text-slate-400">{section.description}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 font-mono-ind text-[11px] font-bold text-slate-300">
            {section.checks_done}/{section.checks_total} comprobaciones
          </span>
          {target && (
            <button
              type="button"
              onClick={() => onOpen(target)}
              className="inline-flex min-h-[34px] items-center gap-1 rounded-lg border border-sky-500/40 bg-sky-500/10 px-2.5 text-[11px] font-bold text-sky-300 hover:bg-sky-500/20"
            >
              {targetLabel(target)} <ArrowRight className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      <div className="space-y-2">
        {section.checks.map((check) => (
          <CheckRow key={check.key} check={check} />
        ))}
      </div>
    </section>
  );
}

export function PemReadinessPanel({
  data,
  loading,
  onRefresh,
}: {
  data: PemReadinessResponse | null;
  loading: boolean;
  onRefresh: () => void;
}) {
  const {
    setActiveTab,
    setProjectSubTab,
    setMotionSubTab,
    setNetworkSubTab,
    setReportsSubTab,
    setVerificationSubTab,
  } = useUiStore();

  const openTarget = (target: PemReadinessSection['target']) => {
    if (!target) return;
    if (target.page === 'projects') {
      if (target.subtab === 'verification') {
        setVerificationSubTab((target.verification_subtab || 'files') as VerificationSubTab);
        setProjectSubTab('verification');
      } else {
        setProjectSubTab((target.subtab || 'list') as ProjectSubTab);
      }
    } else if (target.page === 'motion' && target.subtab) {
      setMotionSubTab(target.subtab as MotionSubTab);
    } else if (target.page === 'network_hw' && target.subtab) {
      setNetworkSubTab(target.subtab as NetworkSubTab);
    } else if (target.page === 'reports' && target.subtab) {
      setReportsSubTab(target.subtab as ReportsSubTab);
    }
    setActiveTab(target.page as AppTab);
  };

  if (!data && loading) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
        Analizando la preparación del informe PEM...
      </div>
    );
  }

  if (!data) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
        No se pudo cargar la preparación del informe PEM.
      </div>
    );
  }

  const pendingSections = data.sections.filter((s) => s.status === 'PENDING').length;
  const errorSections = data.sections.filter((s) => s.status === 'ERROR').length;
  const okSections = data.sections.filter((s) => s.status === 'OK' || s.status === 'NA').length;
  const totalChecks = data.sections.reduce((sum, s) => sum + s.checks_total, 0);
  const doneChecks = data.sections.reduce((sum, s) => sum + s.checks_done, 0);

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
              <ClipboardCheck className="h-5 w-5 text-amber-400" /> Preparación del informe PEM
            </h2>
            <p className="mt-1 max-w-3xl text-xs text-slate-400">
              Esta guía revisa el proyecto sin generar el PDF. Completa los apartados pendientes y, cuando estén en verde,
              emite el informe final desde los botones de exportación.
            </p>
          </div>
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-bold text-slate-200 hover:bg-slate-800 disabled:opacity-40"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Actualizar
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2.5 md:grid-cols-5">
          <div className="rounded-xl border border-slate-700 bg-slate-950 p-3">
            <div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Avance</div>
            <div className="mt-0.5 font-mono-ind text-2xl font-black text-sky-300">{data.overall_pct}%</div>
          </div>
          <div className="rounded-xl border border-emerald-500/30 bg-slate-950 p-3">
            <div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Apartados OK</div>
            <div className="mt-0.5 font-mono-ind text-2xl font-black text-emerald-400">{okSections}</div>
          </div>
          <div className="rounded-xl border border-amber-500/30 bg-slate-950 p-3">
            <div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Pendientes</div>
            <div className="mt-0.5 font-mono-ind text-2xl font-black text-amber-400">{pendingSections}</div>
          </div>
          <div className="rounded-xl border border-rose-500/30 bg-slate-950 p-3">
            <div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Incidencias</div>
            <div className="mt-0.5 font-mono-ind text-2xl font-black text-rose-400">{errorSections}</div>
          </div>
          <div className="rounded-xl border border-slate-700 bg-slate-950 p-3">
            <div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Comprobaciones</div>
            <div className="mt-0.5 font-mono-ind text-2xl font-black text-slate-200">
              {doneChecks}/{totalChecks}
            </div>
          </div>
        </div>

        <div className="space-y-1.5">
          <div className="h-2.5 overflow-hidden rounded-full bg-slate-950 ring-1 ring-slate-800">
            <div
              className={`h-full rounded-full transition-all ${data.ready ? 'bg-emerald-500' : 'bg-amber-500'}`}
              style={{ width: `${Math.min(100, Math.max(0, data.overall_pct))}%` }}
            />
          </div>
          <div
            className={`rounded-xl border px-3 py-2 text-xs font-semibold ${
              data.ready
                ? 'border-emerald-500/40 bg-emerald-950/25 text-emerald-200'
                : 'border-amber-500/40 bg-amber-950/20 text-amber-200'
            }`}
          >
            {data.ready
              ? 'PEM listo: todos los apartados están completos. Puedes emitir el informe final.'
              : `Todavía hay ${pendingSections + errorSections} apartado(s) por revisar. El PDF final se puede emitir, pero esta guía te indica qué falta.`}
          </div>
        </div>
      </div>

      <div className="space-y-3">
        {data.sections.map((section) => (
          <SectionCard key={section.key} section={section} onOpen={openTarget} />
        ))}
      </div>

      <p className="px-1 text-[10px] text-slate-500">
        Generado {new Date(data.generated_at).toLocaleString('es-ES')}. El estado se calcula con los datos guardados del
        proyecto; pulsa Actualizar después de modificar un apartado.
      </p>
    </div>
  );
}
