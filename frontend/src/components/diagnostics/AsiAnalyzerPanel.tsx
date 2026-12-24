import { useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Cable,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Info,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Upload,
  X,
  XCircle,
} from 'lucide-react';
import { api } from '../../api/client';
import type { AsiAnalyzerResponse, AsiFinding, AsiFindingSeverity } from '../../types';

type SeverityFilter = 'all' | AsiFindingSeverity;
const ACCEPT = '.ASCFZ,.ascfz,.AS3WKS,.as3wks,.xlsx,.xlsm,.zip';

function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function severityStyle(severity: AsiFindingSeverity) {
  if (severity === 'error') return { card: 'border-rose-500/40 bg-rose-500/10', text: 'text-rose-200', chip: 'bg-rose-500/20 text-rose-200', Icon: XCircle };
  if (severity === 'warning') return { card: 'border-amber-500/40 bg-amber-500/10', text: 'text-amber-200', chip: 'bg-amber-500/20 text-amber-200', Icon: AlertTriangle };
  if (severity === 'info') return { card: 'border-sky-500/30 bg-sky-500/5', text: 'text-sky-200', chip: 'bg-sky-500/20 text-sky-200', Icon: Info };
  return { card: 'border-emerald-500/30 bg-emerald-500/5', text: 'text-emerald-200', chip: 'bg-emerald-500/20 text-emerald-200', Icon: CheckCircle2 };
}

