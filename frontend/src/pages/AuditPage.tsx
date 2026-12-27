import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  FileCode2,
  FileSpreadsheet,
  FileText,
  History,
  Info,
  ShieldAlert,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import { SearchableSelect } from '../components/common/SearchableSelect';
import { useProjectStore, useUiStore } from '../store/stores';
import type { AuditReport, SampleFileInfo, SchematicDocument } from '../types';

export function AuditPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { activeProjectId } = useProjectStore();
  const { showToast, openSchematicViewer } = useUiStore();

  const [mode, setMode] = useState<'xml' | 'eplan' | 'see_pdf'>('xml');
  const [samples, setSamples] = useState<SampleFileInfo[]>([]);
  const [schematics, setSchematics] = useState<SchematicDocument[]>([]);
  const [selectedSchematicId, setSelectedSchematicId] = useState('');
  const [report, setReport] = useState<AuditReport | null>(null);
  const [history, setHistory] = useState<AuditReport[]>([]);
  const [sevFilter, setSevFilter] = useState<'ALL' | 'CRITICAL' | 'WARNING' | 'INFO'>('ALL');
  const [busy, setBusy] = useState(false);

  const loadMeta = async () => {
    api.listAuditSamples().then(setSamples).catch(() => undefined);
    if (activeProjectId) {
      api.listAuditHistory(activeProjectId).then(setHistory).catch(() => undefined);
      api
        .listSchematics(activeProjectId)
        .then((list) => {
          setSchematics(list);
          setSelectedSchematicId((current) =>
            current && list.some((doc) => String(doc.id) === current)
              ? current
              : list.length > 0
                ? String(list[0].id)
                : '',
          );
        })
        .catch(() => undefined);
    } else {
      setSchematics([]);
      setSelectedSchematicId('');
    }
  };

  useEffect(() => {
    loadMeta();
  }, [activeProjectId]);

  if (!activeProjectId) {
    return (
      <div className="mx-auto max-w-3xl p-8 text-center text-slate-400">
        Selecciona o carga un proyecto en <b>Proyectos</b> para ejecutar la auditoría de archivos externos.
      </div>
    );
  }

  const runFile = async (file: File, targetMode: 'xml' | 'eplan' | 'see_pdf') => {
    setBusy(true);
    try {
      const res =
        targetMode === 'xml'
          ? await api.runXmlAudit(activeProjectId, file)
          : targetMode === 'eplan'
            ? await api.runEplanAudit(activeProjectId, file)
            : await api.runSeePdfAudit(activeProjectId, file);
      setReport(res);
      setMode(targetMode);
      await loadMeta();
      showToast(
        `Auditoría completada: ${res.summary.critical} críticos, ${res.summary.warning} avisos`,
        res.summary.critical > 0 ? 'warn' : 'ok',
      );
    } catch (e) {
      showToast(`Error en auditoría: ${(e as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const runExistingSchematic = async () => {
    const docId = Number(selectedSchematicId);
    if (!docId) return;
    setBusy(true);
    try {
      const res = await api.runSeePdfAuditExisting(activeProjectId, docId);
      setReport(res);
      setMode('see_pdf');
      await loadMeta();
      showToast(
        `Auditoría completada: ${res.summary.critical} críticos, ${res.summary.warning} avisos`,
        res.summary.critical > 0 ? 'warn' : 'ok',
      );
    } catch (e) {
      showToast(`Error en auditoría: ${(e as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleSample = async (filename: string) => {
    const f = await api.fetchAuditSampleAsFile(filename);
    const lower = filename.toLowerCase();
    const isXml = lower.endsWith('.xml') || lower.endsWith('.l5x');
    await runFile(f, isXml ? 'xml' : 'eplan');
  };

  const filteredFindings = (report?.findings || []).filter(
    (f) => sevFilter === 'ALL' || f.severity === sevFilter,
  );

  return (
    <div className={embedded ? 'space-y-6' : 'w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 lg:py-6 space-y-6'}>
      {!embedded && (
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-white">Auditoría de archivos externos</h1>
          <p className="text-sm text-slate-400">
            Revisión previa a planta de exportaciones externas: dobles bobinas, E/S huérfanas y tags no declarados en XML / <b>.L5X</b> (TIA Portal / Sysmac / Studio 5000), cruce contra listados eléctricos (<b>Eplan</b> y <b>SEE Electrical</b>) y auditoría del <b>PDF SEE Electrical</b>: lista de cables (identificadores duplicados/reutilizados), polaridad neumática (+ rojo / - azul) en parejas de dirección e identificación de hilos en válvulas.
          </p>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-4">
          <div className="flex rounded-xl border border-slate-800 bg-slate-950 p-1 gap-1">
            <button
              onClick={() => setMode('xml')}
              className={`flex-1 min-h-[42px] rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 ${
                mode === 'xml' ? 'bg-amber-500 text-slate-950' : 'text-slate-300'
              }`}
            >
              <FileCode2 className="h-4 w-4" /> Programa XML (TIA / Sysmac)
            </button>
            <button
              onClick={() => setMode('eplan')}
              className={`flex-1 min-h-[42px] rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 ${
                mode === 'eplan' ? 'bg-sky-500 text-slate-950' : 'text-slate-300'
              }`}
            >
              <FileSpreadsheet className="h-4 w-4" /> Cruce PLC vs. Eplan / SEE Electrical
            </button>
            <button
              onClick={() => setMode('see_pdf')}
              className={`flex-1 min-h-[42px] rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 ${
                mode === 'see_pdf' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300'
              }`}
            >
              <FileText className="h-4 w-4" /> PDF SEE Electrical
            </button>
          </div>

          {mode === 'see_pdf' && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 space-y-2">
              <div className="text-xs font-bold text-slate-200">Esquemas ya cargados en el proyecto</div>
              {schematics.length === 0 ? (
                <div className="text-[11px] text-slate-400">
                  No hay PDFs cargados en este proyecto. Sube uno nuevo abajo.
                </div>
              ) : (
                <div className="flex flex-wrap items-stretch gap-2">
                  <div className="min-w-[220px] flex-1">
                    <SearchableSelect
                      value={selectedSchematicId}
                      onChange={setSelectedSchematicId}
                      options={schematics.map((doc) => ({
                        value: String(doc.id),
                        label: doc.filename,
                        sublabel: `${doc.page_count} páginas · ${doc.bookmark_count} marcadores`,
                        keywords: doc.filename,
                      }))}
                      searchPlaceholder="Buscar PDF del proyecto..."
                      buttonClassName="min-h-[42px] bg-slate-900 px-3 py-2 text-xs text-slate-200"
                      ariaLabel="Seleccionar esquema PDF del proyecto"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={runExistingSchematic}
                    disabled={busy || !selectedSchematicId}
                    className="min-h-[42px] rounded-lg bg-sky-600 px-3 text-xs font-bold text-white hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Auditar seleccionado
                  </button>
                </div>
              )}
              <div className="text-[11px] text-slate-500">
                También puedes subir un PDF nuevo abajo.
              </div>
            </div>
          )}

          <label className="cursor-pointer rounded-xl border-2 border-dashed border-slate-700 hover:border-amber-400 bg-slate-950/60 p-6 flex flex-col items-center justify-center text-center gap-2 min-h-[140px]">
            <Upload className="h-8 w-8 text-amber-400" />
            <div className="text-sm font-bold text-slate-100">
              {mode === 'xml'
                ? 'Subir XML de TIA Portal Openness / PLCopen Sysmac / .L5X Rockwell'
                : mode === 'eplan'
                  ? 'Subir listado Excel/CSV eléctrico (Eplan / SEE Electrical)'
                  : 'Subir PDF de SEE Electrical (esquema con bookmarks de componentes)'}
            </div>
            <div className="text-xs text-slate-400">
              {busy
                ? 'Analizando...'
                : mode === 'see_pdf'
                  ? 'Detecta (+) rojo / (-) azul en pares de dirección e hilos de válvula'
                  : 'Toca aquí para elegir archivo'}
            </div>
            <input
              type="file"
              accept={mode === 'xml' ? '.xml,.l5x' : mode === 'eplan' ? '.xlsx,.xlsm,.csv' : '.pdf'}
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) runFile(f, mode);
              }}
            />
          </label>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 space-y-3">
          <div className="text-sm font-bold text-slate-200">Archivos de ejemplo para probar la auditoría</div>
          <div className="space-y-2">
            {samples.map((s) => (
              <div
                key={s.filename}
                className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="text-sm font-bold text-white">{s.label}</div>
                  <div className="text-xs text-slate-400 truncate">{s.description}</div>
                </div>
                <button
                  onClick={() => handleSample(s.filename)}
                  disabled={busy}
                  className="min-h-[38px] px-3 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-bold shrink-0"
                >
                  Auditar
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>

      {report && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 text-center">
              <div className="text-[11px] font-bold uppercase text-slate-400">Total hallazgos</div>
              <div className="text-3xl font-black font-mono-ind text-white">{report.summary.total_findings}</div>
            </div>
            <div className="rounded-xl border border-rose-500/40 bg-rose-950/20 p-4 text-center">
              <div className="text-[11px] font-bold uppercase text-rose-300">Críticos</div>
              <div className="text-3xl font-black font-mono-ind text-rose-400">{report.summary.critical}</div>
            </div>
            <div className="rounded-xl border border-amber-500/40 bg-amber-950/20 p-4 text-center">
              <div className="text-[11px] font-bold uppercase text-amber-300">Advertencias</div>
              <div className="text-3xl font-black font-mono-ind text-amber-400">{report.summary.warning}</div>
            </div>
            <div className="rounded-xl border border-sky-500/40 bg-sky-950/20 p-4 text-center">
              <div className="text-[11px] font-bold uppercase text-sky-300">Info</div>
              <div className="text-3xl font-black font-mono-ind text-sky-300">{report.summary.info}</div>
            </div>
          </div>

          {report.source_type === 'see_pdf' && (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 px-4 py-3 text-xs text-emerald-200">
              PDF: <b>{String(report.summary.page_count ?? '-')}</b> páginas ·{' '}
              <b>{String(report.summary.checked_valves ?? 0)}</b> válvulas con etiquetas ·{' '}
              <b>{String(report.summary.direction_pairs_checked ?? 0)}</b> parejas de dirección
              comprobadas ·{' '}
              <b>{String(report.summary.valve_page_count ?? 0)}</b> páginas con bookmarks de válvula ·{' '}
              <b>{String(report.summary.cable_list_rows ?? 0)}</b> cables/hilos en Lista de cables
              {Number(report.summary.cable_cross_location_repeats ?? 0) > 0 && (
                <>
                  {' '}
                  (<b>{String(report.summary.cable_cross_location_repeats)}</b> repetidos entre ubicaciones)
                </>
              )}
              .
              <span className="text-emerald-300">
                {' '}
                Se revisan la Lista de cables (identificadores duplicados o reutilizados), las parejas
                de dirección neumática AVANCE/RETROCESO, SUBIR/BAJAR, ABRIR/CERRAR, SACAR/RECOGER,
                la regla de bobinas .1 (+) / .2 (-) y la identificación de hilos de las válvulas.
              </span>
            </div>
          )}

          <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-slate-800">
              <div className="font-bold text-slate-100 text-sm">
                Resultado: <span className="font-mono-ind text-amber-300">{report.filename}</span>
              </div>
              <div className="flex gap-1">
                {(['ALL', 'CRITICAL', 'WARNING', 'INFO'] as const).map((s) => (
                  <button
                    key={s}
                    onClick={() => setSevFilter(s)}
                    className={`min-h-[32px] px-2.5 rounded-lg text-[11px] font-bold ${
                      sevFilter === s ? 'bg-slate-700 text-white' : 'text-slate-400 hover:bg-slate-800'
                    }`}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>

            {filteredFindings.length === 0 ? (
              <div className="p-8 text-center text-sm text-emerald-300">Sin hallazgos para este filtro.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950 text-slate-400 uppercase">
                    <tr>
                      <th className="px-3 py-2.5">Severidad</th>
                      <th className="px-3 py-2.5">Categoría</th>
                      <th className="px-3 py-2.5">Tag / Dirección</th>
                      <th className="px-3 py-2.5">Ubicaciones</th>
                      <th className="px-3 py-2.5">Detalle</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {filteredFindings.map((f, i) => {
                      const canOpen = typeof f.doc_id === 'number' && typeof f.page === 'number' && f.page > 0;
                      return (
                      <tr
                        key={i}
                        onClick={() => {
                          if (canOpen) openSchematicViewer({ docId: f.doc_id, page: f.page });
                        }}
                        title={canOpen ? 'Abrir esta página en el visor de esquemas' : undefined}
                        className={`hover:bg-slate-800/40 ${canOpen ? 'cursor-pointer' : ''}`}
                      >
                        <td className="px-3 py-2.5">
                          <span
                            className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-bold text-[10px] ${
                              f.severity === 'CRITICAL'
                                ? 'bg-rose-600 text-white'
                                : f.severity === 'WARNING'
                                  ? 'bg-amber-500 text-slate-950'
                                  : 'bg-sky-500/20 text-sky-300'
                            }`}
                          >
                            {f.severity === 'CRITICAL' ? (
                              <ShieldAlert className="h-3 w-3" />
                            ) : f.severity === 'WARNING' ? (
                              <AlertTriangle className="h-3 w-3" />
                            ) : (
                              <Info className="h-3 w-3" />
                            )}
                            {f.severity}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 font-mono-ind font-bold text-slate-200">{f.category}</td>
                        <td className="px-3 py-2.5">
                          <div className="font-bold text-white">{f.tag}</div>
                          {f.address && <div className="font-mono-ind text-[11px] text-sky-300">{f.address}</div>}
                        </td>
                        <td className="px-3 py-2.5 font-mono-ind text-slate-400">
                          {f.locations.join(', ') || '-'}
                          {canOpen && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                openSchematicViewer({ docId: f.doc_id, page: f.page });
                              }}
                              className="mt-1.5 flex min-h-[28px] items-center gap-1 rounded-md border border-sky-500/40 bg-sky-500/15 px-2 py-1 text-[10px] font-bold text-sky-300 hover:bg-sky-500/25"
                            >
                              <FileText className="h-3 w-3" />
                              Ver en esquema
                            </button>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-slate-200">{f.message}</td>
                      </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {history.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-400">
            <History className="h-4 w-4" /> Historial de auditorías
          </div>
          <div className="divide-y divide-slate-800">
            {history.slice(0, 6).map((h) => (
              <button
                key={h.id}
                onClick={() => setReport(h)}
                className="w-full py-2 flex flex-wrap items-center justify-between gap-2 text-left text-xs hover:bg-slate-800/40 px-2 rounded"
              >
                <span className="font-mono-ind text-slate-200">
                  {h.filename} <span className="text-slate-500">({h.source_type})</span>
                </span>
                <span className="font-mono-ind">
                  <span className="text-rose-400 font-bold">{h.summary.critical} crít.</span> ·{' '}
                  <span className="text-amber-300 font-bold">{h.summary.warning} avisos</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
