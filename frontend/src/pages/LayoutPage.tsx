import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Box,
  CheckCircle2,
  Cog,
  Crosshair,
  Eye,
  EyeOff,
  FileText,
  Info,
  Layers,
  Play,
  Power,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
} from 'lucide-react';
import { api } from '../api/client';
import { ViewerCameraControls } from '../components/common/ViewerCameraControls';
import { useLiveStore, useProjectStore, useUiStore } from '../store/stores';
import { useShowSimulatorControls } from '../utils/simulatorAccess';
import type { LayoutNode } from '../types';

type KindFilter = 'all' | 'DI' | 'DO' | 'ANALOG' | 'ELEMENTS' | 'DRIVES' | 'ROBOTS';
type View = { yaw: number; pitch: number; zoom: number };
type DragState =
  | { mode: 'orbit'; startX: number; startY: number; yaw: number; pitch: number }
  | { mode: 'node'; key: string; startX: number; startY: number }
  | null;
type HitPoint = { key: string; x: number; y: number; bx: number; by: number };

const FILTERS: Array<{ id: KindFilter; label: string }> = [
  { id: 'all', label: 'Todo' },
  { id: 'DI', label: 'DI' },
  { id: 'DO', label: 'DO' },
  { id: 'ANALOG', label: 'AI / AO' },
  { id: 'ELEMENTS', label: 'Elementos' },
  { id: 'DRIVES', label: 'Accionamientos' },
  { id: 'ROBOTS', label: 'Robots' },
];

const ZONE_COLORS = ['#0ea5e9', '#14b8a6', '#a78bfa', '#f59e0b', '#f472b6', '#84cc16', '#fb7185', '#38bdf8'];
const DEFAULT_VIEW: View = { yaw: -0.65, pitch: 0.92, zoom: 0.92 };
const VIEW_PRESETS: Array<{ label: string; view: View }> = [
  { label: 'Isométrica', view: DEFAULT_VIEW },
  { label: 'Frontal', view: { yaw: 0, pitch: 0.6, zoom: 0.95 } },
  { label: 'Lateral', view: { yaw: -Math.PI / 2, pitch: 0.65, zoom: 0.9 } },
  { label: 'Cenital', view: { yaw: 0, pitch: 1.32, zoom: 0.9 } },
];

function nodeColor(node: LayoutNode, live?: boolean | null): string {
  if (node.kind === 'signal') {
    if (node.is_safety) return '#fbbf24';
    if (node.io_type === 'DI') return live ? '#34d399' : '#22d3ee';
    if (node.io_type === 'DO') return live ? '#fb923c' : '#f97316';
    if (node.io_type === 'AI') return '#a78bfa';
    return '#f472b6';
  }
  if (node.kind === 'drive') return '#34d399';
  if (node.kind === 'robot') return '#c084fc';
  switch (node.element_type) {
    case 'MOT':
      return '#38bdf8';
    case 'EV':
      return '#fb923c';
    case 'ROBOT':
      return '#c084fc';
    case 'PUERTA':
      return '#fb7185';
    case 'ZONA':
      return '#64748b';
    default:
      return '#2dd4bf';
  }
}

function nodeHeight(node: LayoutNode): number {
  if (node.kind === 'signal') return 38;
  if (node.kind === 'element') return node.element_type === 'ROBOT' ? 82 : 48;
  if (node.kind === 'drive') return 56;
  return 96;
}

function nodeLabel(node: LayoutNode): string {
  return node.tag || node.name || node.node_key;
}

function kindLabel(node: LayoutNode): string {
  if (node.kind === 'signal') return node.io_type || 'Señal';
  if (node.kind === 'element') return node.element_type || 'Elemento';
  if (node.kind === 'drive') return node.drive_category === 'servo' ? 'Servo' : 'Variador';
  return 'Robot';
}

function liveText(node: LayoutNode, live?: { bool_value?: boolean | null; eng_value?: number | null; percent?: number | null; ma_value?: number | null } | null): string {
  if (!live) return '—';
  if (node.kind === 'signal' && (node.io_type === 'DI' || node.io_type === 'DO')) {
    if (live.bool_value == null) return '—';
    return live.bool_value ? 'ON' : 'OFF';
  }
  if (node.io_type === 'AI' || node.io_type === 'AO') {
    if (live.eng_value != null) return `${live.eng_value.toFixed(2)}${live.percent != null ? ` · ${live.percent.toFixed(1)}%` : ''}`;
    if (live.ma_value != null) return `${live.ma_value.toFixed(2)} mA`;
  }
  return '—';
}

function matchesFilter(node: LayoutNode, filter: KindFilter): boolean {
  if (filter === 'all') return true;
  if (filter === 'DI') return node.kind === 'signal' && node.io_type === 'DI';
  if (filter === 'DO') return node.kind === 'signal' && node.io_type === 'DO';
  if (filter === 'ANALOG') return node.kind === 'signal' && (node.io_type === 'AI' || node.io_type === 'AO');
  if (filter === 'ELEMENTS') return node.kind === 'element';
  if (filter === 'DRIVES') return node.kind === 'drive';
  return node.kind === 'robot' || (node.kind === 'element' && node.element_type === 'ROBOT');
}

