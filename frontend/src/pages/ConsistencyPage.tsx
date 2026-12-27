import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  Info,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../api/client';
import { SchematicDocumentsPanel } from '../components/common/SchematicDocumentsPanel';
import { useProjectStore, useUiStore } from '../store/stores';
import type { ConsistencyFinding, ConsistencyResponse } from '../types';

function FindingCard({ finding, onOpenPage }: { finding: ConsistencyFinding; onOpenPage: (f: ConsistencyFinding) => void }) {
  const isWarning = finding.severity === 'warning';
  const shownItems = finding.items.slice(0, 25);
  return (
    <div
      className={`rounded-2xl border p-4 space-y-2 ${
        isWarning ? 'border-amber-500/40 bg-amber-500/5' : 'border-slate-800 bg-slate-900'
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] font-extrabold uppercase ${
                isWarning ? 'bg-amber-500/20 text-amber-300' : 'bg-sky-500/15 text-sky-300'
              }`}
            >
              {isWarning ? <AlertTriangle className="h-3 w-3" /> : <Info className="h-3 w-3" />}
              {isWarning ? 'Aviso' : 'Info'}
            </span>
            {finding.sheet_code && (
              <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-ind text-[10px] text-slate-300">
                Hoja {finding.sheet_code}
              </span>
            )}
            {finding.count > 1 && (
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold text-slate-300">
                {finding.count} elementos
              </span>
            )}
          </div>
          <h3 className="mt-1 text-sm font-extrabold text-white">{finding.title}</h3>
          <p className="text-xs text-slate-400">{finding.detail}</p>
        </div>
        {finding.page && finding.doc_id && (
          <button
            type="button"
            onClick={() => onOpenPage(finding)}
            className="min-h-[36px] px-3 rounded-lg border border-sky-500/40 bg-sky-500/10 hover:bg-sky-500/20 text-sky-300 text-xs font-bold flex items-center gap-1.5 shrink-0"
            title="Abrir esta hoja en el visor de esquemas"
          >
            <FileText className="h-3.5 w-3.5" /> Ver hoja p.{finding.page}
          </button>
        )}
      </div>

      {shownItems.length > 0 && (
        <ul className="rounded-lg border border-slate-800 bg-slate-950/60 divide-y divide-slate-800 text-[11px] text-slate-300">
          {shownItems.map((item, idx) => (
            <li key={`${finding.code}-${idx}`} className="px-3 py-1.5 font-mono-ind break-words">
              {item}
            </li>
          ))}
          {finding.items.length > shownItems.length && (
            <li className="px-3 py-1.5 text-slate-500">
              … y {finding.items.length - shownItems.length} más
            </li>
          )}
        </ul>
      )}

      {finding.filename && finding.page && (
        <div className="text-[10px] text-slate-500 font-mono-ind truncate">
          {finding.filename} · página {finding.page}
        </div>
      )}
    </div>
  );
}

