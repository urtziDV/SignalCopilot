import { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Cpu,
  Download,
  FileSpreadsheet,
  Network,
  Sparkles,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import { BusBadge, IOTypeBadge, NormalStateBadge } from '../components/common/StatusBadge';
import { SearchableSelect } from '../components/common/SearchableSelect';
import { useProjectStore, useUiStore } from '../store/stores';
import type { ImportPreview, ResumenPreview, SampleFileInfo, VendorType } from '../types';

const TARGET_FIELD_LABELS: Record<string, string> = {
  tag: 'Tag / Nombre *',
  address: 'Dirección PLC',
  io_type: 'Tipo E/S (DI/DO/AI/AO)',
  data_type: 'Tipo de dato',
  description: 'Descripción / Comentario',
  cabinet: 'Armario',
  module: 'Módulo / Tarjeta',
  channel: 'Canal / Borna',
  wire_number: 'Nº Hilo',
  normal_state: 'Lógica NO / NC',
  bus_type: 'Red (Cable/ASi/IO-Link)',
  bus_master: 'Maestro Bus',
  bus_node_address: 'Esclavo / Puerto',
  bus_port_bit: 'Bit / Canal Bus',
  device_model: 'Modelo Dispositivo',
  eng_min: 'Rango Mín.',
  eng_max: 'Rango Máx.',
  eng_unit: 'Unidad',
};

export function ImportPage() {
  const { activeProjectId, fetchProjects, fetchSignals } = useProjectStore();
  const { setActiveTab, showToast } = useUiStore();

  const [samples, setSamples] = useState<SampleFileInfo[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [resumen, setResumen] = useState<ResumenPreview | null>(null);
  const [includeSpares, setIncludeSpares] = useState(false);
  const [includeIntralogistics, setIncludeIntralogistics] = useState(true);
  const [includeIoIntra, setIncludeIoIntra] = useState(false);
  const [importTestStatus, setImportTestStatus] = useState(false);
  const [updatePlcConn, setUpdatePlcConn] = useState(true);
  const [selectedSheet, setSelectedSheet] = useState<string>('');
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const [vendor, setVendor] = useState<VendorType>('siemens');
  const [mode, setMode] = useState<'merge' | 'replace'>('replace');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.listSamples().then(setSamples).catch(() => undefined);
  }, []);

  if (!activeProjectId) {
    return (
      <div className="mx-auto max-w-3xl p-8 text-center text-slate-400">
        Selecciona o crea un proyecto en la pestaña <b>Proyectos</b> antes de importar señales.
      </div>
    );
  }

  const analyzeFile = async (selected: File, sheet?: string) => {
    setBusy(true);
    try {
      const prev = await api.previewImport(activeProjectId, selected, sheet);
      setFile(selected);
      setPreview(prev);
      setSelectedSheet(prev.active_sheet || '');
      setMapping(prev.suggested_mapping);
      setVendor(prev.detected_vendor);

      if (prev.is_resumen_workbook && !sheet) {
        const resPrev = await api.previewResumenImport(
          activeProjectId,
          selected,
          includeSpares,
          includeIntralogistics,
          includeIoIntra,
        );
        setResumen(resPrev);
        setMode('replace');
        const intraTotal =
          (resPrev.elements_summary.detectores || 0) + (resPrev.elements_summary.motores_intra || 0);
        showToast(
          `Libro RESUMEN detectado: ${resPrev.in_count} IN + ${resPrev.out_count} OUT${intraTotal > 0 ? ` + ${intraTotal} intralogística` : ''} (${resPrev.asi_enriched} ASi)`,
          'ok',
        );
      } else {
        setResumen(null);
        showToast(`Archivo analizado: ${prev.total_rows} filas (${prev.detected_profile})`, 'ok');
      }
    } catch (e) {
      showToast(`Error analizando archivo: ${(e as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const refreshResumenPreview = async (
    nextIncludeSpares: boolean,
    nextIncludeIntralogistics = includeIntralogistics,
    nextIncludeIoIntra = includeIoIntra,
  ) => {
    setIncludeSpares(nextIncludeSpares);
    setIncludeIntralogistics(nextIncludeIntralogistics);
    setIncludeIoIntra(nextIncludeIoIntra);
    if (!file) return;
    setBusy(true);
    try {
      setResumen(
        await api.previewResumenImport(
          activeProjectId,
          file,
          nextIncludeSpares,
          nextIncludeIntralogistics,
          nextIncludeIoIntra,
        ),
      );
    } finally {
      setBusy(false);
    }
  };

  const handleLoadSample = async (filename: string) => {
    const f = await api.fetchSampleAsFile(filename);
    await analyzeFile(f);
  };

  const handleCommitResumen = async () => {
    if (!file) return;
    setBusy(true);
    try {
      const res = await api.commitResumenImport(activeProjectId, file, {
        includeSpares,
        includeIntralogistics,
        includeIoIntra,
        importTestStatus,
        updatePlcConnection: updatePlcConn,
        mode,
      });
      await fetchProjects();
      await fetchSignals(activeProjectId);
      showToast(
        `Libro RESUMEN importado: ${res.total_project_signals} señales (${res.asi_enriched} enriquecidas ASi)`,
        'ok',
      );
      setActiveTab('iocheck');
    } catch (e) {
      showToast(`Error importando RESUMEN: ${(e as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleCommitGeneric = async () => {
    if (!file || !mapping.tag) {
      showToast('Debes mapear la columna Tag / Nombre', 'warn');
      return;
    }
    setBusy(true);
    try {
      const res = await api.commitImport(
        activeProjectId,
        file,
        mapping,
        vendor,
        mode,
        selectedSheet || undefined,
      );
      await fetchSignals(activeProjectId);
      showToast(
        `Importación OK: ${res.imported} nuevas, ${res.updated} actualizadas (total ${res.total_project_signals})`,
        'ok',
      );
      setActiveTab('iocheck');
    } catch (e) {
      showToast(`Error importando: ${(e as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 lg:py-6 space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-white">Importador Inteligente de Señales</h1>
        <p className="text-sm text-slate-400">
          Soporta libros completos <b>PSXXXX_RESUMEN.xlsm</b> (multi-hoja: Red Ethernet, IN, OUT, IO ASI-3/5, EV, MOT, PUERTA), CSV/Excel de <b>TIA Portal</b>, <b>Sysmac Studio</b>, <b>Studio 5000</b>, <b>Eplan</b> y <b>SEE Electrical</b>.
        </p>
      </div>

      {/* Upload + Samples */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <label className="cursor-pointer rounded-2xl border-2 border-dashed border-slate-700 hover:border-amber-500/70 bg-slate-900/70 p-6 flex flex-col items-center justify-center text-center gap-2 transition min-h-[180px]">
          <Upload className="h-10 w-10 text-amber-400" />
          <div className="text-base font-bold text-slate-100">
            {file ? file.name : 'Toca aquí para seleccionar .xlsm, .xlsx o .csv'}
          </div>
          <div className="text-xs text-slate-400">
            {busy
              ? 'Analizando libro...'
              : 'Auto-detecta libros PSXXXX_RESUMEN.xlsm, perfiles TIA/Sysmac/Eplan y hojas Excel'}
          </div>
          <input
            type="file"
            accept=".csv,.xlsx,.xlsm,.txt"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) analyzeFile(f);
            }}
          />
        </label>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
          <div className="text-sm font-bold text-slate-200 flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
            Plantillas de ejemplo listas para probar
          </div>
          <div className="space-y-2">
            {samples.map((s) => (
              <div
                key={s.filename}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2.5"
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-bold text-slate-100">{s.label}</div>
                  <div className="text-xs text-slate-400 truncate">{s.description}</div>
                </div>
                <div className="flex gap-1.5">
                  <button
                    onClick={() => handleLoadSample(s.filename)}
                    disabled={busy}
                    className="min-h-[38px] px-3 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-bold"
                  >
                    Cargar
                  </button>
                  <a
                    href={`/api/import/samples/${encodeURIComponent(s.filename)}`}
                    className="min-h-[38px] px-2.5 flex items-center rounded-lg border border-slate-700 bg-slate-900 text-slate-300 hover:text-white"
                    title="Descargar plantilla"
                  >
                    <Download className="h-4 w-4" />
                  </a>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* ================== MODO LIBRO RESUMEN (.xlsm) ================== */}
      {resumen && (
        <div className="space-y-5">
          <div className="rounded-2xl border-2 border-amber-500/60 bg-slate-900 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 text-amber-300 font-extrabold text-lg">
                  <Sparkles className="h-5 w-5" />
                  Modo Libro Resumen detectado ({resumen.sheet_count} hojas)
                </div>
                <p className="text-xs text-slate-400">
                  Cruce automático entre <span className="font-mono-ind">Red Ethernet</span>,{' '}
                  <span className="font-mono-ind">IN</span>, <span className="font-mono-ind">OUT</span>,{' '}
                  <span className="font-mono-ind">IO ASI-3</span> y <span className="font-mono-ind">IO ASI-5</span>.
                </p>
              </div>
              <button
                onClick={() => setResumen(null)}
                className="min-h-[36px] px-3 rounded-lg border border-slate-700 text-xs text-slate-300 hover:bg-slate-800"
              >
                Usar importador manual por hoja
              </button>
            </div>

            {/* KPIs */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 font-mono-ind">
              <div className="rounded-xl bg-slate-950 border border-slate-800 p-3 text-center">
                <div className="text-[10px] uppercase text-slate-400">Entradas (IN)</div>
                <div className="text-2xl font-black text-sky-300">{resumen.in_count}</div>
              </div>
              <div className="rounded-xl bg-slate-950 border border-slate-800 p-3 text-center">
                <div className="text-[10px] uppercase text-slate-400">Salidas (OUT)</div>
                <div className="text-2xl font-black text-orange-300">{resumen.out_count}</div>
              </div>
              <div className="rounded-xl bg-slate-950 border border-yellow-500/40 p-3 text-center">
                <div className="text-[10px] uppercase text-yellow-300">Enriq. ASi</div>
                <div className="text-2xl font-black text-yellow-300">{resumen.asi_enriched}</div>
              </div>
              <div className="rounded-xl bg-slate-950 border border-slate-800 p-3 text-center">
                <div className="text-[10px] uppercase text-slate-400">LIBRE omit.</div>
                <div className="text-2xl font-black text-slate-400">{resumen.spares_skipped}</div>
              </div>
              <div className="rounded-xl bg-slate-950 border border-slate-800 p-3 text-center">
                <div className="text-[10px] uppercase text-slate-400">EV / MOT</div>
                <div className="text-2xl font-black text-emerald-300">
                  {resumen.elements_summary.ev}/{resumen.elements_summary.mot}
                </div>
              </div>
              <div className="rounded-xl bg-slate-950 border border-slate-800 p-3 text-center">
                <div className="text-[10px] uppercase text-slate-400">
                  {(resumen.elements_summary.detectores || 0) +
                    (resumen.elements_summary.motores_intra || 0) >
                  0
                    ? 'DET / MOT (PS3)'
                    : 'Puertas'}
                </div>
                <div className="text-2xl font-black text-violet-300">
                  {(resumen.elements_summary.detectores || 0) +
                    (resumen.elements_summary.motores_intra || 0) >
                  0
                    ? `${resumen.elements_summary.detectores || 0}/${resumen.elements_summary.motores_intra || 0}`
                    : resumen.elements_summary.puerta}
                </div>
              </div>
              {(resumen.conveylinx_enriched || 0) > 0 && (
                <div className="rounded-xl bg-slate-950 border border-fuchsia-500/40 p-3 text-center">
                  <div className="text-[10px] uppercase text-fuchsia-300">ConveyLinx</div>
                  <div className="text-2xl font-black text-fuchsia-300">
                    {resumen.conveylinx_enriched}
                  </div>
                </div>
              )}
            </div>

            {/* PLC + ASi Gateways + IO-Link Masters detected */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              {resumen.plc_detected && (
                <div className="rounded-xl border border-sky-500/30 bg-sky-950/20 p-3 flex items-center gap-3">
                  <Cpu className="h-6 w-6 text-sky-400 shrink-0" />
                  <div>
                    <div className="font-bold text-white">
                      PLC detectado: {resumen.plc_detected.name} ({resumen.plc_detected.vendor.toUpperCase()})
                    </div>
                    <div className="font-mono-ind text-sky-300">
                      IP: {resumen.plc_detected.host} · {resumen.plc_detected.model}
                    </div>
                  </div>
                </div>
              )}
              {resumen.asi_gateways.length > 0 && (
                <div className="rounded-xl border border-yellow-500/30 bg-yellow-950/20 p-3 flex items-center gap-3">
                  <Network className="h-6 w-6 text-yellow-400 shrink-0" />
                  <div>
                    <div className="font-bold text-white">
                      Pasarela(s) ASi detectadas ({resumen.asi_gateways.length})
                    </div>
                    <div className="font-mono-ind text-yellow-200">
                      {resumen.asi_gateways.map((g) => `${g.tag || g.name} (${g.ip || '-'} · ${g.referencia})`).join(' · ')}
                    </div>
                  </div>
                </div>
              )}
              {resumen.iolink_masters && resumen.iolink_masters.length > 0 && (
                <div className="rounded-xl border border-cyan-500/30 bg-cyan-950/20 p-3 flex items-center gap-3">
                  <Network className="h-6 w-6 text-cyan-400 shrink-0" />
                  <div>
                    <div className="font-bold text-white">
                      Maestro(s) IO-Link detectados ({resumen.iolink_masters.length})
                    </div>
                    <div className="font-mono-ind text-cyan-200">
                      {resumen.iolink_masters
                        .slice(0, 6)
                        .map((m) => `${m.tag || m.name} (${m.ip || '-'})`)
                        .join(' · ')}
                      {resumen.iolink_masters.length > 6
                        ? ` · +${resumen.iolink_masters.length - 6} más`
                        : ''}
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Import options */}
            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-800 pt-4">
              <div className="flex flex-wrap gap-4 text-xs text-slate-200">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={includeSpares}
                    onChange={(e) => refreshResumenPreview(e.target.checked, includeIntralogistics)}
                    className="h-4 w-4 accent-amber-500"
                  />
                  Incluir reservas (LIBRE)
                </label>
                {(resumen.elements_summary.detectores || 0) +
                  (resumen.elements_summary.motores_intra || 0) >
                  0 && (
                  <label className="flex items-center gap-2 cursor-pointer text-violet-200">
                    <input
                      type="checkbox"
                      checked={includeIntralogistics}
                      onChange={(e) => refreshResumenPreview(includeSpares, e.target.checked, includeIoIntra)}
                      className="h-4 w-4 accent-violet-500"
                    />
                    Incluir DETECTORES / MOTORES (intralogística)
                  </label>
                )}
                {(resumen.elements_summary.io_intra || 0) > 0 && (
                  <label className="flex items-center gap-2 cursor-pointer text-fuchsia-200">
                    <input
                      type="checkbox"
                      checked={includeIoIntra}
                      onChange={(e) => refreshResumenPreview(includeSpares, includeIntralogistics, e.target.checked)}
                      className="h-4 w-4 accent-fuchsia-500"
                    />
                    Incluir módulos IO INTRA ({resumen.elements_summary.io_intra})
                  </label>
                )}
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={updatePlcConn}
                    onChange={(e) => setUpdatePlcConn(e.target.checked)}
                    className="h-4 w-4 accent-amber-500"
                  />
                  Actualizar IP/fabricante PLC
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={importTestStatus}
                    onChange={(e) => setImportTestStatus(e.target.checked)}
                    className="h-4 w-4 accent-amber-500"
                  />
                  Importar marcas TEST I/O = TRUE como OK
                </label>
                <SearchableSelect
                  value={mode}
                  onChange={(val) => setMode(val as 'merge' | 'replace')}
                  options={[
                    { value: 'replace', label: 'Reemplazar lista actual' },
                    { value: 'merge', label: 'Combinar / Actualizar' },
                  ]}
                  searchPlaceholder="Modo..."
                  className="min-w-[190px]"
                  buttonClassName="px-2.5 py-1.5 text-xs font-bold"
                  ariaLabel="Modo de importación"
                />
              </div>

              <button
                onClick={handleCommitResumen}
                disabled={busy}
                className="min-h-[50px] px-6 flex items-center gap-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-extrabold text-sm disabled:opacity-50"
              >
                <CheckCircle2 className="h-5 w-5" />
                Importar {resumen.total_signals} señales del Libro Resumen
              </button>
            </div>
          </div>

          {/* Preview table */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-800 text-sm font-bold text-slate-200">
              Vista previa señales cruzadas (primeras {resumen.preview_signals.length} de {resumen.total_signals})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-950 text-slate-400 uppercase">
                  <tr>
                    <th className="px-3 py-2.5">Tag generado</th>
                    <th className="px-3 py-2.5">Dirección</th>
                    <th className="px-3 py-2.5">Tipo</th>
                    <th className="px-3 py-2.5">NO/NC</th>
                    <th className="px-3 py-2.5">Red / Nodo</th>
                    <th className="px-3 py-2.5">Descripción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {resumen.preview_signals.map((row, idx) => (
                    <tr key={idx} className="hover:bg-slate-800/40">
                      <td className="px-3 py-2 font-mono-ind font-bold text-white">{String(row.tag || '')}</td>
                      <td className="px-3 py-2 font-mono-ind text-sky-300">{String(row.address || '-')}</td>
                      <td className="px-3 py-2">
                        <IOTypeBadge type={String(row.io_type || 'DI')} />
                      </td>
                      <td className="px-3 py-2">
                        <NormalStateBadge state={String(row.normal_state || 'NO')} />
                      </td>
                      <td className="px-3 py-2">
                        <BusBadge
                          busType={String(row.bus_type || 'HARDWIRED')}
                          node={String(row.bus_node_address || '')}
                        />
                      </td>
                      <td className="px-3 py-2 text-slate-300">{String(row.description || '')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ================== GENERIC MAPPING & PREVIEW ================== */}
      {preview && !resumen && (
        <div className="space-y-5">
          <div className="rounded-2xl border border-slate-700 bg-slate-900 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-extrabold text-white">Mapeo de columnas</h2>
                <p className="text-xs text-slate-400">
                  Perfil detectado: <span className="text-amber-300 font-bold uppercase">{preview.detected_profile}</span> ·{' '}
                  {preview.total_rows} filas encontradas
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {preview.sheet_names.length > 1 && file && (
                  <SearchableSelect
                    value={selectedSheet}
                    onChange={(val) => analyzeFile(file, val)}
                    options={preview.sheet_names.map((sh) => ({
                      value: sh,
                      label: `Hoja: ${sh}`,
                      keywords: sh,
                    }))}
                    searchPlaceholder="Buscar hoja..."
                    className="min-w-[170px]"
                    buttonClassName="min-h-[42px] border-amber-500/40 px-3 text-xs font-bold text-amber-200"
                    ariaLabel="Seleccionar hoja de Excel"
                  />
                )}
                <SearchableSelect
                  value={vendor}
                  onChange={(val) => setVendor(val as VendorType)}
                  options={[
                    { value: 'siemens', label: 'Escala Siemens (0–27648)' },
                    { value: 'omron', label: 'Escala Omron (0–8000)' },
                    { value: 'rockwell', label: 'Escala Rockwell (0–16383)' },
                  ]}
                  searchPlaceholder="Escala..."
                  className="min-w-[205px]"
                  buttonClassName="min-h-[42px] px-3 text-xs font-bold"
                  ariaLabel="Escala analógica por fabricante"
                />
                <SearchableSelect
                  value={mode}
                  onChange={(val) => setMode(val as 'merge' | 'replace')}
                  options={[
                    { value: 'merge', label: 'Combinar / Actualizar' },
                    { value: 'replace', label: 'Reemplazar lista actual' },
                  ]}
                  searchPlaceholder="Modo..."
                  className="min-w-[185px]"
                  buttonClassName="min-h-[42px] px-3 text-xs font-bold"
                  menuAlign="right"
                  ariaLabel="Modo de importación genérica"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {Object.entries(TARGET_FIELD_LABELS).map(([field, label]) => (
                <div key={field}>
                  <label className="block text-[11px] font-semibold uppercase text-slate-400 mb-1">{label}</label>
                  <SearchableSelect
                    value={mapping[field] ?? ''}
                    onChange={(val) => setMapping({ ...mapping, [field]: val || null })}
                    options={[
                      { value: '', label: '— No mapear —' },
                      ...preview.headers.map((h) => ({ value: h, label: h })),
                    ]}
                    searchPlaceholder="Buscar columna..."
                    buttonClassName="min-h-[40px] px-2.5 text-xs"
                    ariaLabel={`Mapear ${label}`}
                  />
                </div>
              ))}
            </div>

            <div className="flex justify-end">
              <button
                onClick={handleCommitGeneric}
                disabled={busy}
                className="min-h-[48px] px-6 flex items-center gap-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-extrabold text-sm"
              >
                <CheckCircle2 className="h-5 w-5" />
                Importar {preview.total_rows} señales al proyecto
              </button>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-800 text-sm font-bold text-slate-200">
              Previsualización (primeras {preview.parsed_preview.length} filas)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-950 text-slate-400 uppercase">
                  <tr>
                    <th className="px-3 py-2.5">Tag</th>
                    <th className="px-3 py-2.5">Dirección</th>
                    <th className="px-3 py-2.5">Tipo</th>
                    <th className="px-3 py-2.5">NO/NC</th>
                    <th className="px-3 py-2.5">Red</th>
                    <th className="px-3 py-2.5">Descripción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {preview.parsed_preview.map((row, idx) => (
                    <tr key={idx} className="hover:bg-slate-800/40">
                      <td className="px-3 py-2 font-bold text-slate-100">{String(row.tag || '')}</td>
                      <td className="px-3 py-2 font-mono-ind text-sky-300">{String(row.address || '-')}</td>
                      <td className="px-3 py-2">
                        <IOTypeBadge type={String(row.io_type || 'DI')} />
                      </td>
                      <td className="px-3 py-2">
                        <NormalStateBadge state={String(row.normal_state || 'NO')} />
                      </td>
                      <td className="px-3 py-2">
                        <BusBadge
                          busType={String(row.bus_type || 'HARDWIRED')}
                          node={String(row.bus_node_address || '')}
                        />
                      </td>
                      <td className="px-3 py-2 text-slate-300 max-w-xs truncate">{String(row.description || '')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