function FindingCard({ finding }: { finding: AsiFinding }) {
  const meta = severityStyle(finding.severity);
  const Icon = meta.Icon;
  return (
    <div className={`rounded-xl border p-3.5 ${meta.card}`}>
      <div className="flex items-start gap-2.5">
        <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${meta.text}`} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className={`text-sm font-extrabold ${meta.text}`}>{finding.title}</h3>
            <span className={`rounded-md px-1.5 py-0.5 text-[9px] font-extrabold uppercase tracking-wide ${meta.chip}`}>{finding.category}</span>
            {finding.circuit != null && (
              <span className="rounded-md border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-[9px] font-bold text-slate-400">
                C{finding.circuit + 1}{finding.address != null ? ` #${finding.address}` : ''}
              </span>
            )}
          </div>
          <div className="mt-1.5 text-xs leading-relaxed text-slate-300">
            <span className="font-bold text-slate-200">Causa: </span>{finding.cause}
          </div>
          <div className="mt-1 text-xs leading-relaxed text-slate-300">
            <span className="font-bold text-slate-200">Recomendación: </span>{finding.recommendation}
          </div>
          {finding.evidence && (
            <div className="mt-1.5 break-words rounded-lg bg-slate-950/50 px-2 py-1 font-mono-ind text-[10px] text-slate-400">
              {finding.evidence}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function AsiAnalyzerPanel() {
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<AsiAnalyzerResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>('all');
  const inputRef = useRef<HTMLInputElement | null>(null);

  const filteredFindings = useMemo(
    () => (result ? result.findings.filter((f) => severityFilter === 'all' || f.severity === severityFilter) : []),
    [result, severityFilter],
  );

  const addFiles = (incoming: File[]) => {
    const accepted = incoming.filter((f) => /\.(ascfz|as3wks|xlsx|xlsm|zip)$/i.test(f.name));
    if (accepted.length < incoming.length) {
      setError('Solo se aceptan backups .ASCFZ, workspaces .AS3WKS y exportaciones TIA .xlsx/.xlsm.');
    } else {
      setError('');
    }
    setFiles((prev) => {
      const merged = [...prev];
      for (const file of accepted) {
        if (!merged.some((f) => f.name === file.name && f.size === file.size)) merged.push(file);
      }
      return merged;
    });
    setResult(null);
  };

  const clearAll = () => {
    setFiles([]);
    setResult(null);
    setError('');
    setSeverityFilter('all');
    if (inputRef.current) inputRef.current.value = '';
  };

  const analyze = async () => {
    if (files.length === 0) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.analyzeAsiBackup(files);
      setResult(res);
    } catch (e) {
      setError(`No se pudo analizar el backup: ${(e as Error).message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-extrabold text-white">
              <Cable className="h-5 w-5 text-cyan-400" /> Analizador de backup ASi
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              Sube el backup de configuración exportado desde <b className="text-slate-200">ASimon</b> para revisar maestro, circuitos, esclavos, corriente, direccionamiento y seguridad. Opcionalmente añade la exportación de tags de TIA para validar direcciones.
            </p>
          </div>
          <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-[10px] font-extrabold uppercase tracking-wide text-cyan-300">
            Análisis local · sin PLC
          </span>
        </div>

        <div className="hidden md:block">
          <input
            ref={inputRef}
            type="file"
            multiple
            accept={ACCEPT}
            className="hidden"
            onChange={(event) => {
              addFiles(Array.from(event.target.files ?? []));
              event.target.value = '';
            }}
          />
          <div
            onDragOver={(event) => { event.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragOver(false);
              addFiles(Array.from(event.dataTransfer.files ?? []));
            }}
            className={`mt-4 rounded-2xl border-2 border-dashed p-5 text-center transition ${
              dragOver ? 'border-cyan-400 bg-cyan-500/10' : 'border-slate-700 bg-slate-950/60'
            }`}
          >
            <Upload className="mx-auto h-7 w-7 text-slate-500" />
            <div className="mt-2 text-sm font-bold text-slate-200">Arrastra el backup ASimon o pulsa para seleccionar</div>
            <div className="mt-1 text-[11px] leading-relaxed text-slate-500">
              <b className="text-slate-400">.ASCFZ</b> (configuración, obligatorio) · <b className="text-slate-400">.AS3WKS</b> (workspace, opcional) · <b className="text-slate-400">.xlsx</b> (tags TIA, opcional)
            </div>
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="mt-3 min-h-[38px] rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-4 text-xs font-extrabold text-cyan-300 hover:bg-cyan-500/20"
            >
              Elegir archivos
            </button>
          </div>

          {files.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {files.map((file, index) => (
                <div key={`${file.name}-${index}`} className="flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2">
                  {file.name.toLowerCase().endsWith('.xlsx') || file.name.toLowerCase().endsWith('.xlsm') ? (
                    <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
                  ) : (
                    <FileText className="h-4 w-4 text-amber-400" />
                  )}
                  <div className="max-w-[280px]">
                    <div className="truncate text-[11px] font-bold text-slate-200">{file.name}</div>
                    <div className="text-[9px] text-slate-500">{fileSize(file.size)}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => { setFiles((prev) => prev.filter((_, i) => i !== index)); setResult(null); }}
                    title="Quitar archivo"
                    className="rounded-md p-1 text-slate-500 hover:bg-slate-800 hover:text-slate-200"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="mt-4 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void analyze()}
              disabled={files.length === 0 || loading}
              className="min-h-[42px] flex items-center gap-2 rounded-xl bg-cyan-500 px-4 text-xs font-extrabold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
            >
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldAlert className="h-4 w-4" />}
              {loading ? 'Analizando...' : 'Analizar backup ASi'}
            </button>
            <button
              type="button"
              onClick={clearAll}
              disabled={files.length === 0 && !result}
              className="min-h-[42px] flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-950 px-4 text-xs font-bold text-slate-300 hover:bg-slate-800 disabled:opacity-40"
            >
              <RefreshCw className="h-4 w-4" /> Limpiar
            </button>
            <span className="text-[11px] text-slate-500">El análisis se hace en local; no se envía nada fuera de tu PC.</span>
          </div>
        </div>

        <div className="mt-4 rounded-xl border border-slate-700 bg-slate-950 p-4 text-xs text-slate-400 md:hidden">
          El analizador de backups ASimon está disponible en la versión de escritorio.
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
          <b>Error:</b> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="text-[10px] font-extrabold uppercase tracking-widest text-slate-500">Resultado del análisis</div>
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <h2 className="text-2xl font-black text-white">{result.master.name || 'Backup ASi'}</h2>
                  {result.master.order_number && <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 font-mono-ind text-[10px] text-slate-300">{result.master.order_number}</span>}
                  {result.master.ip_address && <span className="rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2 py-1 font-mono-ind text-[10px] text-cyan-300">{result.master.ip_address}</span>}
                </div>
                {result.master.description && <p className="mt-1 max-w-3xl text-[11px] leading-relaxed text-slate-400">{result.master.description}</p>}
              </div>
              <div className="flex flex-wrap gap-2">
                {(['error', 'warning', 'info', 'ok'] as AsiFindingSeverity[]).map((sev) => {
                  const count = result.summary[sev === 'error' ? 'errors' : sev === 'warning' ? 'warnings' : sev === 'info' ? 'infos' : 'oks'];
                  const meta = severityStyle(sev);
                  return (
                    <span key={sev} className={`rounded-xl border px-3 py-1.5 text-[11px] font-extrabold ${meta.card} ${meta.text}`}>
                      {count} {sev === 'error' ? 'errores' : sev === 'warning' ? 'avisos' : sev === 'info' ? 'info' : 'OK'}
                    </span>
                  );
                })}
              </div>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3"><div className="text-xl font-black text-white">{result.summary.circuits}</div><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Circuitos ASi</div></div>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3"><div className="text-xl font-black text-cyan-300">{result.summary.slaves}</div><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Esclavos ASi</div></div>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3"><div className="text-xl font-black text-amber-300">{result.summary.safety_slaves}</div><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Safety</div></div>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3"><div className="text-xl font-black text-emerald-300">{result.summary.tia_tags || '—'}</div><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Tags TIA</div></div>
            </div>

            {(result.master.gateway || result.master.netmask || result.master.profinet_name || result.master.package_version) && (
              <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-[11px] text-slate-400">
                {result.master.gateway && <span><b className="text-slate-300">Gateway:</b> {result.master.gateway}</span>}
                {result.master.netmask && <span><b className="text-slate-300">Máscara:</b> {result.master.netmask}</span>}
                {result.master.profinet_name && <span><b className="text-slate-300">PROFINET:</b> {result.master.profinet_name}</span>}
                {result.master.package_version && <span><b className="text-slate-300">ASimon:</b> {result.master.package_version}</span>}
              </div>
            )}
          </div>

          {result.circuits.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-extrabold text-white">Circuitos ASi y consumo</h3>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {result.circuits.map((circuit) => {
                  const pct = circuit.current_pct;
                  const color = pct == null ? 'bg-slate-500' : pct > 100 ? 'bg-rose-500' : pct > 80 ? 'bg-amber-500' : 'bg-emerald-500';
                  return (
                    <div key={circuit.index} className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="text-sm font-extrabold text-white">Circuito {circuit.label}</div>
                        <div className="text-[11px] text-slate-400">{circuit.slaves} esclavos · {circuit.safety_slaves} safety · {circuit.asi5_slaves} ASi-5</div>
                      </div>
                      <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-950">
                        <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.min(100, pct ?? 0)}%` }} />
                      </div>
                      <div className="mt-1.5 flex items-center justify-between text-[11px]">
                        <span className="text-slate-400">
                          {circuit.current_ma} mA {circuit.current_limit_ma != null ? `/ ${circuit.current_limit_ma} mA` : '· límite no disponible'}
                        </span>
                        <span className={pct != null && pct > 100 ? 'font-extrabold text-rose-300' : pct != null && pct > 80 ? 'font-extrabold text-amber-300' : 'text-emerald-300'}>
                          {pct != null ? `${pct.toFixed(1)} %` : '—'}
                        </span>
                      </div>
                      <div className="mt-2 text-[11px] text-slate-500">
                        Direcciones: <span className="font-mono-ind text-slate-300">{circuit.addresses.join(', ') || '—'}</span>
                        {circuit.aux_current_ma > 0 && <span> · auxiliar: {circuit.aux_current_ma} mA</span>}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-extrabold text-white">Diagnóstico y recomendaciones</h3>
              <div className="flex flex-wrap gap-1.5">
                {(['all', 'error', 'warning', 'info', 'ok'] as SeverityFilter[]).map((sev) => (
                  <button
                    key={sev}
                    type="button"
                    onClick={() => setSeverityFilter(sev)}
                    className={`min-h-[30px] rounded-lg px-2.5 text-[10px] font-bold ${severityFilter === sev ? 'bg-cyan-500 text-slate-950' : 'border border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800'}`}
                  >
                    {sev === 'all' ? 'Todo' : sev === 'error' ? 'Errores' : sev === 'warning' ? 'Avisos' : sev === 'info' ? 'Info' : 'Correcto'}
                  </button>
                ))}
              </div>
            </div>
            <div className="space-y-2">
              {filteredFindings.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 text-xs text-slate-400">No hay resultados para este filtro.</div>
              ) : (
                filteredFindings.map((finding) => <FindingCard key={finding.id} finding={finding} />)
              )}
            </div>
          </div>

          {result.slaves.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-extrabold text-white">Esclavos ASi configurados</h3>
              <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900">
                <table className="w-full min-w-[900px] text-left text-[11px]">
                  <thead className="border-b border-slate-800 text-[10px] uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-3 py-2.5">Circuito</th>
                      <th className="px-3 py-2.5">Dirección</th>
                      <th className="px-3 py-2.5">Tipo</th>
                      <th className="px-3 py-2.5">Dispositivo</th>
                      <th className="px-3 py-2.5">Corriente</th>
                      <th className="px-3 py-2.5">Auxiliar</th>
                      <th className="px-3 py-2.5">Avisos</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.slaves.map((slave) => (
                      <tr key={`${slave.circuit}-${slave.address}`} className="border-b border-slate-800/70 last:border-0 hover:bg-slate-800/30">
                        <td className="px-3 py-2 font-bold text-slate-300">C{slave.circuit + 1}</td>
                        <td className="px-3 py-2 font-mono-ind text-cyan-300">#{slave.address}</td>
                        <td className="px-3 py-2">
                          <span className={slave.safety ? 'font-bold text-amber-300' : 'text-slate-300'}>{slave.type_label}</span>
                        </td>
                        <td className="px-3 py-2 font-mono-ind text-slate-300">{slave.device || '—'}</td>
                        <td className="px-3 py-2 font-mono-ind text-slate-300">{slave.max_asi_current_ma} mA</td>
                        <td className="px-3 py-2 font-mono-ind text-slate-500">{slave.max_aux_current_ma} mA</td>
                        <td className="px-3 py-2">
                          <div className="flex flex-wrap gap-1">
                            {slave.safety && <span className="rounded-md bg-amber-500/15 px-1.5 py-0.5 text-[9px] font-bold text-amber-300">Safety</span>}
                            {(slave.use_standard_inputs_in_safety || slave.use_standard_outputs_in_safety) && <span className="rounded-md bg-rose-500/15 px-1.5 py-0.5 text-[9px] font-bold text-rose-300">Bits en safety</span>}
                            {slave.deactivated && <span className="rounded-md bg-slate-500/20 px-1.5 py-0.5 text-[9px] font-bold text-slate-300">Desactivado</span>}
                            {(slave.error_filter || slave.hide_aux_periphery_errors) && <span className="rounded-md bg-amber-500/15 px-1.5 py-0.5 text-[9px] font-bold text-amber-300">Filtro diag.</span>}
                            {slave.pre_addressing_required && <span className="rounded-md bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-bold text-sky-300">Pre-dir.</span>}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {result.tia_exports.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-extrabold text-white">Exportaciones de tags TIA</h3>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {result.tia_exports.map((exp) => (
                  <div key={exp.filename} className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
                    <div className="flex items-center gap-2 text-xs font-extrabold text-slate-200"><FileSpreadsheet className="h-4 w-4 text-emerald-400" /> {exp.filename}</div>
                    {exp.error ? (
                      <p className="mt-2 text-[11px] text-rose-300">{exp.error}</p>
                    ) : (
                      <>
                        <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                          <div className="rounded-lg bg-slate-950 p-2"><div className="text-base font-black text-white">{exp.tags}</div><div className="text-[9px] uppercase tracking-wide text-slate-500">Tags</div></div>
                          <div className="rounded-lg bg-slate-950 p-2"><div className="text-base font-black text-cyan-300">{exp.inputs}</div><div className="text-[9px] uppercase tracking-wide text-slate-500">Entradas</div></div>
                          <div className="rounded-lg bg-slate-950 p-2"><div className="text-base font-black text-orange-300">{exp.outputs}</div><div className="text-[9px] uppercase tracking-wide text-slate-500">Salidas</div></div>
                        </div>
                        <div className="mt-2 text-[11px] text-slate-400">
                          {exp.diagnostic_flags} flags de diagnóstico · Path: {exp.paths.join(', ') || '—'}
                        </div>
                        <div className={`mt-2 rounded-lg px-2 py-1 text-[10px] font-bold ${exp.duplicate_addresses.length ? 'bg-rose-500/10 text-rose-300' : 'bg-emerald-500/10 text-emerald-300'}`}>
                          {exp.duplicate_addresses.length ? `${exp.duplicate_addresses.length} dirección(es) duplicada(s)` : 'Sin direcciones duplicadas'}
                        </div>
                      </>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-2 text-[11px] text-slate-500">
            <span><b className="text-slate-400">Archivos analizados:</b> {result.sources.join(', ')}</span>
            <span>·</span>
            <span>Este análisis revisa la configuración exportada; no lee valores en tiempo real del maestro.</span>
          </div>
        </div>
      )}

      {!result && !loading && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 text-[11px] leading-relaxed text-slate-400">
          <div className="flex items-center gap-2 text-xs font-extrabold text-slate-200"><Info className="h-4 w-4 text-sky-400" /> Qué comprueba</div>
          <ul className="mt-2 list-inside list-disc space-y-1">
            <li>Maestro, circuitos, IP y versión de ASimon.</li>
            <li>Direcciones ASi duplicadas, huecos y esclavos desactivados.</li>
            <li>Consumo de corriente ASi por circuito frente al límite del maestro.</li>
            <li>Bits estándar dentro de la configuración de seguridad y filtros de diagnóstico.</li>
            <li>Opciones de ASimon que ocultan errores (por ejemplo, fieldbus inactivo).</li>
            <li>Si añades un Excel de TIA: tags, entradas/salidas, flags y direcciones lógicas duplicadas.</li>
          </ul>
        </div>
      )}
    </div>
  );
}
