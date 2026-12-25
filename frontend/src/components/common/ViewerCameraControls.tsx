import { Crosshair, RotateCcw, RotateCw, ZoomIn, ZoomOut } from 'lucide-react';

export function ViewerCameraControls({
  onZoomIn,
  onZoomOut,
  onRotateLeft,
  onRotateRight,
  onReset,
  presets,
  className = '',
}: {
  onZoomIn: () => void;
  onZoomOut: () => void;
  onRotateLeft: () => void;
  onRotateRight: () => void;
  onReset: () => void;
  presets?: Array<{ label: string; active?: boolean; onClick: () => void }>;
  className?: string;
}) {
  const buttonClass =
    'inline-flex min-h-[32px] items-center gap-1.5 rounded-lg px-2.5 text-[10px] font-bold text-slate-300 hover:bg-slate-800 hover:text-white';
  return (
    <div
      className={`flex flex-wrap items-center gap-0.5 rounded-xl border border-slate-700/80 bg-slate-900/80 p-1 ${className}`}
    >
      <span className="px-2 text-[9px] font-extrabold uppercase tracking-widest text-slate-500">Cámara</span>
      <button type="button" onClick={onZoomIn} title="Acercar cámara" aria-label="Acercar cámara" className={buttonClass}>
        <ZoomIn className="h-3.5 w-3.5 text-sky-400" />
        <span>Acercar</span>
      </button>
      <button type="button" onClick={onZoomOut} title="Alejar cámara" aria-label="Alejar cámara" className={buttonClass}>
        <ZoomOut className="h-3.5 w-3.5 text-sky-400" />
        <span>Alejar</span>
      </button>
      <button type="button" onClick={onRotateLeft} title="Girar la vista a la izquierda" aria-label="Girar vista a la izquierda" className={buttonClass}>
        <RotateCcw className="h-3.5 w-3.5 text-amber-400" />
        <span>Girar izq.</span>
      </button>
      <button type="button" onClick={onRotateRight} title="Girar la vista a la derecha" aria-label="Girar vista a la derecha" className={buttonClass}>
        <RotateCw className="h-3.5 w-3.5 text-amber-400" />
        <span>Girar der.</span>
      </button>
      <button type="button" onClick={onReset} title="Volver a la vista inicial" aria-label="Centrar vista 3D" className={buttonClass}>
        <Crosshair className="h-3.5 w-3.5 text-emerald-400" />
        <span>Centrar</span>
      </button>
      <span className="hidden px-1 text-[9px] leading-snug text-slate-500 lg:inline">
        Botón derecho + arrastrar: girar · rueda: zoom
      </span>
      {presets && presets.length > 0 && (
        <div className="flex w-full flex-wrap items-center gap-1 border-t border-slate-800/80 px-1 pt-1">
          <span className="text-[9px] font-extrabold uppercase tracking-widest text-slate-500">Vistas</span>
          {presets.map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={preset.onClick}
              className={`min-h-[27px] rounded-lg px-2.5 text-[10px] font-bold ${
                preset.active ? 'bg-sky-500/20 text-sky-300' : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`}
            >
              {preset.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
