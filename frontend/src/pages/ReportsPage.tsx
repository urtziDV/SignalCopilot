import { useEffect, useState } from 'react';
import { Boxes, ClipboardCheck, Download, FileSpreadsheet, FileText, RefreshCw, AlertTriangle } from 'lucide-react';
import { api } from '../api/client';
import { useI18n } from '../i18n';
import { IOTypeBadge, StatusBadge } from '../components/common/StatusBadge';
import { ChecklistPanel } from '../components/reports/ChecklistPanel';
import { ElementsPanel } from '../components/reports/ElementsPanel';
import { PemReadinessPanel } from '../components/reports/PemReadinessPanel';
import { type ReportsSubTab, useProjectStore, useUiStore } from '../store/stores';
import type { PemReadinessResponse, ProjectSummary } from '../types';

export function ReportsPage() {
  const { t } = useI18n();
  const { activeProjectId } = useProjectStore();
  const { reportsSubTab: subTab, setReportsSubTab: setSubTab } = useUiStore();
  const [summary, setSummary] = useState<ProjectSummary | null>(null);
  const [readiness, setReadiness] = useState<PemReadinessResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    if (!activeProjectId) return;
    setLoading(true);
    try {
      const [nextSummary, nextReadiness] = await Promise.all([
        api.getSummary(activeProjectId),
        api.getPemReadiness(activeProjectId),
      ]);
      setSummary(nextSummary);
      setReadiness(nextReadiness);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [activeProjectId]);

  if (!activeProjectId) {
    return (
      <div className="mx-auto max-w-3xl p-8 text-center text-slate-400">
        {t('reports.selectProject')}
      </div>
    );
  }

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 lg:py-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-white">{t('reports.title')}</h1>
          <p className="text-sm text-slate-400">
            Preparación y resultados de las pruebas PEM: elementos, E/S, analógicas, motores, variadores, robots, topología y checklist.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={load}
            className="min-h-[46px] px-3 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-200 flex items-center gap-1.5 text-sm font-semibold"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            Actualizar
          </button>
          <a
            href={api.excelReportUrl(activeProjectId)}
            className="hidden md:flex min-h-[46px] px-4 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-sm items-center gap-2"
          >
            <FileSpreadsheet className="h-5 w-5" />
            {t('reports.exportExcel')}
          </a>
          <a
            href={api.asBuiltExcelUrl(activeProjectId)}
            title="Cambios de campo, cruces, motores invertidos y notas para EPLAN / SEE Electrical"
            className="hidden md:flex min-h-[46px] px-4 rounded-xl border border-amber-500/50 bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 font-bold text-sm items-center gap-2"
          >
            <FileSpreadsheet className="h-5 w-5" />
            Hoja As-Built (.xlsx)
          </a>
          <a
            href={api.pdfReportUrl(activeProjectId)}
            className="hidden md:flex min-h-[46px] px-4 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold text-sm items-center gap-2"
          >
            <FileText className="h-5 w-5" />
            {t('reports.exportPdf')}
          </a>
        </div>
      </div>

      <div className="inline-flex flex-wrap rounded-xl border border-slate-800 bg-slate-900 p-1 gap-1">
        {[
          { id: 'readiness' as ReportsSubTab, label: t('reports.tab.readiness'), icon: ClipboardCheck },
          { id: 'summary' as ReportsSubTab, label: t('reports.tab.summary'), icon: FileText },
          { id: 'elements' as ReportsSubTab, label: t('reports.tab.elements'), icon: Boxes },
          { id: 'checklist' as ReportsSubTab, label: t('reports.tab.checklist'), icon: ClipboardCheck },
        ].map((t) => {
          const Icon = t.icon;
          const active = subTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id)}
              className={`min-h-[42px] px-3.5 rounded-lg text-xs sm:text-sm font-bold flex items-center gap-2 transition ${
                active ? 'bg-amber-500 text-slate-950 shadow' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <Icon className="h-4 w-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      {subTab === 'elements' && <ElementsPanel />}
      {subTab === 'checklist' && <ChecklistPanel />}
      {subTab === 'readiness' && (
        <PemReadinessPanel data={readiness} loading={loading} onRefresh={load} />
      )}

      {subTab === 'summary' && summary && (
        <>
          {/* KPIs */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {[
              { label: 'Total', value: summary.total_signals, cls: 'text-white' },
              { label: 'OK', value: summary.ok_count, cls: 'text-emerald-400' },
              { label: 'NOK', value: summary.nok_count, cls: 'text-rose-400' },
              { label: 'Cruces', value: summary.crossed_count, cls: 'text-amber-400' },
              { label: 'Pendientes', value: summary.pending_count, cls: 'text-slate-300' },
              { label: 'Progreso', value: `${summary.progress_pct}%`, cls: 'text-sky-400' },
            ].map((k) => (
              <div key={k.label} className="rounded-xl border border-slate-800 bg-slate-900 p-4 text-center">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">{k.label}</div>
                <div className={`mt-1 text-3xl font-black font-mono-ind ${k.cls}`}>{k.value}</div>
              </div>
            ))}
          </div>

          {/* Incidencias */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800">
              <div className="flex items-center gap-2 font-bold text-slate-100">
                <AlertTriangle className="h-5 w-5 text-amber-400" />
                {t('reports.issues')} ({summary.punch_list.length})
              </div>
            </div>
            {summary.punch_list.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-400">
                No hay señales marcadas como NOK o CRUCE.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950 text-slate-400 uppercase">
                    <tr>
                      <th className="px-3 py-2.5">Tag</th>
                      <th className="px-3 py-2.5">Dirección</th>
                      <th className="px-3 py-2.5">Tipo</th>
                      <th className="px-3 py-2.5">Ubicación / Hilo</th>
                      <th className="px-3 py-2.5">Estado</th>
                      <th className="px-3 py-2.5">Detalle</th>
                      <th className="px-3 py-2.5">Foto</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {summary.punch_list.map((item) => (
                      <tr key={item.signal_id} className="hover:bg-slate-800/40">
                        <td className="px-3 py-2.5 font-bold text-white">{item.tag}</td>
                        <td className="px-3 py-2.5 font-mono-ind text-sky-300">{item.address}</td>
                        <td className="px-3 py-2.5">
                          <IOTypeBadge type={item.io_type} />
                        </td>
                        <td className="px-3 py-2.5 font-mono-ind text-slate-300">
                          {[item.cabinet, item.module, item.channel].filter(Boolean).join('/') || '-'} · Hilo{' '}
                          {item.wire_number || '-'}
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge status={item.check_status} />
                        </td>
                        <td className="px-3 py-2.5 text-slate-300">
                          {item.crossed_with_tag
                            ? `Cruce con ${item.crossed_with_tag}${item.crossed_with_address ? ` (${item.crossed_with_address})` : ''}. `
                            : ''}
                          {item.notes || '-'}
                        </td>
                        <td className="px-3 py-2.5">
                          {item.photo_path ? (
                            <a href={item.photo_path} target="_blank" rel="noreferrer">
                              <img
                                src={item.photo_path}
                                alt={item.tag}
                                className="h-12 w-16 object-cover rounded border border-slate-700"
                              />
                            </a>
                          ) : (
                            <span className="text-slate-500">-</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Analog linearity summary */}
          {summary.analog_summary.length > 0 && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-800 font-bold text-slate-100">
                Resumen de linealidad analógica (0 / 50 / 100%)
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950 text-slate-400 uppercase">
                    <tr>
                      <th className="px-3 py-2.5">Tag</th>
                      <th className="px-3 py-2.5">Dirección</th>
                      <th className="px-3 py-2.5">Fabricante</th>
                      <th className="px-3 py-2.5">Rango Ing.</th>
                      <th className="px-3 py-2.5">0%</th>
                      <th className="px-3 py-2.5">50%</th>
                      <th className="px-3 py-2.5">100%</th>
                      <th className="px-3 py-2.5">Error máx %FS</th>
                      <th className="px-3 py-2.5">Estado</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {summary.analog_summary.map((a) => (
                      <tr key={a.signal_id}>
                        <td className="px-3 py-2 font-bold text-white">{a.tag}</td>
                        <td className="px-3 py-2 font-mono-ind text-sky-300">{a.address}</td>
                        <td className="px-3 py-2 uppercase text-slate-400">{a.plc_vendor}</td>
                        <td className="px-3 py-2 font-mono-ind text-slate-300">{a.eng_range}</td>
                        <td className="px-3 py-2 font-mono-ind">{a.measured_0 ?? '-'}</td>
                        <td className="px-3 py-2 font-mono-ind">{a.measured_50 ?? '-'}</td>
                        <td className="px-3 py-2 font-mono-ind">{a.measured_100 ?? '-'}</td>
                        <td className="px-3 py-2 font-mono-ind font-bold text-emerald-300">
                          {a.linearity_max_error_pct !== null ? `${a.linearity_max_error_pct.toFixed(2)}%` : '-'}
                        </td>
                        <td className="px-3 py-2">
                          <StatusBadge status={a.check_status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Direct Download hint */}
          <div className="flex justify-end text-xs text-slate-500 items-center gap-1">
            <Download className="h-3.5 w-3.5" />
            Los archivos PDF y Excel se generan en vivo desde SQLite incluyendo fotos adjuntas.
          </div>
        </>
      )}
    </div>
  );
}