export function LayoutPage() {
  const { activeProjectId } = useProjectStore();
  const readings = useLiveStore((s) => s.readings);
  const canSimulate = useLiveStore((s) => s.canSimulate);
  const showSimulatorControls = useShowSimulatorControls();
  const {
    showToast,
    setActiveTab,
    setExpectedDiId,
    setMotionSubTab,
    openSchematicViewer,
  } = useUiStore();

  const [nodes, setNodes] = useState<LayoutNode[]>([]);
  const [pages, setPages] = useState<Array<{ doc_id: number; filename: string; page: number; title: string; section: string }>>([]);
  const [summary, setSummary] = useState<{ total: number; signals: number; elements: number; drives: number; robots: number; positioned: number } | null>(null);
  const [loading, setLoading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [hoverKey, setHoverKey] = useState<string | null>(null);
  const [filter, setFilter] = useState<KindFilter>('all');
  const [query, setQuery] = useState('');
  const [editMode, setEditMode] = useState(false);
  const [labels, setLabels] = useState(true);
  const [onlyPositioned, setOnlyPositioned] = useState(false);
  const [pageValue, setPageValue] = useState('');
  const [view, setView] = useState<View>(DEFAULT_VIEW);
  const [cameraFocus, setCameraFocus] = useState<{ x: number; y: number } | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const hitRef = useRef<HitPoint[]>([]);
  const dragRef = useRef<DragState>(null);
  const touchPointersRef = useRef(new Map<number, { x: number; y: number }>());
  const pinchRef = useRef<{ distance: number; zoom: number } | null>(null);
  const tapRef = useRef<{ x: number; y: number; time: number; onNode: boolean } | null>(null);
  const lastTapRef = useRef<{ x: number; y: number; time: number } | null>(null);
  const viewRef = useRef(view);
  viewRef.current = view;
  const cameraFocusRef = useRef(cameraFocus);
  cameraFocusRef.current = cameraFocus;
  const sizeRef = useRef(size);
  sizeRef.current = size;

  const load = useCallback(async () => {
    if (!activeProjectId) return;
    setLoading(true);
    try {
      const res = await api.getLayout(activeProjectId);
      setNodes(res.nodes);
      setPages(res.pages);
      setSummary(res.summary);
      setOnlyPositioned(res.summary.positioned > 0);
      setDirty(false);
      setSelectedKey((prev) => (prev && res.nodes.some((n) => n.node_key === prev) ? prev : null));
    } catch (e) {
      showToast(`Error cargando el layout: ${(e as Error).message}`, 'error');
    } finally {
      setLoading(false);
    }
  }, [activeProjectId, showToast]);

  useEffect(() => {
    void load();
    setSelectedKey(null);
    setFilter('all');
    setQuery('');
    setEditMode(false);
    setView(DEFAULT_VIEW);
    setCameraFocus(null);
    setPageValue('');
  }, [load]);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const update = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const visibleNodes = useMemo(() => {
    const q = query.trim().toLowerCase();
    return nodes.filter((node) => {
      if (onlyPositioned && node.source === 'auto') return false;
      if (!matchesFilter(node, filter)) return false;
      if (!q) return true;
      return [node.tag, node.name, node.description, node.zone, node.address, node.plc_ref, node.element_type, node.io_type]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
        .includes(q);
    });
  }, [nodes, filter, query, onlyPositioned]);

  const selectedNode = useMemo(
    () => (selectedKey ? nodes.find((node) => node.node_key === selectedKey) ?? null : null),
    [nodes, selectedKey],
  );

  function renderInfoFor(node: LayoutNode) {
    const live = node.signal_id != null ? readings[node.signal_id] : null;
    return (
      <div className="space-y-4">
        <div className="flex items-start gap-3">
          <div
            className="mt-1 h-3 w-3 shrink-0 rounded-full"
            style={{ background: nodeColor(node, live?.bool_value ?? null), boxShadow: `0 0 14px ${nodeColor(node, live?.bool_value ?? null)}` }}
          />
          <div className="min-w-0">
            <div className="break-all text-lg font-black text-white">{nodeLabel(node)}</div>
            <div className="text-xs text-slate-400">{node.name && node.name !== node.tag ? node.name : node.description || 'Sin descripción'}</div>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[10px] font-extrabold uppercase tracking-wide text-slate-300">
            {kindLabel(node)}
          </span>
          <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[10px] font-extrabold uppercase tracking-wide text-slate-300">
            {node.zone}
          </span>
          {node.source !== 'auto' && (
            <span className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-[10px] font-extrabold uppercase tracking-wide text-emerald-300">
              {node.source === 'schematic' ? `Esquema p.${node.page ?? '?'}` : 'Manual'}
            </span>
          )}
          {node.source === 'auto' && (
            <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[10px] font-extrabold uppercase tracking-wide text-slate-500">
              Auto
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={() => focusNode(node)}
          className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 text-[11px] font-extrabold text-sky-300 hover:bg-sky-500/20"
        >
          <Crosshair className="h-3.5 w-3.5" /> Enfocar cámara
        </button>

        <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
          {node.kind === 'signal' && (
            <>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Dirección</span><span className="font-mono-ind text-sky-300">{node.address || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Referencia PLC</span><span className="font-mono-ind text-slate-200">{node.plc_ref || '—'}</span></div>
              {node.module && <div className="flex justify-between gap-3"><span className="text-slate-500">Módulo</span><span className="font-mono-ind text-slate-200">{node.module}{node.channel ? ` / ${node.channel}` : ''}</span></div>}
              <div className="flex justify-between gap-3"><span className="text-slate-500">Tipo</span><span className="font-mono-ind text-slate-200">{node.data_type || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Estado</span><span className="font-mono-ind text-slate-200">{node.check_status || '—'}</span></div>
              <div className="flex justify-between gap-3">
                <span className="text-slate-500">Valor en vivo</span>
                <span className={`font-mono-ind font-black ${live?.bool_value ? 'text-emerald-300' : 'text-slate-200'}`}>{liveText(node, live)}</span>
              </div>
              {node.is_safety && <div className="flex items-center gap-1.5 text-amber-300"><AlertTriangle className="h-3.5 w-3.5" /> Señal Safety</div>}
            </>
          )}
          {node.kind === 'element' && (
            <>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Tipo</span><span className="text-slate-200">{node.element_type || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Grupo</span><span className="text-slate-200">{node.element_group || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Tag HMI</span><span className="text-slate-200">{node.hmi_tag || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Programa</span><span className="text-slate-200">{node.program_ref || '—'}</span></div>
            </>
          )}
          {node.kind === 'drive' && (
            <>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Categoría</span><span className="text-slate-200">{node.drive_category}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Fabricante</span><span className="text-slate-200">{node.vendor || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Modelo</span><span className="text-slate-200">{node.model || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Plc ref</span><span className="text-slate-200">{node.plc_ref || '—'}</span></div>
            </>
          )}
          {node.kind === 'robot' && (
            <>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Marca</span><span className="text-slate-200">{node.brand || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Protocolo</span><span className="text-slate-200">{node.protocol || '—'}</span></div>
              <div className="flex justify-between gap-3"><span className="text-slate-500">Dirección</span><span className="font-mono-ind text-sky-300">{node.host ? `${node.host}:${node.port}` : '—'}</span></div>
            </>
          )}
          <div className="flex justify-between gap-3 border-t border-slate-800 pt-2"><span className="text-slate-500">Posición</span><span className="font-mono-ind text-slate-400">X {Math.round(node.x)} · Y {Math.round(node.y)}</span></div>
        </div>

        <div className="flex flex-wrap gap-2">
          {node.kind === 'signal' && node.signal_id != null && (
            <>
              <button
                type="button"
                onClick={() => {
                  if (node.io_type === 'DI') setExpectedDiId(node.signal_id ?? null);
                  setActiveTab('iocheck');
                }}
                className="min-h-[38px] rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 text-xs font-bold text-sky-300 hover:bg-sky-500/20"
              >
                Abrir en I/O Check
              </button>
              {node.io_type === 'DO' && !node.is_safety && (
                <button
                  type="button"
                  onClick={async () => {
                    if (!activeProjectId || node.signal_id == null) return;
                    try {
                      await api.doPulse(activeProjectId, node.signal_id, 1);
                      showToast(`Pulso de 1 s en ${node.tag}`, 'ok');
                    } catch (e) {
                      showToast(`No se pudo forzar ${node.tag}: ${(e as Error).message}`, 'error');
                    }
                  }}
                  className="min-h-[38px] flex items-center gap-1.5 rounded-lg border border-orange-500/40 bg-orange-500/10 px-3 text-xs font-bold text-orange-300 hover:bg-orange-500/20"
                >
                  <Power className="h-3.5 w-3.5" /> Pulso 1 s
                </button>
              )}
              {node.io_type === 'DI' && canSimulate && showSimulatorControls && (
                <button
                  type="button"
                  onClick={async () => {
                    if (!activeProjectId || node.signal_id == null) return;
                    try {
                      await api.mockDI(activeProjectId, node.signal_id, { action: 'toggle' });
                      showToast(`Entrada simulada ${node.tag}`, 'ok');
                    } catch (e) {
                      showToast(`No se pudo simular ${node.tag}: ${(e as Error).message}`, 'error');
                    }
                  }}
                  className="min-h-[38px] rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 text-xs font-bold text-amber-300 hover:bg-amber-500/20"
                >
                  Simular ON/OFF
                </button>
              )}
            </>
          )}
          {node.kind === 'element' && node.element_type && ['MOT', 'EV', 'ROBOT'].includes(node.element_type) && (
            <button
              type="button"
              onClick={() => {
                setMotionSubTab(node.element_type === 'MOT' ? 'motors' : node.element_type === 'ROBOT' ? 'robots' : 'actuators');
                setActiveTab('motion');
              }}
              className="min-h-[38px] rounded-lg border border-violet-500/40 bg-violet-500/10 px-3 text-xs font-bold text-violet-300 hover:bg-violet-500/20"
            >
              Abrir en Motion
            </button>
          )}
          {node.kind === 'drive' && (
            <button
              type="button"
              onClick={() => {
                setMotionSubTab('drives');
                setActiveTab('motion');
              }}
              className="min-h-[38px] rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 text-xs font-bold text-emerald-300 hover:bg-emerald-500/20"
            >
              Abrir Accionamientos
            </button>
          )}
          {node.kind === 'robot' && (
            <button
              type="button"
              onClick={() => {
                setMotionSubTab('robots');
                setActiveTab('motion');
              }}
              className="min-h-[38px] rounded-lg border border-violet-500/40 bg-violet-500/10 px-3 text-xs font-bold text-violet-300 hover:bg-violet-500/20"
            >
              Abrir Robots
            </button>
          )}
          {node.doc_id != null && node.page != null && (
            <button
              type="button"
              onClick={() => openSchematicViewer({ docId: node.doc_id ?? undefined, page: node.page ?? 1 })}
              className="min-h-[38px] flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 text-xs font-bold text-amber-300 hover:bg-amber-500/20"
            >
              <FileText className="h-3.5 w-3.5" /> Ver esquema p.{node.page}
            </button>
          )}
        </div>
        {editMode && (
          <div className="rounded-lg border border-sky-500/20 bg-sky-500/5 p-2.5 text-[11px] text-sky-200">
            <Play className="mr-1 inline h-3 w-3" /> Arrastra el punto en el plano 3D para recolocarlo; pulsa Guardar posiciones al terminar.
          </div>
        )}
      </div>
    );
  }

  // --- Canvas render -------------------------------------------------------
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !size.w || !size.h) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(size.w * dpr);
    canvas.height = Math.round(size.h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, size.w, size.h);

    const bg = ctx.createRadialGradient(size.w * 0.5, size.h * 0.35, 20, size.w * 0.5, size.h * 0.55, Math.max(size.w, size.h) * 0.8);
    bg.addColorStop(0, '#0b1730');
    bg.addColorStop(0.55, '#050b18');
    bg.addColorStop(1, '#020617');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, size.w, size.h);

    const { yaw, pitch, zoom } = view;
    const cosY = Math.cos(yaw);
    const sinY = Math.sin(yaw);
    const sinP = Math.sin(pitch);
    const cosP = Math.cos(pitch);
    const maxVertical = 1000 * sinP + 180 * cosP;
    let scale = Math.min((size.w * 0.82) / 1000, (size.h * 0.84) / Math.max(maxVertical, 1)) * zoom;
    const cx = size.w / 2;
    const cy = size.h * 0.48;
    // El giro y el zoom se hacen sobre el centro del plano, o sobre el elemento enfocado.
    const pivotX = cameraFocus?.x ?? 500;
    const pivotY = cameraFocus?.y ?? 500;
    const project = (x: number, y: number, z: number) => {
      const dx = x - pivotX;
      const dy = y - pivotY;
      const x1 = dx * cosY - dy * sinY;
      const y1 = dx * sinY + dy * cosY;
      return {
        x: cx + x1 * scale,
        y: cy + (y1 * sinP - z * cosP) * scale,
        depth: y1 * cosP + z * sinP,
      };
    };

    // Floor + grid
    const floor = [project(0, 0, 0), project(1000, 0, 0), project(1000, 1000, 0), project(0, 1000, 0)];
    ctx.beginPath();
    ctx.moveTo(floor[0].x, floor[0].y);
    floor.slice(1).forEach((p) => ctx.lineTo(p.x, p.y));
    ctx.closePath();
    ctx.fillStyle = 'rgba(15,23,42,0.82)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(56,189,248,0.35)';
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.lineWidth = 1;
    for (let i = 0; i <= 1000; i += 100) {
      const a = project(i, 0, 0);
      const b = project(i, 1000, 0);
      const c = project(0, i, 0);
      const d = project(1000, i, 0);
      ctx.strokeStyle = i % 500 === 0 ? 'rgba(56,189,248,0.20)' : 'rgba(148,163,184,0.10)';
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(c.x, c.y); ctx.lineTo(d.x, d.y); ctx.stroke();
    }

    // Zone pads
    const zoneMap = new Map<string, { minX: number; minY: number; maxX: number; maxY: number; count: number }>();
    for (const node of visibleNodes) {
      const z = zoneMap.get(node.zone) ?? { minX: node.x, minY: node.y, maxX: node.x, maxY: node.y, count: 0 };
      z.minX = Math.min(z.minX, node.x); z.minY = Math.min(z.minY, node.y);
      z.maxX = Math.max(z.maxX, node.x); z.maxY = Math.max(z.maxY, node.y); z.count += 1;
      zoneMap.set(node.zone, z);
    }
    const zoneEntries = Array.from(zoneMap.entries()).filter(([, z]) => z.count >= 2);
    zoneEntries.forEach(([name, z], idx) => {
      const color = ZONE_COLORS[idx % ZONE_COLORS.length];
      const pts = [
        project(Math.max(0, z.minX - 24), Math.max(0, z.minY - 24), 0),
        project(Math.min(1000, z.maxX + 24), Math.max(0, z.minY - 24), 0),
        project(Math.min(1000, z.maxX + 24), Math.min(1000, z.maxY + 24), 0),
        project(Math.max(0, z.minX - 24), Math.min(1000, z.maxY + 24), 0),
      ];
      ctx.beginPath();
      ctx.moveTo(pts[0].x, pts[0].y);
      pts.slice(1).forEach((p) => ctx.lineTo(p.x, p.y));
      ctx.closePath();
      ctx.fillStyle = `${color}12`;
      ctx.fill();
      ctx.strokeStyle = `${color}55`;
      ctx.lineWidth = 1;
      ctx.stroke();
      if (labels && zoneEntries.length <= 12) {
        const center = project((z.minX + z.maxX) / 2, (z.minY + z.maxY) / 2, 0);
        ctx.font = '700 10px Inter, system-ui, sans-serif';
        ctx.fillStyle = `${color}bb`;
        ctx.textAlign = 'center';
        ctx.fillText(name.toUpperCase(), center.x, center.y + 4);
      }
    });

    // Nodes sorted far-to-near.
    const items = visibleNodes.map((node) => {
      const live = node.signal_id != null ? readings[node.signal_id] : null;
      const h = nodeHeight(node);
      const base = project(node.x, node.y, 0);
      const top = project(node.x, node.y, h);
      return { node, base, top, depth: base.depth, color: nodeColor(node, live?.bool_value ?? null), live };
    }).sort((a, b) => a.depth - b.depth);

    const hits: HitPoint[] = [];
    const labelRects: Array<{ left: number; top: number; right: number; bottom: number }> = [];
    for (const item of items) {
      const { node, base, top, color } = item;
      const selected = selectedKey === node.node_key;
      const hovered = hoverKey === node.node_key;
      const live = item.live?.bool_value ?? null;
      const safety = node.kind === 'signal' && !!node.is_safety;
      const nok = node.check_status === 'NOK';
      const isSignal = node.kind === 'signal';
      const half = isSignal ? 0 : node.kind === 'robot' ? 25 : node.kind === 'drive' ? 17 : 14;

      // Base pad
      ctx.beginPath();
      for (let i = 0; i < 16; i += 1) {
        const ang = (Math.PI * 2 * i) / 16;
        const px = node.x + Math.cos(ang) * (isSignal ? 13 : half * 1.35);
        const py = node.y + Math.sin(ang) * (isSignal ? 13 : half * 1.35);
        const p = project(px, py, 0);
        if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
      }
      ctx.closePath();
      ctx.fillStyle = `${color}20`;
      ctx.fill();
      ctx.strokeStyle = selected || hovered ? '#f8fafc' : `${color}70`;
      ctx.lineWidth = selected ? 1.6 : 0.8;
      ctx.stroke();

      if (isSignal) {
        // vertical pin + top orb
        ctx.beginPath();
        ctx.moveTo(base.x, base.y);
        ctx.lineTo(top.x, top.y);
        ctx.strokeStyle = `${color}aa`;
        ctx.lineWidth = selected ? 2.4 : 1.5;
        ctx.shadowBlur = live || selected ? 14 : 0;
        ctx.shadowColor = color;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(top.x, top.y, selected ? 7.5 : 5.5, 0, Math.PI * 2);
        ctx.fillStyle = live ? '#f8fafc' : color;
        ctx.fill();
        ctx.strokeStyle = selected ? '#f8fafc' : `${color}ee`;
        ctx.lineWidth = selected ? 2.5 : 1.5;
        ctx.stroke();
        ctx.shadowBlur = 0;
      } else {
        // 3D prism for physical elements.
        const ground = [
          project(node.x - half, node.y - half, 0),
          project(node.x + half, node.y - half, 0),
          project(node.x + half, node.y + half, 0),
          project(node.x - half, node.y + half, 0),
        ];
        const roof = [
          project(node.x - half, node.y - half, nodeHeight(node)),
          project(node.x + half, node.y - half, nodeHeight(node)),
          project(node.x + half, node.y + half, nodeHeight(node)),
          project(node.x - half, node.y + half, nodeHeight(node)),
        ];
        for (let i = 0; i < 4; i += 1) {
          const j = (i + 1) % 4;
          ctx.beginPath();
          ctx.moveTo(ground[i].x, ground[i].y);
          ctx.lineTo(ground[j].x, ground[j].y);
          ctx.lineTo(roof[j].x, roof[j].y);
          ctx.lineTo(roof[i].x, roof[i].y);
          ctx.closePath();
          ctx.fillStyle = `${color}${i % 2 === 0 ? '38' : '1e'}`;
          ctx.fill();
          ctx.strokeStyle = `${color}99`;
          ctx.lineWidth = 0.8;
          ctx.stroke();
        }
        ctx.beginPath();
        ctx.moveTo(roof[0].x, roof[0].y);
        roof.slice(1).forEach((p) => ctx.lineTo(p.x, p.y));
        ctx.closePath();
        ctx.fillStyle = `${color}cc`;
        ctx.fill();
        ctx.strokeStyle = selected ? '#f8fafc' : `${color}ee`;
        ctx.lineWidth = selected ? 2 : 1;
        ctx.stroke();
        if (selected || hovered) {
          ctx.beginPath();
          ctx.arc(top.x, top.y, 6, 0, Math.PI * 2);
          ctx.fillStyle = '#f8fafc';
          ctx.fill();
        }
      }

      if (selected) {
        ctx.beginPath();
        ctx.arc(top.x, top.y, 13, 0, Math.PI * 2);
        ctx.strokeStyle = 'rgba(248,250,252,0.55)';
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }
      if (nok) {
        ctx.beginPath();
        ctx.arc(top.x, top.y, 9, 0, Math.PI * 2);
        ctx.strokeStyle = '#fb7185';
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }

      const labelVisible = labels && (visibleNodes.length <= 80 || selected || hovered);
      if (labelVisible) {
        const text = nodeLabel(node);
        ctx.font = '700 11px Inter, system-ui, sans-serif';
        const width = ctx.measureText(text).width;
        const baseLx = top.x + 11;
        const baseLy = top.y - 12;
        const candidates: Array<[number, number]> = [
          [baseLx, baseLy],
          [baseLx, baseLy + 24],
          [baseLx, baseLy - 24],
          [baseLx, baseLy + 48],
          [baseLx, baseLy - 48],
        ];
        let lx = baseLx;
        let ly = baseLy;
        let placed = false;
        for (const [cx, cy] of candidates) {
          const candidate = { left: cx - 2, top: cy - 14, right: cx + width + 14, bottom: cy + 8 };
          if (!labelRects.some((r) => candidate.left < r.right && candidate.right > r.left && candidate.top < r.bottom && candidate.bottom > r.top)) {
            lx = cx;
            ly = cy;
            labelRects.push(candidate);
            placed = true;
            break;
          }
        }
        if (!placed) {
          labelRects.push({ left: lx - 2, top: ly - 14, right: lx + width + 14, bottom: ly + 8 });
        }
        ctx.fillStyle = 'rgba(2,6,23,0.88)';
        ctx.strokeStyle = selected ? 'rgba(248,250,252,0.55)' : `${color}66`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(lx, ly - 12, width + 12, 18, 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = safety ? '#fbbf24' : selected || hovered ? '#f8fafc' : '#e2e8f0';
        ctx.textAlign = 'left';
        ctx.fillText(text, lx + 6, ly + 1);
        if (isSignal && (node.io_type === 'DI' || node.io_type === 'DO')) {
          ctx.fillStyle = live ? '#34d399' : '#64748b';
          ctx.beginPath();
          ctx.arc(lx + width + 18, ly - 3, 3.5, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      hits.push({ key: node.node_key, x: top.x, y: top.y, bx: base.x, by: base.y });
    }
    hitRef.current = hits;

    if (visibleNodes.length === 0) {
      ctx.fillStyle = 'rgba(148,163,184,0.85)';
      ctx.font = '700 13px Inter, system-ui, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Sin elementos para los filtros actuales', size.w / 2, size.h / 2);
    }
  }, [visibleNodes, selectedKey, hoverKey, labels, readings, size, view, cameraFocus]);

  const pointerPos = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  };

  const findHit = (x: number, y: number): HitPoint | null => {
    let best: HitPoint | null = null;
    let bestDist = 16;
    for (const hit of hitRef.current) {
      const d = Math.min(Math.hypot(hit.x - x, hit.y - y), Math.hypot(hit.bx - x, hit.by - y));
      if (d < bestDist) {
        bestDist = d;
        best = hit;
      }
    }
    return best;
  };

  const groundFromScreen = (sx: number, sy: number): { x: number; y: number } => {
    const { w, h } = sizeRef.current;
    const { yaw, pitch, zoom } = viewRef.current;
    const sinP = Math.sin(pitch);
    const cosP = Math.cos(pitch);
    const cosY = Math.cos(yaw);
    const sinY = Math.sin(yaw);
    const maxVertical = 1000 * sinP + 180 * cosP;
    const scale = Math.min((w * 0.82) / 1000, (h * 0.84) / Math.max(maxVertical, 1)) * zoom;
    const x1 = (sx - w / 2) / scale;
    const y1 = (sy - h * 0.48) / (scale * sinP);
    const focus = cameraFocusRef.current;
    return {
      x: Math.max(0, Math.min(1000, x1 * cosY + y1 * sinY + (focus?.x ?? 500))),
      y: Math.max(0, Math.min(1000, -x1 * sinY + y1 * cosY + (focus?.y ?? 500))),
    };
  };

  const handlePointerDown = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const pos = pointerPos(event);
    const isMouse = event.pointerType === 'mouse';

    // Ratón: botón derecho/central gira la vista; el izquierdo selecciona o mueve nodos.
    if (isMouse) {
      if (event.button === 1 || event.button === 2) {
        dragRef.current = { mode: 'orbit', startX: pos.x, startY: pos.y, yaw: view.yaw, pitch: view.pitch };
        event.currentTarget.setPointerCapture(event.pointerId);
        return;
      }
      if (event.button !== 0) return;
      const hit = findHit(pos.x, pos.y);
      if (hit) {
        setSelectedKey(hit.key);
        if (editMode) {
          dragRef.current = { mode: 'node', key: hit.key, startX: pos.x, startY: pos.y };
          event.currentTarget.setPointerCapture(event.pointerId);
        }
      } else {
        setSelectedKey(null);
      }
      return;
    }

    // Táctil/lápiz: pinza para zoom, tocar selecciona; arrastrar el fondo gira; en edición se arrastra el nodo.
    if (event.pointerType === 'touch') {
      touchPointersRef.current.set(event.pointerId, pos);
      if (touchPointersRef.current.size === 2) {
        const [a, b] = Array.from(touchPointersRef.current.values());
        pinchRef.current = { distance: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)), zoom: view.zoom };
        dragRef.current = null;
        tapRef.current = null;
        event.currentTarget.setPointerCapture(event.pointerId);
        return;
      }
    }
    const hit = findHit(pos.x, pos.y);
    if (event.pointerType === 'touch') {
      tapRef.current = { x: pos.x, y: pos.y, time: performance.now(), onNode: Boolean(hit) };
    }
    if (hit) {
      setSelectedKey(hit.key);
      if (editMode) {
        dragRef.current = { mode: 'node', key: hit.key, startX: pos.x, startY: pos.y };
        event.currentTarget.setPointerCapture(event.pointerId);
      }
      return;
    }
    dragRef.current = { mode: 'orbit', startX: pos.x, startY: pos.y, yaw: view.yaw, pitch: view.pitch };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const handlePointerMove = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const pos = pointerPos(event);
    if (event.pointerType === 'touch' && touchPointersRef.current.has(event.pointerId)) {
      touchPointersRef.current.set(event.pointerId, pos);
    }
    if (pinchRef.current && touchPointersRef.current.size >= 2) {
      const [a, b] = Array.from(touchPointersRef.current.values());
      const distance = Math.hypot(a.x - b.x, a.y - b.y);
      setView((prev) => ({ ...prev, zoom: Math.max(0.45, Math.min(3, pinchRef.current!.zoom * (distance / pinchRef.current!.distance))) }));
      return;
    }
    const tap = tapRef.current;
    if (tap && Math.hypot(pos.x - tap.x, pos.y - tap.y) > 8) tapRef.current = null;
    const drag = dragRef.current;
    if (drag?.mode === 'node') {
      const ground = groundFromScreen(pos.x, pos.y);
      setNodes((prev) => prev.map((node) => (node.node_key === drag.key ? { ...node, x: ground.x, y: ground.y, source: 'manual' } : node)));
      setDirty(true);
      return;
    }
    if (drag?.mode === 'orbit') {
      const dx = pos.x - drag.startX;
      const dy = pos.y - drag.startY;
      setView((prev) => ({
        ...prev,
        yaw: drag.yaw + dx * 0.006,
        pitch: Math.max(0.35, Math.min(1.32, drag.pitch - dy * 0.004)),
      }));
      return;
    }
    const hit = findHit(pos.x, pos.y);
    if (hit?.key !== hoverKey) setHoverKey(hit?.key ?? null);
  };

  const handlePointerUp = (event: React.PointerEvent<HTMLCanvasElement>) => {
    if (event.pointerType === 'touch') {
      touchPointersRef.current.delete(event.pointerId);
      if (touchPointersRef.current.size < 2) pinchRef.current = null;
      const tap = tapRef.current;
      if (tap) {
        const pos = pointerPos(event);
        const now = performance.now();
        if (!tap.onNode && Math.hypot(pos.x - tap.x, pos.y - tap.y) <= 8) {
          const lastTap = lastTapRef.current;
          if (lastTap && now - lastTap.time < 350 && Math.hypot(pos.x - lastTap.x, pos.y - lastTap.y) < 30) {
            resetCamera();
            lastTapRef.current = null;
          } else {
            lastTapRef.current = { x: pos.x, y: pos.y, time: now };
          }
        }
        tapRef.current = null;
      }
    }
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    dragRef.current = null;
  };

  const handleImportLayout = async () => {
    if (!activeProjectId) return;
    setImporting(true);
    try {
      let payload: { doc_id?: number | null; pages?: number[] | null } = {};
      if (pageValue) {
        const [docId, page] = pageValue.split(':').map(Number);
        payload = { doc_id: docId, pages: [page] };
      }
      const res = await api.importLayoutPdf(activeProjectId, payload);
      await load();
      showToast(res.message, res.matched > 0 ? 'ok' : 'warn');
    } catch (e) {
      showToast(`Error importando layout: ${(e as Error).message}`, 'error');
    } finally {
      setImporting(false);
    }
  };

  const handleSave = async () => {
    if (!activeProjectId) return;
    setSaving(true);
    try {
      const res = await api.saveLayoutPositions(
        activeProjectId,
        nodes.map((node) => ({ node_key: node.node_key, x: node.x, y: node.y, z: node.z })),
      );
      await load();
      showToast(`${res.saved} posiciones guardadas`, 'ok');
    } catch (e) {
      showToast(`Error guardando posiciones: ${(e as Error).message}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    if (!activeProjectId) return;
    if (!window.confirm('¿Reiniciar el layout y volver a la distribución automática?')) return;
    try {
      await api.resetLayoutPositions(activeProjectId);
      await load();
      showToast('Layout reiniciado a distribución automática', 'info');
    } catch (e) {
      showToast(`Error reiniciando layout: ${(e as Error).message}`, 'error');
    }
  };

  const focusNode = (node: LayoutNode) => {
    setCameraFocus({ x: node.x, y: node.y });
    setView((prev) => ({ ...prev, zoom: Math.max(prev.zoom, 1.25) }));
  };

  const resetCamera = () => {
    setCameraFocus(null);
    setView(DEFAULT_VIEW);
  };

  if (!activeProjectId) {
    return (
      <div className="mx-auto max-w-3xl p-8 text-center text-sm text-slate-400">
        Selecciona un proyecto para ver su layout 3D.
      </div>
    );
  }

  return (
    <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 py-4 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold tracking-tight text-white">
            <Box className="h-6 w-6 text-sky-400" /> Layout 3D
          </h1>
          <p className="text-sm text-slate-400">
            Elementos del proyecto sobre el plano de la instalación. Clic para interactuar, arrastra el fondo para girar y usa la rueda para acercar.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleImportLayout}
            disabled={importing || pages.length === 0}
            title={pages.length === 0 ? 'Sube un esquema PDF con hojas LAYOUT INSTALACION' : 'Leer nomenclaturas de las hojas de layout del esquema'}
            className="min-h-[42px] rounded-xl border border-amber-500/40 bg-amber-500/10 px-3 text-xs font-bold text-amber-300 hover:bg-amber-500/20 disabled:opacity-40 flex items-center gap-1.5"
          >
            <FileText className="h-4 w-4" /> {importing ? 'Detectando...' : 'Detectar desde esquema'}
          </button>
          <button
            type="button"
            onClick={() => void load()}
            className="min-h-[42px] rounded-xl border border-slate-700 bg-slate-900 px-3 text-xs font-bold text-slate-200 hover:bg-slate-800 flex items-center gap-1.5"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Refrescar
          </button>
          <button
            type="button"
            disabled={!dirty || saving}
            onClick={() => void handleSave()}
            className="min-h-[42px] rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3 text-xs font-bold text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-40 flex items-center gap-1.5"
          >
            <Save className="h-4 w-4" /> {saving ? 'Guardando...' : 'Guardar posiciones'}
          </button>
          <button
            type="button"
            onClick={() => void handleReset()}
            className="min-h-[42px] rounded-xl border border-slate-700 bg-slate-900 px-3 text-xs font-bold text-slate-300 hover:bg-slate-800 flex items-center gap-1.5"
          >
            <RotateCcw className="h-4 w-4" /> Reiniciar layout
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-800 bg-slate-900 p-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setFilter(item.id)}
              className={`min-h-[32px] rounded-lg px-2.5 text-[11px] font-bold transition ${
                filter === item.id ? 'bg-sky-500 text-slate-950' : 'border border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="relative min-w-[200px] flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar tag, descripción, zona, dirección..."
            className="w-full min-h-[36px] rounded-lg border border-slate-700 bg-slate-950 pl-9 pr-3 text-xs text-white focus:border-sky-400 focus:outline-none"
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-[11px] font-bold text-slate-300">
            <span className="text-slate-500">Hoja</span>
            <select
              value={pageValue}
              onChange={(e) => setPageValue(e.target.value)}
              disabled={pages.length === 0}
              className="min-h-[36px] max-w-[290px] rounded-lg border border-slate-700 bg-slate-950 px-2 text-[11px] text-slate-200 disabled:opacity-40"
            >
              <option value="">Todas las hojas de layout</option>
              {pages.map((p) => (
                <option key={`${p.doc_id}:${p.page}`} value={`${p.doc_id}:${p.page}`}>
                  p.{p.page} · {p.title}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={() => setEditMode((v) => !v)}
            className={`min-h-[36px] flex items-center gap-1.5 rounded-lg border px-3 text-[11px] font-bold ${
              editMode ? 'border-sky-400 bg-sky-500/20 text-sky-300' : 'border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800'
            }`}
          >
            <Crosshair className="h-3.5 w-3.5" /> Editar posiciones
          </button>
          <button
            type="button"
            onClick={() => setLabels((v) => !v)}
            className="min-h-[36px] flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 text-[11px] font-bold text-slate-300 hover:bg-slate-800"
          >
            {labels ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />} Etiquetas
          </button>
          <button
            type="button"
            onClick={() => setOnlyPositioned((v) => !v)}
            className={`min-h-[36px] flex items-center gap-1.5 rounded-lg border px-3 text-[11px] font-bold ${
              onlyPositioned ? 'border-emerald-400 bg-emerald-500/15 text-emerald-300' : 'border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800'
            }`}
          >
            <Crosshair className="h-3.5 w-3.5" /> Solo posicionados
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-2">
        <div className="relative h-[560px] min-h-[420px] overflow-hidden rounded-2xl border border-slate-800 bg-slate-950">
          <div ref={wrapRef} className="absolute inset-0">
            <canvas
              ref={canvasRef}
              className="h-full w-full touch-none select-none"
              style={{ cursor: editMode ? 'crosshair' : hoverKey ? 'pointer' : 'default' }}
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
              onContextMenu={(event) => event.preventDefault()}
              onDoubleClick={(event) => {
                const rect = event.currentTarget.getBoundingClientRect();
                const x = event.clientX - rect.left;
                const y = event.clientY - rect.top;
                if (!findHit(x, y)) resetCamera();
              }}
              onPointerLeave={() => { if (!dragRef.current) setHoverKey(null); }}
              onWheel={(e) => {
                e.preventDefault();
                const factor = e.deltaY > 0 ? 0.9 : 1.1;
                setView((prev) => ({ ...prev, zoom: Math.max(0.45, Math.min(3, prev.zoom * factor)) }));
              }}
            />
          </div>
          <div className="pointer-events-none absolute left-3 top-3 flex flex-wrap items-center gap-2">
            <span className="rounded-lg border border-slate-700/80 bg-slate-950/80 px-2.5 py-1.5 text-[10px] font-bold text-slate-300 backdrop-blur">
              {visibleNodes.length} visibles · {summary?.positioned ?? 0} posicionados
            </span>
            {editMode && (
              <span className="rounded-lg border border-sky-400/40 bg-sky-500/15 px-2.5 py-1.5 text-[10px] font-bold text-sky-300 backdrop-blur">
                Modo edición: arrastra los puntos
              </span>
            )}
            {dirty && (
              <span className="rounded-lg border border-amber-400/40 bg-amber-500/15 px-2.5 py-1.5 text-[10px] font-bold text-amber-300 backdrop-blur">
                Cambios sin guardar
              </span>
            )}
          </div>
          <div className="pointer-events-none absolute bottom-3 left-3 flex flex-wrap gap-2 text-[10px] font-bold text-slate-400">
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-cyan-400" /> DI</span>
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-orange-400" /> DO</span>
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-violet-400" /> AI/AO</span>
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-amber-400" /> Safety</span>
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-emerald-400" /> Accionamiento</span>
          </div>
          {loading && (
            <div className="absolute inset-0 flex items-center justify-center bg-slate-950/40 text-xs font-bold text-slate-300 backdrop-blur-sm">
              Cargando layout...
            </div>
          )}
        </div>
        <div className="flex justify-end">
          <ViewerCameraControls
            className="w-full sm:w-auto"
            onZoomIn={() => setView((v) => ({ ...v, zoom: Math.min(3, v.zoom * 1.15) }))}
            onZoomOut={() => setView((v) => ({ ...v, zoom: Math.max(0.45, v.zoom / 1.15) }))}
            onRotateLeft={() => setView((v) => ({ ...v, yaw: v.yaw - 0.25 }))}
            onRotateRight={() => setView((v) => ({ ...v, yaw: v.yaw + 0.25 }))}
            onReset={resetCamera}
            presets={VIEW_PRESETS.map((preset) => ({
              label: preset.label,
              active:
                Math.abs(view.yaw - preset.view.yaw) < 0.01 &&
                Math.abs(view.pitch - preset.view.pitch) < 0.01 &&
                Math.abs(view.zoom - preset.view.zoom) < 0.01,
              onClick: () => {
                setCameraFocus(null);
                setView(preset.view);
              },
            }))}
          />
        </div>
        </div>

        <aside className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
          {selectedNode ? (
            renderInfoFor(selectedNode)
          ) : (
            <div className="space-y-4">
              <div className="flex items-start gap-3">
                <div className="rounded-xl border border-sky-500/30 bg-sky-500/10 p-2.5 text-sky-300"><Layers className="h-5 w-5" /></div>
                <div>
                  <h2 className="text-sm font-extrabold text-white">Selecciona un elemento</h2>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    Pulsa una señal, motor, robot o accionamiento del plano para ver su estado y lanzar pruebas sin salir del layout.
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3"><div className="text-lg font-black text-cyan-300">{summary?.signals ?? 0}</div><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Señales</div></div>
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3"><div className="text-lg font-black text-teal-300">{summary?.elements ?? 0}</div><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Elementos</div></div>
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3"><div className="text-lg font-black text-emerald-300">{summary?.drives ?? 0}</div><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Accionamientos</div></div>
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-3"><div className="text-lg font-black text-violet-300">{summary?.robots ?? 0}</div><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Robots</div></div>
              </div>
              <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-[11px] leading-relaxed text-amber-100/80">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-amber-200"><Info className="h-3.5 w-3.5" /> Desde el esquema</div>
                Pulsa <b>Detectar desde esquema</b> para leer las nomenclaturas de las hojas de layout del PDF y colocar automáticamente los elementos. Después puedes arrastrar cada punto con <b>Editar posiciones</b>.
              </div>
              <div className="text-[11px] text-slate-500">
                <div className="flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Clic izquierdo: seleccionar</div>
                <div className="mt-1 flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Botón derecho + arrastrar: girar cámara</div>
                <div className="mt-1 flex items-center gap-1.5"><Search className="h-3.5 w-3.5 text-sky-400" /> Rueda o botones: zoom</div>
                <div className="mt-1 flex items-center gap-1.5"><Cog className="h-3.5 w-3.5 text-violet-400" /> Clic en un punto: interactuar</div>
              </div>
            </div>
          )}
        </aside>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-1 text-[11px] text-slate-500">
        <span><b className="text-slate-400">Layout:</b> la detección usa las hojas LAYOUT INSTALACION del esquema PDF y empareja nomenclaturas con señales, motores, variadores y robots del proyecto.</span>
        <span><b className="text-slate-400">Edición:</b> las posiciones manuales se guardan en el proyecto.</span>
      </div>
    </div>
  );
}
