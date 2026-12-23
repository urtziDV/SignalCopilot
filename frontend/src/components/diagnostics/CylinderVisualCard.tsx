import { useEffect, useState } from 'react';
import { Clock, FileText, Play, Trash2, Zap } from 'lucide-react';
import { api } from '../../api/client';
import { useLiveStore, useUiStore } from '../../store/stores';
import type { ActuatorItem } from '../../types';

interface CylinderVisualCardProps {
  projectId: number;
  actuator: ActuatorItem;
  hasSchematics: boolean;
  testing: boolean;
  onTest: (act: ActuatorItem) => void;
  onUpdateTimeout: (act: ActuatorItem, timeoutSec: number) => void;
  onDelete: (act: ActuatorItem) => void;
}

export function CylinderVisualCard({
  projectId,
  actuator: act,
  hasSchematics,
  testing,
  onTest,
  onUpdateTimeout,
  onDelete,
}: CylinderVisualCardProps) {
  const { readings } = useLiveStore();
  const { showToast, openSchematicViewer } = useUiStore();
  const [pulsingId, setPulsingId] = useState<number | null>(null);
  const [timeoutDraft, setTimeoutDraft] = useState<string>(String(act.timeout_sec ?? 5));

  useEffect(() => {
    setTimeoutDraft(String(act.timeout_sec ?? 5));
  }, [act.timeout_sec]);

  const commitTimeout = () => {
    const num = Number(timeoutDraft.replace(',', '.'));
    if (Number.isNaN(num)) {
      setTimeoutDraft(String(act.timeout_sec ?? 5));
      return;
    }
    const clamped = Math.round(Math.max(0.5, Math.min(60, num)) * 10) / 10;
    setTimeoutDraft(String(clamped));
    if (clamped !== act.timeout_sec) {
      onUpdateTimeout(act, clamped);
    }
  };

  const hasRet = act.di_retracted_id !== null;
  const hasExt = act.di_extended_id !== null;
  const hasAnySensor = hasRet || hasExt;
  const isDouble = act.actuator_type === 'cylinder_double' && act.do_retract_id !== null;

  const doExtOn = Boolean(readings[act.do_extend_id]?.bool_value);
  const doRetOn = act.do_retract_id !== null ? Boolean(readings[act.do_retract_id]?.bool_value) : false;
  const diRetOn = act.di_retracted_id !== null ? Boolean(readings[act.di_retracted_id]?.bool_value) : false;
  const diExtOn = act.di_extended_id !== null ? Boolean(readings[act.di_extended_id]?.bool_value) : false;

  // Determine visual piston state & position
  let cylState: 'RETRACTED' | 'EXTENDED' | 'MIDDLE' | 'BOTH_ON' | 'COIL_ONLY' = 'MIDDLE';
  let statusLabel = 'INTERMEDIO';
  let statusCls = 'border-slate-600 bg-slate-800 text-slate-300';
  let pistonX = 112; // center

  if (hasRet && hasExt && diRetOn && diExtOn) {
    cylState = 'BOTH_ON';
    statusLabel = 'FALLO: AMBOS SENSORES ON';
    statusCls = 'border-rose-500 bg-rose-600 text-white';
    pistonX = 112;
  } else if (hasExt && diExtOn && !diRetOn) {
    cylState = 'EXTENDED';
    statusLabel = 'EXTENDIDO (+)';
    statusCls = 'border-emerald-500/50 bg-emerald-500/20 text-emerald-300';
    pistonX = 188;
  } else if (hasRet && diRetOn && !diExtOn) {
    cylState = 'RETRACTED';
    statusLabel = 'RECOGIDO (-)';
    statusCls = 'border-sky-500/50 bg-sky-500/20 text-sky-300';
    pistonX = 36;
  } else if (!hasAnySensor) {
    cylState = 'COIL_ONLY';
    if (doExtOn && !doRetOn) {
      statusLabel = 'SALIDA + ACTIVA';
      statusCls = 'border-amber-500/50 bg-amber-500/20 text-amber-300';
      pistonX = 188;
    } else if (doRetOn && !doExtOn) {
      statusLabel = 'SALIDA - ACTIVA';
      statusCls = 'border-sky-500/50 bg-sky-500/20 text-sky-300';
      pistonX = 36;
    } else {
      statusLabel = 'SIN DETECTORES';
      statusCls = 'border-slate-600 bg-slate-800 text-slate-300';
      pistonX = 36;
    }
  } else if (hasRet && !hasExt) {
    // Only retracted sensor configured: if off, piston has left home
    statusLabel = diRetOn ? 'RECOGIDO (-)' : 'FUERA DE REPOSO';
    statusCls = diRetOn
      ? 'border-sky-500/50 bg-sky-500/20 text-sky-300'
      : 'border-amber-500/50 bg-amber-500/20 text-amber-300';
    pistonX = diRetOn ? 36 : 155;
  } else if (!hasRet && hasExt) {
    statusLabel = diExtOn ? 'EXTENDIDO (+)' : 'NO EXTENDIDO';
    statusCls = diExtOn
      ? 'border-emerald-500/50 bg-emerald-500/20 text-emerald-300'
      : 'border-slate-600 bg-slate-800 text-slate-300';
    pistonX = diExtOn ? 188 : 65;
  }

  const rodWidth = 116;
  const ok = act.last_result === 'OK';
  const untested = act.last_result === 'UNTESTED';
  const isFaultCard = cylState === 'BOTH_ON' || (!untested && !ok);

  const handlePulse = async (sigId: number, label: string) => {
    setPulsingId(sigId);
    try {
      await api.doPulse(projectId, sigId, 1.2);
      showToast(`Pulso seguro (1.2s) enviado a ${label}`, 'info');
    } catch (e) {
      showToast(`Error pulsando salida: ${(e as Error).message}`, 'error');
    } finally {
      window.setTimeout(() => setPulsingId(null), 1200);
    }
  };

  const schematicQuery = act.do_extend_wire || act.do_extend_tag || act.name.split('—')[0].trim();

  return (
    <div
      className={`rounded-2xl border p-4 space-y-3 flex flex-col justify-between transition ${
        isFaultCard
          ? 'border-rose-500 bg-rose-950/20'
          : ok
            ? 'border-emerald-500/50 bg-slate-900'
            : 'border-slate-800 bg-slate-900'
      }`}
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <h3 className="text-sm sm:text-base font-extrabold text-white truncate" title={act.name}>
              {act.name}
            </h3>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {act.plc_ref && (
              <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
                {act.plc_ref}
              </span>
            )}
            <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-300">
              {isDouble ? 'EV 5/2 Biestable' : 'EV 5/2 Monoestable'}
            </span>
            <span className={`rounded border px-2 py-0.5 text-[10px] font-extrabold uppercase ${statusCls}`}>
              {statusLabel}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {hasSchematics && (
            <button
              type="button"
              onClick={() => openSchematicViewer({ query: schematicQuery })}
              className="p-2 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-amber-300"
              title="Ver en esquema eléctrico PDF"
            >
              <FileText className="h-3.5 w-3.5" />
            </button>
          )}
          <button
            type="button"
            onClick={() => onDelete(act)}
            className="p-2 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10"
            title="Eliminar actuador"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Live Magnetic Detectors Strip */}
      <div className="grid grid-cols-2 gap-2">
        <div
          className={`rounded-xl border px-2.5 py-1.5 flex items-center gap-2 min-w-0 ${
            !hasRet
              ? 'border-dashed border-slate-700 bg-slate-950/60'
              : cylState === 'BOTH_ON'
                ? 'border-rose-500 bg-rose-950/35'
                : diRetOn
                  ? 'border-sky-400 bg-sky-500/15'
                  : 'border-slate-700 bg-slate-950'
          }`}
        >
          <span
            className={`h-2.5 w-2.5 rounded-full shrink-0 ${
              !hasRet
                ? 'bg-slate-600'
                : cylState === 'BOTH_ON'
                  ? 'bg-rose-500 shadow-[0_0_8px_#f43f5e] animate-pulse'
                  : diRetOn
                    ? 'bg-sky-400 shadow-[0_0_8px_#38bdf8]'
                    : 'bg-slate-700'
            }`}
          />
          <div className="min-w-0">
            <div className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
              Recogido (-)
            </div>
            {hasRet ? (
              <div className="space-y-0.5 min-w-0">
                <div className="font-mono-ind text-[11px] font-bold text-white truncate" title={`${act.di_retracted_tag} (${act.di_retracted_address || ''}) ${act.di_retracted_desc || ''}`}>
                  {act.di_retracted_tag}
                  {act.di_retracted_address && (
                    <span className="text-sky-300 font-normal ml-1">{act.di_retracted_address}</span>
                  )}
                </div>
                {act.di_retracted_plc_ref && (
                  <span className="inline-block rounded border border-violet-500/40 bg-violet-500/15 px-1 py-0 font-mono-ind text-[9px] font-extrabold text-violet-300">
                    {act.di_retracted_plc_ref}
                  </span>
                )}
              </div>
            ) : (
              <div className="text-[11px] text-slate-500 italic">Sin detector</div>
            )}
          </div>
        </div>

        <div
          className={`rounded-xl border px-2.5 py-1.5 flex items-center gap-2 min-w-0 ${
            !hasExt
              ? 'border-dashed border-slate-700 bg-slate-950/60'
              : cylState === 'BOTH_ON'
                ? 'border-rose-500 bg-rose-950/35'
                : diExtOn
                  ? 'border-emerald-400 bg-emerald-500/15'
                  : 'border-slate-700 bg-slate-950'
          }`}
        >
          <span
            className={`h-2.5 w-2.5 rounded-full shrink-0 ${
              !hasExt
                ? 'bg-slate-600'
                : cylState === 'BOTH_ON'
                  ? 'bg-rose-500 shadow-[0_0_8px_#f43f5e] animate-pulse'
                  : diExtOn
                    ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]'
                    : 'bg-slate-700'
            }`}
          />
          <div className="min-w-0">
            <div className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
              Extendido (+)
            </div>
            {hasExt ? (
              <div className="space-y-0.5 min-w-0">
                <div className="font-mono-ind text-[11px] font-bold text-white truncate" title={`${act.di_extended_tag} (${act.di_extended_address || ''}) ${act.di_extended_desc || ''}`}>
                  {act.di_extended_tag}
                  {act.di_extended_address && (
                    <span className="text-emerald-300 font-normal ml-1">{act.di_extended_address}</span>
                  )}
                </div>
                {act.di_extended_plc_ref && (
                  <span className="inline-block rounded border border-violet-500/40 bg-violet-500/15 px-1 py-0 font-mono-ind text-[9px] font-extrabold text-violet-300">
                    {act.di_extended_plc_ref}
                  </span>
                )}
              </div>
            ) : (
              <div className="text-[11px] text-slate-500 italic">Sin detector</div>
            )}
          </div>
        </div>
      </div>

      {/* Animated SVG Pneumatic Cylinder */}
      <div className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2.5">
        <svg viewBox="0 0 360 76" className="w-full h-[68px]" aria-label={`Cilindro ${act.name}`}>
          {/* Sensor mounting markers above barrel */}
          <rect
            x="38"
            y="6"
            width="24"
            height="10"
            rx="3"
            fill={
              !hasRet
                ? '#475569'
                : cylState === 'BOTH_ON'
                  ? '#f43f5e'
                  : diRetOn
                    ? '#38bdf8'
                    : '#334155'
            }
            opacity={hasRet ? 1 : 0.4}
          />
          <rect
            x="190"
            y="6"
            width="24"
            height="10"
            rx="3"
            fill={
              !hasExt
                ? '#475569'
                : cylState === 'BOTH_ON'
                  ? '#f43f5e'
                  : diExtOn
                    ? '#34d399'
                    : '#334155'
            }
            opacity={hasExt ? 1 : 0.4}
          />

          {/* Pneumatic air lines */}
          <line x1="48" y1="58" x2="48" y2="70" stroke={doExtOn ? '#f59e0b' : '#475569'} strokeWidth="3" strokeLinecap="round" />
          <line x1="204" y1="58" x2="204" y2="70" stroke={doRetOn ? '#38bdf8' : '#475569'} strokeWidth="3" strokeLinecap="round" />
          <circle cx="48" cy="70" r="3" fill={doExtOn ? '#f59e0b' : '#64748b'} />
          <circle cx="204" cy="70" r="3" fill={doRetOn ? '#38bdf8' : '#64748b'} />

          {/* Left chamber fill */}
          <rect
            x="28"
            y="22"
            width={Math.max(4, pistonX - 28)}
            height="34"
            fill={doExtOn ? '#f59e0b' : '#38bdf8'}
            opacity={doExtOn ? 0.35 : 0.08}
            style={{ transition: 'width 320ms ease-out' }}
          />
          {/* Right chamber fill */}
          <rect
            x={pistonX + 16}
            y="22"
            width={Math.max(4, 224 - (pistonX + 16))}
            height="34"
            fill={doRetOn ? '#38bdf8' : '#64748b'}
            opacity={doRetOn ? 0.35 : 0.06}
            style={{ transition: 'x 320ms ease-out, width 320ms ease-out' }}
          />

          {/* Cylinder Barrel */}
          <rect
            x="24"
            y="20"
            width="202"
            height="38"
            rx="5"
            fill="none"
            stroke={cylState === 'BOTH_ON' ? '#f43f5e' : '#64748b'}
            strokeWidth="2.5"
          />
          {/* End caps */}
          <rect x="20" y="18" width="10" height="42" rx="2" fill="#475569" />
          <rect x="220" y="18" width="10" height="42" rx="2" fill="#475569" />

          {/* Piston Rod */}
          <rect
            x={pistonX + 14}
            y="33"
            width={rodWidth}
            height="12"
            rx="2"
            fill="#94a3b8"
            stroke="#475569"
            strokeWidth="1"
            style={{ transition: 'x 320ms ease-out, width 320ms ease-out' }}
          />
          {/* Rod Head / Clevis */}
          <rect
            x={pistonX + 14 + rodWidth - 2}
            y="27"
            width="10"
            height="24"
            rx="3"
            fill={cylState === 'EXTENDED' ? '#10b981' : '#64748b'}
            style={{ transition: 'x 320ms ease-out' }}
          />

          {/* Piston Head */}
          <rect
            x={pistonX}
            y="23"
            width="16"
            height="32"
            rx="3"
            fill={
              cylState === 'BOTH_ON'
                ? '#f43f5e'
                : cylState === 'EXTENDED'
                  ? '#10b981'
                  : cylState === 'RETRACTED'
                    ? '#0ea5e9'
                    : '#f59e0b'
            }
            style={{ transition: 'x 320ms ease-out' }}
          />
        </svg>
      </div>

      {/* Solenoid Valve (EV) Outputs with Pulse Buttons */}
      <div className={`grid gap-2 ${isDouble ? 'grid-cols-2' : 'grid-cols-1'}`}>
        <div
          className={`rounded-xl border p-2.5 flex items-center justify-between gap-2 ${
            doExtOn
              ? 'border-amber-400 bg-amber-500/20'
              : 'border-slate-700 bg-slate-950'
          }`}
        >
          <div className="flex items-center gap-2 min-w-0">
            <span
              className={`h-3 w-3 rounded-full shrink-0 ${
                doExtOn
                  ? 'bg-amber-400 shadow-[0_0_8px_#fbbf24]'
                  : 'bg-slate-700'
              }`}
            />
            <div className="min-w-0">
              <div className="text-[10px] font-extrabold uppercase text-amber-300">
                Bobina + (Avance)
              </div>
              <div
                className="font-mono-ind text-[11px] font-bold text-white truncate"
                title={`${act.do_extend_tag} (${act.do_extend_address || ''}) ${act.do_extend_desc || ''}`}
              >
                {act.do_extend_tag}
                {act.do_extend_address && (
                  <span className="text-sky-300 font-normal ml-1">{act.do_extend_address}</span>
                )}
              </div>
              {act.do_extend_plc_ref && (
                <span className="inline-block rounded border border-violet-500/40 bg-violet-500/15 px-1 py-0 font-mono-ind text-[9px] font-extrabold text-violet-300">
                  {act.do_extend_plc_ref}
                </span>
              )}
            </div>
          </div>
          <button
            type="button"
            disabled={pulsingId === act.do_extend_id}
            onClick={() => handlePulse(act.do_extend_id, act.do_extend_tag || 'DO+')}
            className="min-h-[32px] px-2 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 text-[10px] font-extrabold flex items-center gap-1 shrink-0 disabled:opacity-50"
            title="Pulso seguro de 1.2s a la bobina de avance"
          >
            <Zap className="h-3 w-3" /> Pulso +
          </button>
        </div>

        {isDouble && act.do_retract_id !== null && (
          <div
            className={`rounded-xl border p-2.5 flex items-center justify-between gap-2 ${
              doRetOn
                ? 'border-sky-400 bg-sky-500/20'
                : 'border-slate-700 bg-slate-950'
            }`}
          >
            <div className="flex items-center gap-2 min-w-0">
              <span
                className={`h-3 w-3 rounded-full shrink-0 ${
                  doRetOn
                    ? 'bg-sky-400 shadow-[0_0_8px_#38bdf8]'
                    : 'bg-slate-700'
                }`}
              />
              <div className="min-w-0">
                <div className="text-[10px] font-extrabold uppercase text-sky-300">
                  Bobina - (Retroceso)
                </div>
                <div
                  className="font-mono-ind text-[11px] font-bold text-white truncate"
                  title={`${act.do_retract_tag} (${act.do_retract_address || ''}) ${act.do_retract_desc || ''}`}
                >
                  {act.do_retract_tag}
                  {act.do_retract_address && (
                    <span className="text-sky-300 font-normal ml-1">{act.do_retract_address}</span>
                  )}
                </div>
                {act.do_retract_plc_ref && (
                  <span className="inline-block rounded border border-violet-500/40 bg-violet-500/15 px-1 py-0 font-mono-ind text-[9px] font-extrabold text-violet-300">
                    {act.do_retract_plc_ref}
                  </span>
                )}
              </div>
            </div>
            <button
              type="button"
              disabled={pulsingId === act.do_retract_id}
              onClick={() => handlePulse(act.do_retract_id!, act.do_retract_tag || 'DO-')}
              className="min-h-[32px] px-2 rounded-lg border border-sky-500/40 bg-sky-500/15 hover:bg-sky-500/25 text-sky-300 text-[10px] font-extrabold flex items-center gap-1 shrink-0 disabled:opacity-50"
              title="Pulso seguro de 1.2s a la bobina de retroceso"
            >
              <Zap className="h-3 w-3" /> Pulso -
            </button>
          </div>
        )}
      </div>

      {/* Telemetry */}
      <div className="grid grid-cols-3 gap-2 text-center font-mono-ind">
        <div className="rounded-lg bg-slate-950 border border-slate-800 p-1.5">
          <div className="text-[9px] text-slate-400 uppercase">Avance</div>
          <div className="text-xs font-bold text-white">
            {act.last_extend_ms !== null ? `${Math.round(act.last_extend_ms)} ms` : '—'}
          </div>
        </div>
        <div className="rounded-lg bg-slate-950 border border-slate-800 p-1.5">
          <div className="text-[9px] text-slate-400 uppercase">Retroceso</div>
          <div className="text-xs font-bold text-white">
            {act.last_retract_ms !== null ? `${Math.round(act.last_retract_ms)} ms` : '—'}
          </div>
        </div>
        <div className="rounded-lg bg-slate-950 border border-slate-800 p-1.5">
          <div className="text-[9px] text-slate-400 uppercase">Resultado</div>
          <div
            className={`text-[11px] font-extrabold ${
              ok ? 'text-emerald-400' : untested ? 'text-slate-400' : 'text-rose-400'
            }`}
          >
            {act.last_result}
          </div>
        </div>
      </div>

      {act.last_message && (
        <div className="text-[11px] text-slate-200 bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-1.5">
          {act.last_message}
        </div>
      )}

      <div className="flex items-center gap-2">
        <label
          className="shrink-0 flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-2.5 min-h-[42px] text-[11px] font-bold text-slate-300"
          title="Tiempo máximo de espera para avance/retroceso (0.5 – 60 s)"
        >
          <Clock className="h-3.5 w-3.5 text-amber-400 shrink-0" />
          <span className="hidden sm:inline">Timeout</span>
          <input
            type="number"
            min={0.5}
            max={60}
            step={0.5}
            value={timeoutDraft}
            onChange={(e) => setTimeoutDraft(e.target.value)}
            onBlur={commitTimeout}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.currentTarget.blur();
              }
            }}
            aria-label={`Timeout de ${act.name} en segundos`}
            className="w-14 rounded-md border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-center font-mono-ind text-xs font-extrabold text-white focus:border-amber-500 focus:outline-none"
          />
          <span className="text-slate-400 font-mono-ind">s</span>
        </label>
        <button
          type="button"
          onClick={() => onTest(act)}
          disabled={testing}
          className="flex-1 min-h-[42px] rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold text-xs uppercase tracking-wide flex items-center justify-center gap-2 disabled:opacity-50"
        >
          <Play className="h-4 w-4" />
          {testing ? 'Ejecutando ciclo...' : 'Ejecutar Ciclo Seguro'}
        </button>
      </div>
    </div>
  );
}