export function ConsistencyPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { activeProjectId } = useProjectStore();
  const { showToast, openSchematicViewer } = useUiStore();
  const [report, setReport] = useState<ConsistencyResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runCheck = async (silent = false) => {
    if (!activeProjectId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.checkConsistency(activeProjectId);
      setReport(res);
    } catch (e) {
      const message = (e as Error).message;
      setError(message);
      if (!silent) showToast(`Error en el comprobador: ${message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setReport(null);
    setError(null);
    if (activeProjectId) {
      void runCheck(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProjectId]);

  if (!activeProjectId) {
    return (
      <div className="mx-auto max-w-3xl p-8 text-center text-slate-400">
        Selecciona o carga un proyecto en <b>Proyectos</b> para ejecutar el comprobador del proyecto.
      </div>
    );
  }

  const warnings = report?.findings.filter((f) => f.severity === 'warning') ?? [];
  const infos = report?.findings.filter((f) => f.severity === 'info') ?? [];

  return (
    <div className={embedded ? 'space-y-5' : 'w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 lg:py-6 space-y-5'}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        {!embedded ? (
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight text-white flex items-center gap-2">
              <ShieldCheck className="h-6 w-6 text-amber-400" /> Comprobador del proyecto
            </h1>
            <p className="text-sm text-slate-400">
              Cruza las señales y servos/variadores importados del <b>RESUMEN</b> con los marcadores del <b>esquema eléctrico PDF</b>.
              Detecta tarjetas sin referencia, servos sin hoja y señales duplicadas.
            </p>
          </div>
        ) : (
          <div>
            <div className="text-sm font-extrabold text-white">Comprobador del proyecto</div>
            <p className="text-xs text-slate-400">
              Cruza lo importado en el proyecto con los esquemas PDF ya cargados.
            </p>
          </div>
        )}
        <button
          type="button"
          onClick={() => void runCheck()}
          disabled={loading}
          className="min-h-[42px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-extrabold flex items-center gap-2 disabled:opacity-40 ml-auto"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          {loading ? 'Comprobando...' : 'Comprobar ahora'}
        </button>
      </div>

      <SchematicDocumentsPanel />

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          {error}
        </div>
      )}

      {!report && loading && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
          Cruzando RESUMEN con el esquema…
        </div>
      )}

      {report && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            {[
              { label: 'Señales importadas', value: report.counts.signals, cls: 'text-sky-400' },
              { label: 'Servos / variadores', value: report.counts.drives, cls: 'text-violet-300' },
              { label: 'Hojas del esquema', value: report.counts.schematic_docs, cls: 'text-slate-200', sub: `${report.counts.bookmarks} marcadores` },
              { label: 'Módulos revisados', value: report.counts.modules_checked, cls: 'text-slate-200' },
              { label: 'Avisos', value: report.counts.warnings, cls: report.counts.warnings > 0 ? 'text-amber-300' : 'text-emerald-300' },
            ].map((k) => (
              <div key={k.label} className="rounded-xl border border-slate-800 bg-slate-900 p-4">
                <div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">{k.label}</div>
                <div className={`mt-1 text-3xl font-black font-mono-ind ${k.cls}`}>{k.value}</div>
                {k.sub && <div className="text-[10px] text-slate-500 mt-0.5">{k.sub}</div>}
              </div>
            ))}
          </div>

          {report.counts.findings === 0 ? (
            <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-6 flex items-center gap-3">
              <CheckCircle2 className="h-7 w-7 text-emerald-300 shrink-0" />
              <div>
                <div className="text-sm font-extrabold text-emerald-200">Sin discrepancias detectadas</div>
                <div className="text-xs text-emerald-100/70">
                  Las tarjetas, servos/variadores y direcciones revisados cuadran entre el RESUMEN y los marcadores del esquema.
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              {warnings.map((f) => (
                <FindingCard
                  key={f.code + (f.sheet_code || f.title)}
                  finding={f}
                  onOpenPage={(finding) =>
                    finding.doc_id && finding.page
                      ? openSchematicViewer({ docId: finding.doc_id, page: finding.page })
                      : undefined
                  }
                />
              ))}
              {infos.map((f) => (
                <FindingCard
                  key={f.code + f.title}
                  finding={f}
                  onOpenPage={(finding) =>
                    finding.doc_id && finding.page
                      ? openSchematicViewer({ docId: finding.doc_id, page: finding.page })
                      : undefined
                  }
                />
              ))}
            </div>
          )}

          <div className="text-[11px] text-slate-500">
            Comprobación basada en los datos ya importados en este proyecto y en los marcadores del PDF. Las tarjetas se localizan por
            hojas de título «MÓDULO/TARJETA … E/S o CONTAJE» y sus etiquetas directas; los servos/variadores por su tag o número de hoja
            IEC. Última comprobación: {new Date(report.checked_at).toLocaleString('es-ES')}.
          </div>
        </>
      )}
    </div>
  );
}
