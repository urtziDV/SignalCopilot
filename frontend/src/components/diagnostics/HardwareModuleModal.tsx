import { useEffect } from 'react';
import { AlertTriangle, CheckCircle2, FileText, X, XCircle } from 'lucide-react';
import type { HardwareChannel, HardwareModule } from '../../types';

function channelIsError(ch: HardwareChannel): boolean {
  return Boolean(ch.fault || ch.check_status === 'NOK' || ch.check_status === 'CROSSED');
}

function digitalStateLabel(ch: HardwareChannel): string {
  if (ch.fault) return ch.fault;
  if (ch.nc_fault) return 'NC en reposo';
  if (ch.bool_value === true) return 'ON';
  if (ch.bool_value === false) return 'OFF';
  return 'SIN DATO';
}

function digitalLedClass(ch: HardwareChannel): string {
  if (channelIsError(ch)) return 'bg-rose-500 shadow-[0_0_10px_#f43f5e]';
  if (ch.nc_fault) return 'bg-amber-400 shadow-[0_0_8px_#fbbf24]';
  if (ch.bool_value === true) return 'bg-emerald-400 shadow-[0_0_8px_#34d399]';
  return 'bg-slate-600';
}

export function HardwareModuleModal({
  module,
  rackName,
  checkedAt,
  onClose,
  onOpenSchematic,
}: {
  module: HardwareModule;
  rackName: string;
  checkedAt?: string;
  onClose: () => void;
  onOpenSchematic?: () => void;
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const isErr = module.status === 'ERROR';
  const isWarn = module.status === 'WARNING';
  const digitalChannels = module.channels.filter((ch) => ch.io_type === 'DI' || ch.io_type === 'DO');

  return (
    <div
      className="fixed inset-0 z-[80] flex items-center justify-center bg-black/75 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={`Detalle del módulo ${module.label}`}
    >
      <div
        className="w-full max-w-5xl max-h-[92vh] overflow-y-auto rounded-2xl border border-slate-600 bg-slate-900 p-5 space-y-4 shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 space-y-1.5">
            <div className="text-[10px] font-extrabold uppercase tracking-widest text-slate-400">
              {rackName} · SLOT {module.slot}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-mono-ind text-2xl font-black text-white">{module.label}</h2>
              {module.designation && (
                <span className="rounded border border-amber-400/50 bg-amber-500/15 px-2 py-0.5 font-mono-ind text-xs font-extrabold text-amber-200">
                  {module.designation}
                </span>
              )}
              <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-bold uppercase text-sky-300">
                {module.module_type}
              </span>
              {module.is_safety && (
                <span className="rounded bg-yellow-400 px-2 py-0.5 text-[10px] font-black uppercase text-slate-950">
                  F-Safety
                </span>
              )}
              <span
                className={`rounded px-2.5 py-0.5 text-[11px] font-extrabold uppercase ${
                  isErr
                    ? 'bg-rose-600 text-white'
                    : isWarn
                      ? 'bg-amber-500 text-slate-950'
                      : 'border border-emerald-500/40 bg-emerald-500/20 text-emerald-300'
                }`}
              >
                {isErr ? 'SF / ERROR' : isWarn ? 'AVISO' : 'RUN'}
              </span>
            </div>
            {module.subtitle && <p className="text-xs text-slate-400">{module.subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="min-h-[38px] min-w-[38px] inline-flex items-center justify-center rounded-lg border border-slate-700 bg-slate-950 text-slate-400 hover:bg-slate-800 hover:text-white"
            aria-label="Cerrar detalle"
            title="Cerrar (Esc)"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
          {[
            ['Modelo', module.device_model || '-'],
            ['Armario', module.cabinet || '-'],
            ['Direcciones', module.address_range || '-'],
            ['IP / bus', module.ip_address || module.bus_type || '-'],
            ['Canales', String(module.channel_count)],
            ['OK', String(module.ok_count)],
            ['NOK', String(module.nok_count)],
            ['Cruces', String(module.crossed_count)],
            ['Comprobado', checkedAt ? new Date(checkedAt).toLocaleString('es-ES') : '-'],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border border-slate-800 bg-slate-950 p-2.5">
              <div className="text-[9px] font-bold uppercase tracking-wide text-slate-500">{label}</div>
              <div className="mt-0.5 break-words text-xs font-bold text-slate-200">{value}</div>
            </div>
          ))}
        </div>

        {module.errors.length > 0 && (
          <div className="rounded-xl border border-rose-500 bg-rose-950/35 p-3 space-y-1">
            <div className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wide text-rose-300">
              <XCircle className="h-4 w-4" /> Errores detectados ({module.errors.length})
            </div>
            <ul className="list-inside list-disc space-y-1 text-xs text-rose-100">
              {module.errors.map((err, index) => (
                <li key={`${err}-${index}`}>{err}</li>
              ))}
            </ul>
          </div>
        )}

        {module.warnings.length > 0 && (
          <div className="rounded-xl border border-amber-500/50 bg-amber-950/30 p-3 space-y-1">
            <div className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wide text-amber-300">
              <AlertTriangle className="h-4 w-4" /> Avisos ({module.warnings.length})
            </div>
            <ul className="list-inside list-disc space-y-1 text-xs text-amber-100">
              {module.warnings.map((warning, index) => (
                <li key={`${warning}-${index}`}>{warning}</li>
              ))}
            </ul>
          </div>
        )}

        <section className="rounded-xl border border-slate-800 bg-slate-950 p-3.5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-extrabold text-white">Pilotos DIO (DI/DO) en vivo</h3>
            <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
              {digitalChannels.length} de {module.channel_count} canales digitales
            </span>
          </div>
          {digitalChannels.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-700 p-4 text-xs text-slate-400">
              Este módulo no tiene canales DI/DO asociados. Puede ser CPU, cabecera de red o accionamiento.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {digitalChannels.map((ch) => {
                const on = ch.bool_value === true;
                const error = channelIsError(ch);
                return (
                  <div
                    key={ch.signal_id}
                    className={`flex items-center gap-2.5 rounded-lg border px-2.5 py-2 ${
                      error
                        ? 'border-rose-500/50 bg-rose-950/30'
                        : ch.nc_fault
                          ? 'border-amber-500/40 bg-amber-950/20'
                          : 'border-slate-800 bg-slate-900'
                    }`}
                  >
                    <span className={`h-3.5 w-3.5 shrink-0 rounded-full ${digitalLedClass(ch)}`} />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[11px] font-extrabold text-white">CH {ch.channel}</span>
                        <span className="font-mono-ind text-[10px] text-slate-400">{ch.io_type}</span>
                        {ch.is_safety && (
                          <span className="rounded bg-yellow-400 px-1 py-0.5 text-[8px] font-black text-slate-950">
                            F
                          </span>
                        )}
                      </div>
                      <div className="truncate text-[11px] text-slate-300" title={`${ch.tag} · ${ch.description}`}>
                        {ch.tag || 'Sin tag'}
                      </div>
                      <div className="truncate font-mono-ind text-[10px] text-sky-300">
                        {ch.address || '-'} · {ch.plc_ref || '-'}
                      </div>
                    </div>
                    <div className="text-right shrink-0">
                      <div
                        className={`text-[11px] font-extrabold ${
                          error ? 'text-rose-300' : ch.nc_fault ? 'text-amber-300' : on ? 'text-emerald-300' : 'text-slate-400'
                        }`}
                      >
                        {digitalStateLabel(ch)}
                      </div>
                      <div className="text-[9px] font-bold uppercase text-slate-500">{ch.check_status}</div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-950 overflow-x-auto">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-3 py-2">
            <h3 className="text-sm font-extrabold text-white">Todos los canales ({module.channels.length})</h3>
            <span className="text-[10px] text-slate-500">Valores en vivo y estado de comprobación</span>
          </div>
          {module.channels.length === 0 ? (
            <div className="p-4 text-xs text-slate-400">Sin canales de E/S asociados directamente.</div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-900 text-[10px] uppercase text-slate-400">
                <tr>
                  <th className="px-3 py-2">Canal</th>
                  <th className="px-3 py-2">Tag</th>
                  <th className="px-3 py-2">Ref. PLC</th>
                  <th className="px-3 py-2">Dirección</th>
                  <th className="px-3 py-2">Tipo</th>
                  <th className="px-3 py-2">NO/NC</th>
                  <th className="px-3 py-2">Valor</th>
                  <th className="px-3 py-2">Estado</th>
                  <th className="px-3 py-2">Descripción</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {module.channels.map((ch) => {
                  const rowError = channelIsError(ch);
                  const isAnalog = ch.io_type === 'AI' || ch.io_type === 'AO';
                  return (
                    <tr
                      key={ch.signal_id}
                      className={rowError ? 'bg-rose-950/25' : ch.nc_fault ? 'bg-amber-950/15' : 'hover:bg-slate-900/60'}
                    >
                      <td className="px-3 py-2 font-mono-ind text-slate-400">{ch.channel}</td>
                      <td className="px-3 py-2 font-mono-ind font-bold text-white">{ch.tag}</td>
                      <td className="whitespace-nowrap px-3 py-2 font-mono-ind text-violet-300">{ch.plc_ref || '-'}</td>
                      <td className="px-3 py-2 font-mono-ind text-sky-300">{ch.address || '-'}</td>
                      <td className="px-3 py-2 font-bold text-slate-200">
                        {ch.io_type}
                        {ch.is_safety && <span className="ml-1 rounded bg-yellow-400 px-1 text-[9px] font-black text-slate-950">F</span>}
                      </td>
                      <td className="px-3 py-2 text-slate-300">{ch.normal_state}</td>
                      <td className="px-3 py-2 font-mono-ind">
                        {isAnalog ? (
                          <span className={ch.fault ? 'font-bold text-rose-400' : 'text-violet-300'}>
                            {ch.ma_value !== null ? `${ch.ma_value} mA` : '-'}
                            {ch.eng_value !== null ? ` (${ch.eng_value} ${ch.eng_unit})` : ''}
                          </span>
                        ) : (
                          <span className={ch.bool_value ? 'font-bold text-emerald-400' : 'text-slate-400'}>
                            {ch.bool_value ? '1' : '0'}
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                            ch.fault
                              ? 'bg-rose-600 text-white'
                              : ch.check_status === 'OK'
                                ? 'bg-emerald-500/20 text-emerald-300'
                                : ch.check_status === 'NOK'
                                  ? 'bg-rose-600 text-white'
                                  : ch.check_status === 'CROSSED'
                                    ? 'bg-amber-500 text-slate-950'
                                    : 'bg-slate-800 text-slate-400'
                          }`}
                        >
                          {ch.fault || ch.check_status}
                        </span>
                      </td>
                      <td className="max-w-xs truncate px-3 py-2 text-slate-300" title={ch.description}>
                        {ch.description || '-'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </section>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3">
          <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
            {isErr ? (
              <>
                <XCircle className="h-4 w-4 text-rose-400" /> Módulo con error; revisa los avisos y el estado de los canales.
              </>
            ) : (
              <>
                <CheckCircle2 className="h-4 w-4 text-emerald-400" /> Detalle de solo lectura del módulo seleccionado.
              </>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {onOpenSchematic && (
              <button
                type="button"
                onClick={onOpenSchematic}
                className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 text-xs font-bold text-amber-300 hover:bg-amber-500/20"
              >
                <FileText className="h-3.5 w-3.5" /> Ver en esquema PDF
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="min-h-[38px] rounded-lg bg-sky-500 px-4 text-xs font-extrabold text-slate-950 hover:bg-sky-400"
            >
              Cerrar
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
