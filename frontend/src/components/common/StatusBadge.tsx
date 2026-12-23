import type { CheckStatus } from '../../types';

const STATUS_STYLE: Record<CheckStatus, string> = {
  OK: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/50',
  NOK: 'bg-rose-500/20 text-rose-300 border-rose-500/50',
  CROSSED: 'bg-amber-500/20 text-amber-300 border-amber-500/50',
  PENDING: 'bg-slate-800 text-slate-300 border-slate-600',
};

const STATUS_LABEL: Record<CheckStatus, string> = {
  OK: 'OK',
  NOK: 'NOK',
  CROSSED: 'CRUCE',
  PENDING: 'PEND.',
};

export function StatusBadge({ status }: { status: CheckStatus }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-md border text-xs font-bold tracking-wide uppercase ${STATUS_STYLE[status]}`}
    >
      {STATUS_LABEL[status]}
    </span>
  );
}

export function IOTypeBadge({ type }: { type: string }) {
  const cls =
    type === 'DI'
      ? 'bg-sky-500/20 text-sky-300 border-sky-500/40'
      : type === 'DO'
        ? 'bg-orange-500/20 text-orange-300 border-orange-500/40'
        : type === 'AI'
          ? 'bg-violet-500/20 text-violet-300 border-violet-500/40'
          : 'bg-fuchsia-500/20 text-fuchsia-300 border-fuchsia-500/40';
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded border text-xs font-bold font-mono-ind ${cls}`}>
      {type}
    </span>
  );
}

export function NormalStateBadge({ state }: { state?: string }) {
  const isNc = (state || '').toUpperCase() === 'NC';
  if (isNc) {
    return (
      <span
        title="Normalmente Cerrado (NC) — reposo = 1"
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-rose-500/70 bg-rose-500/20 text-rose-200 text-[10px] font-extrabold font-mono-ind uppercase tracking-wide"
      >
        <svg viewBox="0 0 20 12" className="h-3 w-4 shrink-0" aria-hidden="true">
          <line x1="0" y1="6" x2="6" y2="6" stroke="currentColor" strokeWidth="1.8" />
          <line x1="6" y1="1.5" x2="6" y2="10.5" stroke="currentColor" strokeWidth="1.8" />
          <line x1="14" y1="1.5" x2="14" y2="10.5" stroke="currentColor" strokeWidth="1.8" />
          <line x1="14" y1="6" x2="20" y2="6" stroke="currentColor" strokeWidth="1.8" />
          <line x1="4" y1="11" x2="16" y2="1" stroke="currentColor" strokeWidth="1.8" />
        </svg>
        NC
      </span>
    );
  }
  return (
    <span
      title="Normalmente Abierto (NO) — reposo = 0"
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-sky-500/60 bg-sky-500/15 text-sky-200 text-[10px] font-extrabold font-mono-ind uppercase tracking-wide"
    >
      <svg viewBox="0 0 20 12" className="h-3 w-4 shrink-0" aria-hidden="true">
        <line x1="0" y1="6" x2="6" y2="6" stroke="currentColor" strokeWidth="1.8" />
        <line x1="6" y1="1.5" x2="6" y2="10.5" stroke="currentColor" strokeWidth="1.8" />
        <line x1="14" y1="1.5" x2="14" y2="10.5" stroke="currentColor" strokeWidth="1.8" />
        <line x1="14" y1="6" x2="20" y2="6" stroke="currentColor" strokeWidth="1.8" />
      </svg>
      NO
    </span>
  );
}

export function SafetyBadge({ ioType }: { ioType: string }) {
  const label = ioType === 'DO' ? 'F-DO' : ioType === 'DI' ? 'F-DI' : 'SAFETY';
  return (
    <span
      title="Señal de Seguridad (Safety) — F-DO bloqueado frente a forzado accidental"
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-amber-400 bg-amber-400/20 text-amber-200 text-[10px] font-black font-mono-ind uppercase tracking-wide"
    >
      <svg viewBox="0 0 16 16" className="h-3 w-3 shrink-0" fill="none" aria-hidden="true">
        <path
          d="M8 1.5L13 3.5V7.5C13 10.8 10.9 13.4 8 14.5C5.1 13.4 3 10.8 3 7.5V3.5L8 1.5Z"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinejoin="round"
        />
      </svg>
      {label}
    </span>
  );
}

export function BusBadge({
  busType,
  node,
}: {
  busType?: string;
  node?: string;
}) {
  if (busType === 'ASI') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-yellow-400/50 bg-yellow-400/15 text-yellow-200 text-[10px] font-extrabold font-mono-ind uppercase">
        ASi{node ? ` ${node}` : ''}
      </span>
    );
  }
  if (busType === 'IOLINK') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-cyan-400/50 bg-cyan-400/15 text-cyan-200 text-[10px] font-extrabold font-mono-ind uppercase">
        IO-Link{node ? ` ${node}` : ''}
      </span>
    );
  }
  if (busType === 'CONVEYLINX') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-fuchsia-400/50 bg-fuchsia-400/15 text-fuchsia-200 text-[10px] font-extrabold font-mono-ind uppercase">
        ConveyLinx{node ? ` ${node}` : ''}
      </span>
    );
  }
  return null;
}
