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
