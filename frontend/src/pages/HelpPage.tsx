import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronRight, HelpCircle, Info, Pause, Play, ShieldCheck, Square } from 'lucide-react';
import { ViewerCameraControls } from '../components/common/ViewerCameraControls';
import {
  IDLE_MUTING_STATE,
  mutingFaultLabel,
  resetMutingState,
  stepMuting,
  type MutingMachineState,
  type MutingPhase,
} from '../utils/mutingSimulation';

type TopicId = 'barriers' | 'muting' | 'mirror' | 'loto' | 'teach';
type BarrierRef = 'floor' | 'rollers';
type MirrorMode = 'diagonal' | 'opposed';
type MutingFaultDemo = 'none' | 'empty' | 'timeout' | 'person';
type View = { yaw: number; pitch: number; zoom: number };
type Projector = (x: number, y: number, z: number) => { x: number; y: number; depth: number };

const FLOOR_W = 4600;
const FLOOR_H = 1600;
const CONVEYOR_X0 = 300;
const CONVEYOR_X1 = 4300;
const CONVEYOR_Y0 = 300;
const CONVEYOR_Y1 = 1300;
const CONVEYOR_TOP = 150;
const PALLET_X0 = 800;
const PALLET_X1 = 2000;
const PALLET_Y0 = 400;
const PALLET_Y1 = 1200;
const PALLET_TOP = CONVEYOR_TOP + 150;
const LOAD_TOP = 600;
const BARRIER_X = 2300;
// Muting secuencial: dos haces en cotas distintas, el 1 aguas arriba del 2.
const MUTING_BEAM_1_X = 1900;
const MUTING_BEAM_2_X = 2100;
const MIRROR_X = 1300;
const MUTING_TIMEOUT_MS = 10000;
const PHOTO_Y_NEAR = 300;
const PHOTO_Y_FAR = 1300;
const BARRIER_MIN_GAP = 165;
const BARRIER_MAX_GAP = 200;
const SIM_START_X = 300;
// El pallet completo debe caber en el conveyor: 4300 - 1200 = 3100.
const SIM_END_X = CONVEYOR_X1 - 1200;
const SIM_SPEED = 180;
const DEFAULT_VIEW: View = { yaw: -0.65, pitch: 0.9, zoom: 0.82 };
const VIEW_PRESETS: Array<{ label: string; view: View }> = [
  { label: 'Isométrica', view: DEFAULT_VIEW },
  { label: 'Frontal', view: { yaw: 0, pitch: 0.55, zoom: 0.92 } },
  { label: 'Lateral', view: { yaw: -Math.PI / 2, pitch: 0.65, zoom: 0.82 } },
  { label: 'Cenital', view: { yaw: 0, pitch: 1.32, zoom: 0.88 } },
];
type SimState = 'idle' | 'running' | 'paused';
type HelpLayer = 'conveyor' | 'pallet' | 'load' | 'sensors' | 'measures';
type CanvasLabelBox = { left: number; top: number; right: number; bottom: number };
let canvasLabelBoxes: CanvasLabelBox[] = [];
function beginCanvasLabelFrame() {
  canvasLabelBoxes = [];
}
function overlapsLabelBox(a: CanvasLabelBox, b: CanvasLabelBox): boolean {
  return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
}
const LAYER_OPTIONS: Array<{ id: HelpLayer; label: string }> = [
  { id: 'conveyor', label: 'Conveyor' },
  { id: 'pallet', label: 'Pallet' },
  { id: 'load', label: 'Carga' },
  { id: 'sensors', label: 'Sensores' },
  { id: 'measures', label: 'Cotas' },
];

const TOPICS: Array<{ id: TopicId; label: string; subtitle: string }> = [
  { id: 'barriers', label: 'Barreras y resguardos', subtitle: 'Hueco válido: 165–200 mm' },
  { id: 'muting', label: 'Fotocélulas de muting', subtitle: 'Secuencia 1 → 2 → barrera · haces cruzados' },
  { id: 'mirror', label: 'Fotocélula con espejo', subtitle: 'Montaje en diagonal para pallets' },
  { id: 'loto', label: 'LOTO / consignación', subtitle: 'Eléctrico · neumático · gravedad · acumuladores' },
  { id: 'teach', label: 'Teach / velocidad reducida', subtitle: 'Habilitación de 3 posiciones · velocidad segura' },
];

const MUTING_FAULT_DEMO_LABEL: Record<Exclude<MutingFaultDemo, 'none'>, string> = {
  empty: 'Pallet vacío: los haces se cortan sin carga y el muting se activa indebidamente.',
  timeout: 'Timeout de muting superado: la salida de seguridad debe pasar a OFF.',
  person: 'Persona dentro de la zona durante el muting: no debe permitirse el paso.',
};

const LOTO_STEPS = [
  { title: 'Identificar todas las energías', detail: 'Eléctrico, neumático, gravedad y acumuladores.' },
  { title: 'Aislar eléctrico', detail: 'Cortar el seccionador principal y bloquearlo.' },
  { title: 'Aislar neumático', detail: 'Cerrar la llave de aire y purgar el circuito.' },
  { title: 'Soportar la gravedad', detail: 'Bloquear el eje vertical o apoyar la carga.' },
  { title: 'Descargar acumuladores', detail: 'Vaciado y verificación de presión cero.' },
  { title: 'Verificar ausencia de energía', detail: 'Medir tensión, presión y movimiento antes de entrar.' },
  { title: 'Candado y tarjeta', detail: 'Colocar candado, tarjeta y nombre del responsable.' },
  { title: 'Retirada ordenada', detail: 'Comprobar que no queda nadie y retirar solo lo propio.' },
];

const SAFETY_CHECKS = [
  { id: 'functions', label: '¿Están todas las funciones de safety validadas?' },
  { id: 'accesses', label: '¿Se ha probado cada acceso?' },
  { id: 'estops', label: '¿Se ha probado cada seta de emergencia?' },
  { id: 'reset', label: '¿Se ha probado el reset?' },
  { id: 'load', label: '¿Se ha probado con carga y sin carga?' },
  { id: 'recorded', label: '¿Está registrado y firmado?' },
];

const MUTING_PHASE_LABEL: Record<MutingPhase, string> = {
  waiting: 'Esperando pallet',
  muting1: 'Muting 1 cortada',
  muting2: 'Muting 1 + Muting 2 cortadas',
  active: 'MUTING ACTIVO',
  completed: 'Secuencia completada',
  fault: 'FALLO DE SECUENCIA',
};

function projectFactory(w: number, h: number, view: View): Projector {
  const sinY = Math.sin(view.yaw);
  const cosY = Math.cos(view.yaw);
  const sinP = Math.sin(view.pitch);
  const cosP = Math.cos(view.pitch);
  const scale =
    Math.min((w * 0.84) / (FLOOR_W * 1.125), (h * 0.84) / (FLOOR_H * sinP + 900 * cosP)) * view.zoom;
  const cx = w / 2;
  const cy = h * 0.53;
  // El giro y el zoom se hacen sobre el centro del plano, no sobre la esquina (0, 0).
  const pivotX = FLOOR_W / 2;
  const pivotY = FLOOR_H / 2;
  return (x, y, z) => {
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
}

function drawCanvasLabel(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  text: string,
  color = '#e2e8f0',
  options: { align?: CanvasTextAlign; size?: number; weight?: number; background?: string } = {},
) {
  const size = options.size ?? 10;
  const weight = options.weight ?? 700;
  const align = options.align ?? 'left';
  const padX = 5;
  const padY = 3;
  ctx.save();
  ctx.font = `${weight} ${size}px Inter, system-ui, sans-serif`;
  const width = ctx.measureText(text).width;
  // Evita solapes desplazando ligeramente la etiqueta; si no hay hueco, la dibuja en su sitio.
  const offsets = [0, -16, 16, -32, 32, -48, 48];
  let drawY = y;
  const left = align === 'center' ? x - width / 2 : align === 'right' ? x - width : x;
  const originalBox: CanvasLabelBox = {
    left: left - padX,
    top: y - size / 2 - padY,
    right: left + width + padX,
    bottom: y + size / 2 + padY,
  };
  let box = originalBox;
  for (const offset of offsets) {
    const candidateY = y + offset;
    const candidate: CanvasLabelBox = {
      left: left - padX,
      top: candidateY - size / 2 - padY,
      right: left + width + padX,
      bottom: candidateY + size / 2 + padY,
    };
    if (!canvasLabelBoxes.some((placed) => overlapsLabelBox(placed, candidate))) {
      drawY = candidateY;
      box = candidate;
      break;
    }
  }
  canvasLabelBoxes.push(box);
  ctx.fillStyle = options.background ?? 'rgba(2,6,23,0.82)';
  ctx.beginPath();
  ctx.roundRect(left - padX, drawY - size / 2 - padY, width + padX * 2, size + padY * 2, 4);
  ctx.fill();
  ctx.fillStyle = color;
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, left, drawY);
  ctx.restore();
}

function shade(hex: string, factor: number, alpha = 1): string {
  const clean = hex.replace('#', '');
  const value = clean.length === 3 ? clean.split('').map((c) => c + c).join('') : clean;
  const r = Math.round(Math.min(255, Math.max(0, parseInt(value.slice(0, 2), 16) * factor)));
  const g = Math.round(Math.min(255, Math.max(0, parseInt(value.slice(2, 4), 16) * factor)));
  const b = Math.round(Math.min(255, Math.max(0, parseInt(value.slice(4, 6), 16) * factor)));
  return `rgba(${r},${g},${b},${alpha})`;
}

function drawBox(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  x: number,
  y: number,
  z: number,
  dx: number,
  dy: number,
  dz: number,
  color: string,
  alpha = 1,
) {
  const p = (ax: number, ay: number, az: number) => project(ax, ay, az);
  const b00 = p(x, y, z); const b10 = p(x + dx, y, z); const b11 = p(x + dx, y + dy, z); const b01 = p(x, y + dy, z);
  const t00 = p(x, y, z + dz); const t10 = p(x + dx, y, z + dz); const t11 = p(x + dx, y + dy, z + dz); const t01 = p(x, y + dy, z + dz);
  const faces: Array<{ pts: Array<{ x: number; y: number; depth: number }>; factor: number }> = [
    { pts: [t00, t10, t11, t01], factor: 1.12 },
    { pts: [b00, b10, t10, t00], factor: 0.8 },
    { pts: [b01, b11, t11, t01], factor: 0.92 },
    { pts: [b00, b01, t01, t00], factor: 0.7 },
    { pts: [b10, b11, t11, t10], factor: 1.0 },
  ];
  faces.sort(
    (a, b) => a.pts.reduce((s, q) => s + q.depth, 0) / a.pts.length - b.pts.reduce((s, q) => s + q.depth, 0) / b.pts.length,
  );
  for (const face of faces) {
    ctx.beginPath();
    ctx.moveTo(face.pts[0].x, face.pts[0].y);
    face.pts.slice(1).forEach((q) => ctx.lineTo(q.x, q.y));
    ctx.closePath();
    ctx.fillStyle = shade(color, face.factor, alpha);
    ctx.fill();
    ctx.strokeStyle = shade(color, 1.35, Math.min(1, alpha + 0.2));
    ctx.lineWidth = 0.8;
    ctx.stroke();
  }
}

function drawFloor(ctx: CanvasRenderingContext2D, project: Projector, w: number, h: number) {
  const bg = ctx.createRadialGradient(w * 0.5, h * 0.35, 20, w * 0.5, h * 0.55, Math.max(w, h) * 0.85);
  bg.addColorStop(0, '#0b1730');
  bg.addColorStop(0.55, '#050b18');
  bg.addColorStop(1, '#020617');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);

  const corners = [project(0, 0, 0), project(FLOOR_W, 0, 0), project(FLOOR_W, FLOOR_H, 0), project(0, FLOOR_H, 0)];
  ctx.beginPath();
  ctx.moveTo(corners[0].x, corners[0].y);
  corners.slice(1).forEach((q) => ctx.lineTo(q.x, q.y));
  ctx.closePath();
  ctx.fillStyle = 'rgba(15,23,42,0.78)';
  ctx.fill();
  ctx.strokeStyle = 'rgba(56,189,248,0.35)';
  ctx.lineWidth = 1.4;
  ctx.stroke();
  ctx.lineWidth = 1;
  for (let i = 0; i <= FLOOR_W; i += 100) {
    const a = project(i, 0, 0);
    const b = project(i, FLOOR_H, 0);
    ctx.strokeStyle = i % 500 === 0 ? 'rgba(56,189,248,0.18)' : 'rgba(148,163,184,0.09)';
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  }
  for (let i = 0; i <= FLOOR_H; i += 100) {
    const a = project(0, i, 0);
    const b = project(FLOOR_W, i, 0);
    ctx.strokeStyle = i % 400 === 0 ? 'rgba(56,189,248,0.18)' : 'rgba(148,163,184,0.09)';
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  }
}

function drawSoftShadow(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  x: number,
  y: number,
  z: number,
  dx: number,
  dy: number,
) {
  const p0 = project(x - 28, y - 28, z);
  const p1 = project(x + dx + 28, y - 28, z);
  const p2 = project(x + dx + 28, y + dy + 28, z);
  const p3 = project(x - 28, y + dy + 28, z);
  ctx.save();
  ctx.fillStyle = 'rgba(2,6,23,0.38)';
  ctx.shadowColor = 'rgba(0,0,0,0.55)';
  ctx.shadowBlur = 16;
  ctx.beginPath();
  ctx.moveTo(p0.x, p0.y);
  ctx.lineTo(p1.x, p1.y);
  ctx.lineTo(p2.x, p2.y);
  ctx.lineTo(p3.x, p3.y);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function drawConveyorBody(ctx: CanvasRenderingContext2D, project: Projector) {
  const length = CONVEYOR_X1 - CONVEYOR_X0;
  const width = CONVEYOR_Y1 - CONVEYOR_Y0;
  drawSoftShadow(ctx, project, CONVEYOR_X0, CONVEYOR_Y0, 2, length, width);
  drawBox(ctx, project, CONVEYOR_X0, CONVEYOR_Y0, 40, length, width, 80, '#334155', 0.96);
  drawBox(ctx, project, CONVEYOR_X0, CONVEYOR_Y0 + 10, 120, length, 24, 42, '#475569', 0.95);
  drawBox(ctx, project, CONVEYOR_X0, CONVEYOR_Y1 - 34, 120, length, 24, 42, '#475569', 0.95);
  for (let x = CONVEYOR_X0 + 50; x <= CONVEYOR_X1 - 50; x += 70) {
    drawBox(ctx, project, x, CONVEYOR_Y0 + 34, 132, 24, width - 68, 18, '#94a3b8', 0.92);
  }
}

function drawConveyorMarks(ctx: CanvasRenderingContext2D, project: Projector, rollerPhase = 0) {
  const width = CONVEYOR_Y1 - CONVEYOR_Y0;
  let index = 0;
  for (let x = CONVEYOR_X0 + 50; x <= CONVEYOR_X1 - 50; x += 70) {
    const rollerLength = width - 68;
    // Marcas que avanzan sobre los rodillos para dar sensación de giro.
    for (let mark = 0; mark < 2; mark += 1) {
      const along = (((rollerPhase + index * 43 + mark * (rollerLength / 2)) % rollerLength) + rollerLength) % rollerLength;
      drawBox(ctx, project, x + 3, CONVEYOR_Y0 + 34 + along, 151, 18, 9, 2, '#e2e8f0', 0.34);
    }
    index += 1;
  }
}

function drawConveyor(ctx: CanvasRenderingContext2D, project: Projector, rollerPhase = 0) {
  drawConveyorBody(ctx, project);
  drawConveyorMarks(ctx, project, rollerPhase);
}

function drawPhotoBarrier(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  x: number,
  bottom: number,
  options: {
    referenceZ?: number;
    color?: string;
    label?: string;
    showTerminals?: boolean;
    showGap?: boolean;
    mutingActive?: boolean;
    flash?: number;
    showOssd?: boolean;
    ossd?: boolean;
  } = {},
) {
  const {
    referenceZ = 0,
    color = '#34d399',
    label = 'BARRERA FOTOELÉCTRICA',
    showTerminals = true,
    showGap = true,
    mutingActive = false,
    flash = 1,
    showOssd = false,
    ossd = true,
  } = options;
  const top = 900;
  const yNear = PHOTO_Y_NEAR;
  const yFar = PHOTO_Y_FAR;
  if (showGap && bottom > referenceZ + 1) {
    drawBox(ctx, project, x - 2, yNear - 4, referenceZ, 4, yFar - yNear + 8, bottom - referenceZ, color, 0.05);
  }
  // Dos únicas columnas: emisor en un lateral y receptor en el opuesto.
  drawBox(ctx, project, x - 12, yNear - 22, bottom, 24, 44, top - bottom, '#f59e0b', 0.95);
  drawBox(ctx, project, x - 12, yFar - 22, bottom, 24, 44, top - bottom, '#f59e0b', 0.95);
  // Haces fotoeléctricos emitidos de un lateral al otro.
  for (let z = bottom; z <= top; z += 52) {
    drawBox(ctx, project, x - 3, yNear + 22, z, 6, yFar - yNear - 44, 6, color, 0.72);
  }
  if (bottom < top) {
    drawBox(ctx, project, x - 2, yNear + 22, bottom, 4, yFar - yNear - 44, top - bottom, color, 0.05);
  }
  const title = project(x, (yNear + yFar) / 2, 922);
  drawCanvasLabel(ctx, title.x, title.y, label, color, { align: 'center', size: 10, weight: 800 });
  if (showTerminals) {
    const emitter = project(x, yNear, 560);
    const receiver = project(x, yFar, 560);
    drawCanvasLabel(ctx, emitter.x, emitter.y, 'EMISOR', '#fde68a', { align: 'center', size: 9 });
    drawCanvasLabel(ctx, receiver.x, receiver.y, 'RECEPTOR', '#fde68a', { align: 'center', size: 9 });
  }
  if (mutingActive) {
    // Baliza blanca sobre el emisor: indica que la barrera está muteada.
    const lamp = project(x, yNear, 620);
    const brightness = Math.max(0, Math.min(1, flash));
    ctx.save();
    ctx.globalAlpha = 0.35 + 0.65 * brightness;
    ctx.fillStyle = '#ffffff';
    ctx.shadowColor = '#ffffff';
    ctx.shadowBlur = 12 + 18 * brightness;
    ctx.beginPath();
    ctx.arc(lamp.x, lamp.y, 7 + 3 * brightness, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    drawCanvasLabel(ctx, lamp.x, lamp.y + 18, 'MUTING', '#ffffff', { align: 'center', size: 9, weight: 800 });
  }
  if (showOssd) {
    const ossdColor = ossd ? '#34d399' : '#fb7185';
    const ossdText = `OSSD ${ossd ? 'ON' : 'OFF'}`;
    const emitterOssd = project(x, yNear, 400);
    const receiverOssd = project(x, yFar, 400);
    drawCanvasLabel(ctx, emitterOssd.x, emitterOssd.y, ossdText, ossdColor, { align: 'center', size: 9, weight: 800 });
    drawCanvasLabel(ctx, receiverOssd.x, receiverOssd.y, ossdText, ossdColor, { align: 'center', size: 9, weight: 800 });
  }
}

function drawFloorMeasureX(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  x1: number,
  x2: number,
  y: number,
  z: number,
  label: string,
  color: string,
) {
  const a = project(x1, y, z);
  const b = project(x2, y, z);
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.setLineDash([5, 4]);
  ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  ctx.setLineDash([]);
  for (const p of [a, b]) {
    ctx.beginPath(); ctx.moveTo(p.x, p.y - 6); ctx.lineTo(p.x, p.y + 6); ctx.stroke();
  }
  const mid = project((x1 + x2) / 2, y, z);
  drawCanvasLabel(ctx, mid.x, mid.y - 8, label, color, { align: 'center', size: 10 });
  ctx.restore();
}

function drawPallet(ctx: CanvasRenderingContext2D, project: Projector, baseZ = CONVEYOR_TOP, xOffset = 0, palletLength = 1200) {
  // Pallet EU: 1200 x 800 x 150 mm. En simulación se puede usar un pallet corto de 600 mm.
  const x0 = PALLET_X0 + xOffset;
  const x1 = x0 + palletLength;
  const y0 = PALLET_Y0;
  const y1 = PALLET_Y1;
  const width = x1 - x0;
  const depth = y1 - y0;
  const palletTop = baseZ + 150;
  const topDeckZ = palletTop - 22;

  drawSoftShadow(ctx, project, x0, y0, baseZ + 1, width, depth);

  // Tres tablas inferiores de 100 mm.
  for (const y of [y0, y0 + depth / 2 - 50, y1 - 100]) {
    drawBox(ctx, project, x0, y, baseZ, width, 100, 22, '#92400e', 0.96);
  }

  // Tacos 3 x 3 de 120 x 120 mm, entre las tablas inferiores y el tablero superior.
  const blockZ = baseZ + 22;
  const blockHeight = topDeckZ - blockZ;
  for (const x of [x0 + 10, (x0 + x1) / 2 - 60, x1 - 130]) {
    for (const y of [y0 + 10, (y0 + y1) / 2 - 60, y1 - 130]) {
      drawBox(ctx, project, x, y, blockZ, 120, 120, blockHeight, '#78350f', 0.98);
    }
  }

  // Tablero superior con 7 tablas de 100 mm y sus huecos.
  for (let i = 0; i < 7; i += 1) {
    const y = y0 + (i * (depth - 100)) / 6;
    drawBox(ctx, project, x0, y, topDeckZ, width, 100, 22, '#b45309', 0.98);
  }
}

function drawLoad(ctx: CanvasRenderingContext2D, project: Projector, baseZ = CONVEYOR_TOP, xOffset = 0, loadLength = 1000) {
  const palletTop = baseZ + 150;

  // Paletizado de cajas: 4 x 3 cajas por capa, 2 capas (2 x 3 si el pallet es corto).
  const cols = loadLength >= 800 ? 4 : 2;
  const rows = 3;
  const layers = 2;
  const gap = 12;
  const boxH = 150;
  const boxW = (loadLength - gap * (cols - 1)) / cols;
  const boxD = (600 - gap * (rows - 1)) / rows;
  const loadX0 = PALLET_X0 + xOffset + 100;
  const loadY0 = PALLET_Y0 + 100;
  const cardboard = ['#c17a32', '#b96f2b', '#c9853b', '#ad6424'];

  const boxes: Array<{ x: number; y: number; z: number; color: string; topLayer: boolean }> = [];
  for (let layer = 0; layer < layers; layer += 1) {
    for (let row = 0; row < rows; row += 1) {
      for (let col = 0; col < cols; col += 1) {
        boxes.push({
          x: loadX0 + col * (boxW + gap),
          y: loadY0 + row * (boxD + gap),
          z: palletTop + layer * boxH,
          color: cardboard[(col + row * 2 + layer * 3) % cardboard.length],
          topLayer: layer === layers - 1,
        });
      }
    }
  }

  // Pintar de atrás hacia delante para que las cajas se ocluyan correctamente.
  boxes.sort(
    (a, b) =>
      project(a.x + boxW / 2, a.y + boxD / 2, a.z + boxH / 2).depth -
      project(b.x + boxW / 2, b.y + boxD / 2, b.z + boxH / 2).depth,
  );

  for (const box of boxes) {
    drawBox(ctx, project, box.x, box.y, box.z, boxW, boxD, boxH, box.color, 0.98);
    if (box.topLayer) {
      // Cinta de embalaje y etiqueta sobre la caja superior.
      drawBox(ctx, project, box.x + boxW * 0.06, box.y + boxD / 2 - 12, box.z + boxH, boxW * 0.88, 24, 2, '#e7c78a', 0.9);
      drawBox(ctx, project, box.x + boxW * 0.64, box.y + boxD * 0.64, box.z + boxH, boxW * 0.22, boxD * 0.22, 1.5, '#f8fafc', 0.9);
    }
  }

  // Film de embalaje semitransparente alrededor del paletizado.
  drawBox(
    ctx,
    project,
    loadX0 - 6,
    PALLET_Y0 + 94,
    palletTop,
    loadLength + 12,
    612,
    306,
    '#e2e8f0',
    0.06,
  );
}

function drawBeam(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  a: { x: number; y: number; z: number },
  b: { x: number; y: number; z: number },
  color: string,
  blocked: boolean,
) {
  const pa = project(a.x, a.y, a.z);
  const pb = project(b.x, b.y, b.z);
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(pa.x, pa.y);
  ctx.lineTo(pb.x, pb.y);
  ctx.strokeStyle = color;
  ctx.lineWidth = blocked ? 4 : 2.2;
  ctx.shadowColor = color;
  ctx.shadowBlur = blocked ? 18 : 10;
  ctx.setLineDash(blocked ? [] : [10, 6]);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.shadowBlur = 0;
  ctx.fillStyle = color;
  for (const p of [pa, pb]) {
    ctx.beginPath();
    ctx.arc(p.x, p.y, blocked ? 5 : 3.5, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function drawMeasure(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  x: number,
  y: number,
  z0: number,
  z1: number,
  label: string,
  color: string,
) {
  const a = project(x, y, z0);
  const b = project(x, y, z1);
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.setLineDash([5, 4]);
  ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  ctx.setLineDash([]);
  for (const p of [a, b]) {
    ctx.beginPath(); ctx.moveTo(p.x - 8, p.y); ctx.lineTo(p.x + 8, p.y); ctx.stroke();
  }
  const mid = project(x, y, (z0 + z1) / 2);
  drawCanvasLabel(ctx, mid.x + 12, mid.y + 3, label, color, { size: 11 });
  ctx.restore();
}

function drawAdjustmentRail(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  x: number,
  y: number,
  zCenter: number,
  range = 300,
) {
  const z0 = Math.max(0, zCenter - range / 2);
  const z1 = z0 + range;
  drawBox(ctx, project, x - 7, y - 7, z0, 14, 14, range, '#fbbf24', 0.24);
  drawBox(ctx, project, x - 11, y - 11, z0 - 5, 22, 22, 10, '#f59e0b', 0.9);
  drawBox(ctx, project, x - 11, y - 11, z1 - 5, 22, 22, 10, '#f59e0b', 0.9);
  const label = project(x, y, z1 - 15);
  drawCanvasLabel(ctx, label.x - 18, label.y, 'Ajuste 300 mm', '#fde68a', { align: 'right', size: 9 });
}

function drawSensor(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  x: number,
  y: number,
  z: number,
  color: string,
  label: string,
) {
  const base = project(x, y, 0);
  const top = project(x, y, z);
  ctx.save();
  ctx.strokeStyle = 'rgba(148,163,184,0.6)';
  ctx.lineWidth = 4;
  ctx.beginPath(); ctx.moveTo(base.x, base.y); ctx.lineTo(top.x, top.y); ctx.stroke();
  drawBox(ctx, project, x - 16, y - 16, z - 14, 32, 32, 28, color, 1);
  const labelPos = project(x, y, z + 55);
  drawCanvasLabel(ctx, labelPos.x, labelPos.y, label, '#f8fafc', { align: 'center', size: 10 });
  ctx.restore();
}

function drawLotoScene(ctx: CanvasRenderingContext2D, project: Projector, step: number) {
  const energies = [
    { x: 420, y: 560, dx: 540, dy: 420, dz: 620, color: '#475569', label: 'ELÉCTRICO', at: 1 },
    { x: 1450, y: 620, dx: 430, dy: 320, dz: 400, color: '#0e7490', label: 'NEUMÁTICO', at: 2 },
    { x: 2450, y: 540, dx: 320, dy: 320, dz: 980, color: '#b45309', label: 'GRAVEDAD', at: 3 },
    { x: 3300, y: 600, dx: 420, dy: 420, dz: 560, color: '#7c3aed', label: 'ACUMULADOR', at: 4 },
  ];
  for (const item of energies) {
    const locked = step >= item.at;
    drawBox(ctx, project, item.x, item.y, 0, item.dx, item.dy, item.dz, item.color, 0.95);
    const top = project(item.x + item.dx / 2, item.y + item.dy / 2, item.dz + 80);
    drawCanvasLabel(ctx, top.x, top.y, item.label, locked ? '#fbbf24' : '#94a3b8', {
      align: 'center',
      size: 11,
      weight: 800,
    });
    if (locked) {
      const lock = project(item.x + item.dx / 2, item.y, item.dz * 0.72);
      drawBox(ctx, project, item.x + item.dx / 2 - 55, item.y - 45, item.dz * 0.62, 110, 90, 110, '#dc2626', 0.95);
      drawCanvasLabel(ctx, lock.x, lock.y - 20, 'LOTO', '#fecaca', { align: 'center', size: 9, weight: 800 });
    }
  }
  const tag = project(1200, 1120, 60);
  drawBox(ctx, project, 1040, 1080, 0, 320, 150, 120, '#f59e0b', 0.95);
  drawCanvasLabel(ctx, tag.x, tag.y - 24, 'CANDADO + TARJETA', '#fde68a', { align: 'center', size: 10, weight: 800 });
  const title = project(2100, 1250, 80);
  drawCanvasLabel(ctx, title.x, title.y, 'CONSIGNACIÓN · VERIFICAR 0 ENERGÍA', '#f8fafc', {
    align: 'center',
    size: 12,
    weight: 800,
  });
}

function drawTeachScene(
  ctx: CanvasRenderingContext2D,
  project: Projector,
  enablePosition: number,
  speedPct: number,
) {
  const enabled = enablePosition === 1;
  const speedOk = speedPct <= 10;
  const robotColor = enabled && speedOk ? '#0ea5e9' : '#64748b';
  drawBox(ctx, project, 1050, 520, 0, 900, 760, 30, '#f59e0b', 0.16);
  drawBox(ctx, project, 1320, 650, 0, 360, 360, 230, '#334155', 0.98);
  drawBox(ctx, project, 1450, 720, 230, 170, 170, 720, robotColor, 0.98);
  drawBox(ctx, project, 1620, 760, 880, 640, 150, 150, robotColor, 0.98);
  drawBox(ctx, project, 2260, 720, 860, 220, 220, 230, '#0f172a', 0.98);
  drawBox(ctx, project, 2990, 680, 0, 360, 300, 720, '#334155', 0.98);
  drawBox(ctx, project, 3060, 660, 520, 220, 90, 150, enabled ? '#22c55e' : '#ef4444', 0.98);
  const robotLabel = project(1840, 430, 1150);
  drawCanvasLabel(ctx, robotLabel.x, robotLabel.y, 'ROBOT · MODO TEACH', '#e2e8f0', {
    align: 'center',
    size: 12,
    weight: 800,
  });
  const speedLabel = project(1840, 430, 520);
  drawCanvasLabel(ctx, speedLabel.x, speedLabel.y, `VELOCIDAD ${speedPct}%`, speedOk ? '#86efac' : '#fca5a5', {
    align: 'center',
    size: 12,
    weight: 800,
  });
  const pendantLabel = project(3170, 410, 900);
  drawCanvasLabel(ctx, pendantLabel.x, pendantLabel.y, 'HABILITACIÓN 3 POSICIONES', '#fde68a', {
    align: 'center',
    size: 11,
    weight: 800,
  });
  const controlLabel = project(3170, 1080, 80);
  drawCanvasLabel(
    ctx,
    controlLabel.x,
    controlLabel.y,
    enablePosition === 0 ? 'LIBRE · PARO' : enablePosition === 1 ? 'POSICIÓN MEDIA · HABILITADO' : 'A FONDO · PARO',
    enablePosition === 1 ? '#86efac' : '#fca5a5',
    { align: 'center', size: 10, weight: 800 },
  );
}

export function HelpPage() {
  const [topic, setTopic] = useState<TopicId>('barriers');
  const [view, setView] = useState<View>(DEFAULT_VIEW);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [barrierHeight, setBarrierHeight] = useState(200);
  const [barrierRef, setBarrierRef] = useState<BarrierRef>('floor');
  const [mutingHeight, setMutingHeight] = useState(225);
  const [loaded, setLoaded] = useState(true);
  const [mirrorMode, setMirrorMode] = useState<MirrorMode>('diagonal');
  const [simState, setSimState] = useState<SimState>('idle');
  const [simPos, setSimPos] = useState(SIM_START_X);
  const [simTime, setSimTime] = useState(0);
  const [simSpeed, setSimSpeed] = useState(1);
  const [simDirection, setSimDirection] = useState<'forward' | 'reverse'>('forward');
  const [shortPallet, setShortPallet] = useState(false);
  const [faultScenario, setFaultScenario] = useState<'none' | 'm2-first'>('none');
  const [queueCount, setQueueCount] = useState(1);
  const [palletPass, setPalletPass] = useState(0);
  const [layers, setLayers] = useState<Record<HelpLayer, boolean>>({
    conveyor: true,
    pallet: true,
    load: true,
    sensors: true,
    measures: true,
  });
  const [mutingMachine, setMutingMachine] = useState<MutingMachineState>(IDLE_MUTING_STATE);
  const mutingMachineRef = useRef<MutingMachineState>(IDLE_MUTING_STATE);
  const [mutingFaultDemo, setMutingFaultDemo] = useState<MutingFaultDemo>('none');
  const [lotoStep, setLotoStep] = useState(0);
  const [teachEnable, setTeachEnable] = useState(0);
  const [teachSpeed, setTeachSpeed] = useState(10);
  const [safetyChecks, setSafetyChecks] = useState<Record<string, boolean>>({});

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const backgroundCacheRef = useRef<HTMLCanvasElement | null>(null);
  const backgroundCacheKeyRef = useRef('');
  const dragRef = useRef<{ x: number; y: number; yaw: number; pitch: number } | null>(null);
  const touchPointersRef = useRef(new Map<number, { x: number; y: number }>());
  const pinchRef = useRef<{ distance: number; zoom: number } | null>(null);
  const tapRef = useRef<{ x: number; y: number; time: number } | null>(null);
  const lastTapRef = useRef<{ x: number; y: number; time: number } | null>(null);
  const viewRef = useRef(view);
  viewRef.current = view;
  const simPosRef = useRef(SIM_START_X);
  simPosRef.current = simPos;

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const update = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Cada cambio de escena o de sentido vuelve a la vista estática del pallet.
  useEffect(() => {
    setSimState('idle');
    setSimPos(
      faultScenario === 'm2-first'
        ? 1800
        : simDirection === 'forward'
          ? SIM_START_X
          : SIM_END_X,
    );
    setSimTime(0);
    setPalletPass(0);
    const idle = resetMutingState();
    mutingMachineRef.current = idle;
    setMutingMachine(idle);
  }, [topic, simDirection, shortPallet, faultScenario, queueCount]);

  useEffect(() => {
    setMutingFaultDemo('none');
  }, [topic, simDirection, shortPallet, queueCount]);

  // Animación: 30 fps para que la escena siga siendo fluida sin cargar el navegador.
  useEffect(() => {
    if (simState !== 'running') return;
    let raf = 0;
    let last = performance.now();
    let lastDraw = 0;
    const step = (now: number) => {
      raf = requestAnimationFrame(step);
      if (now - lastDraw < 30) return;
      lastDraw = now;
      const dt = Math.min(0.06, (now - last) / 1000);
      last = now;
      const delta = SIM_SPEED * simSpeed * dt * (simDirection === 'forward' ? 1 : -1);
      let next = simPosRef.current + delta;
      if (simDirection === 'forward' && next > SIM_END_X) {
        next = SIM_START_X;
        setPalletPass((pass) => (queueCount > 1 ? (pass + 1) % queueCount : 0));
      }
      if (simDirection === 'reverse' && next < SIM_START_X) {
        next = SIM_END_X;
        setPalletPass((pass) => (queueCount > 1 ? (pass + 1) % queueCount : 0));
      }
      simPosRef.current = next;
      setSimPos(next);
      setSimTime((prev) => prev + dt);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [simState, simSpeed, simDirection, queueCount]);

  // Máquina de estados real del muting: se evalúa con cada avance de la simulación.
  useEffect(() => {
    if (simState === 'idle') return;
    const loadX0 = simPos + 100;
    const loadX1 = loadX0 + (shortPallet ? 400 : 1000);
    const mutingValid = mutingHeight >= 200 && mutingHeight <= 250;
    const inputs = {
      beam1: loaded && loadX1 > MUTING_BEAM_1_X && loadX0 < MUTING_BEAM_1_X,
      beam2: loaded && loadX1 > MUTING_BEAM_2_X && loadX0 < MUTING_BEAM_2_X,
      barrier: loaded && loadX1 > BARRIER_X && loadX0 < BARRIER_X,
    };
    const prev = mutingMachineRef.current;
    const next = stepMuting(prev, inputs, simTime * 1000, MUTING_TIMEOUT_MS, mutingValid);
    const changed =
      next.phase !== prev.phase ||
      next.fault !== prev.fault ||
      next.ossd !== prev.ossd ||
      next.sequenceStart !== prev.sequenceStart ||
      next.mutingStart !== prev.mutingStart ||
      next.sequenceMs !== prev.sequenceMs;
    if (changed) {
      mutingMachineRef.current = next;
      setMutingMachine(next);
    }
  }, [simPos, simTime, simState, loaded, mutingHeight, shortPallet]);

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

    const project = projectFactory(size.w, size.h, view);
    beginCanvasLabelFrame();
    const usesReference = topic === 'barriers' || topic === 'muting';
    const isConveyorScene = usesReference || topic === 'mirror';
    const floorReference = usesReference && barrierRef === 'floor';
    const rollerPhase = simState === 'idle' ? 0 : simTime * SIM_SPEED * simSpeed * (simDirection === 'forward' ? 1 : -1);
    // Suelo y cuerpo del conveyor son estáticos: se dibujan una sola vez por vista,
    // tamaño y capas. Solo las marcas de los rodillos y el resto de la escena se repintan.
    const backgroundKey = [
      size.w,
      size.h,
      view.yaw,
      view.pitch,
      view.zoom,
      dpr,
      floorReference ? 1 : 0,
      isConveyorScene ? 1 : 0,
      layers.conveyor ? 1 : 0,
    ].join('|');
    let background = backgroundCacheRef.current;
    if (!background || backgroundCacheKeyRef.current !== backgroundKey) {
      background = background ?? document.createElement('canvas');
      background.width = canvas.width;
      background.height = canvas.height;
      const backgroundCtx = background.getContext('2d');
      if (backgroundCtx) {
        backgroundCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
        drawFloor(backgroundCtx, project, size.w, size.h);
        if (isConveyorScene && !floorReference && layers.conveyor) drawConveyorBody(backgroundCtx, project);
      }
      backgroundCacheRef.current = background;
      backgroundCacheKeyRef.current = backgroundKey;
    }
    ctx.drawImage(background, 0, 0, size.w, size.h);
    if (isConveyorScene && !floorReference && layers.conveyor) drawConveyorMarks(ctx, project, rollerPhase);
    const palletBaseZ = usesReference ? (floorReference ? 0 : CONVEYOR_TOP) : CONVEYOR_TOP;
    const showMovingPallet = usesReference && simState !== 'idle';
    const palletOffset = showMovingPallet ? simPos - PALLET_X0 : 0;
    const simPalletLength = shortPallet && usesReference ? 600 : 1200;
    const simLoadLength = shortPallet && usesReference ? 400 : 1000;
    if (isConveyorScene && layers.pallet) drawPallet(ctx, project, palletBaseZ, palletOffset, simPalletLength);
    if (topic === 'muting' && loaded && layers.load) {
      drawLoad(ctx, project, palletBaseZ, palletOffset, simLoadLength);
    }

    if (topic === 'barriers') {
      const referenceZ = barrierRef === 'rollers' ? CONVEYOR_TOP : 0;
      const barrierZ = Math.min(900, referenceZ + barrierHeight);
      const tooLow = barrierHeight < BARRIER_MIN_GAP;
      const ok = !tooLow && barrierHeight <= BARRIER_MAX_GAP;
      const color = ok ? '#34d399' : '#fb7185';
      // Barrera fotoeléctrica: emisor en un lateral y receptor en el opuesto.
      if (layers.sensors) {
        drawPhotoBarrier(ctx, project, BARRIER_X, barrierZ, {
          referenceZ,
          color: ok ? '#34d399' : '#fb7185',
          label: tooLow ? 'PALLET VACÍO CORTA LA BARRERA' : ok ? 'BARRERA FOTOELÉCTRICA CORRECTA' : 'HUECO EXCESIVO',
          showTerminals: true,
        });
      }
      if (layers.measures) {
        drawMeasure(ctx, project, 2580, 1450, referenceZ, barrierZ, `${barrierHeight} mm`, color);
        const lowPoint = project(2580, 1450, referenceZ);
        const highPoint = project(2580, 1450, barrierZ);
        drawCanvasLabel(ctx, lowPoint.x - 12, lowPoint.y, barrierRef === 'rollers' ? 'RODILLOS' : 'SUELO', '#94a3b8', { align: 'right', size: 9 });
        drawCanvasLabel(ctx, highPoint.x - 12, highPoint.y, 'BORDE INFERIOR', '#94a3b8', { align: 'right', size: 9 });
      }
    }

    if (topic === 'muting') {
      const barrierX = BARRIER_X;
      const beam1X = MUTING_BEAM_1_X;
      const beam2X = MUTING_BEAM_2_X;
      const referenceZ = barrierRef === 'rollers' ? CONVEYOR_TOP : 0;
      const beamZ = referenceZ + mutingHeight;
      // Zona válida: 50-100 mm por encima de la parte superior del pallet (150 mm sobre la referencia).
      const mutingInRange = mutingHeight >= 200 && mutingHeight <= 250;
      const loadX0 = simPos + 100;
      const loadX1 = loadX0 + simLoadLength;
      const beam1Cut = loaded && loadX1 > beam1X && loadX0 < beam1X;
      const beam2Cut = loaded && loadX1 > beam2X && loadX0 < beam2X;
      // Secuencia: 1.ª fotocélula, 2.ª fotocélula y, mientras ambas siguen cortadas, la barrera.
      // La baliza se mantiene hasta que el pallet termina de cruzar la barrera.
      const demoFault = mutingFaultDemo !== 'none';
      const mutingActive =
        mutingFaultDemo === 'empty'
          ? true
          : !demoFault && mutingMachine.phase === 'active';
      const displayOssd =
        mutingFaultDemo === 'empty'
          ? true
          : mutingFaultDemo === 'timeout' || mutingFaultDemo === 'person'
            ? false
            : mutingMachine.ossd;
      const beam1Blocked = !mutingInRange || beam1Cut;
      const beam2Blocked = !mutingInRange || beam2Cut;
      const beam1Color = beam1Blocked ? '#fb7185' : '#34d399';
      const beam2Color = beam2Blocked ? '#fb7185' : '#34d399';
      const flash = simState === 'running' ? 0.5 + 0.5 * Math.sin(simTime * 10) : 1;
      if (layers.sensors) {
        // La barrera y las fotocélulas comparten la misma referencia que el ejemplo de barreras.
        drawPhotoBarrier(ctx, project, barrierX, referenceZ + 200, {
          referenceZ,
          color: '#34d399',
          label: 'BARRERA',
          showTerminals: false,
          mutingActive,
          flash,
          showOssd: true,
          ossd: displayOssd,
        });
        // Las dos fotocélulas, una al lado de la otra, en el lateral cercano.
        drawSensor(ctx, project, beam1X, PHOTO_Y_NEAR, beamZ, '#38bdf8', 'Muting 1');
        drawSensor(ctx, project, beam2X, PHOTO_Y_NEAR, beamZ, '#38bdf8', 'Muting 2');
        // Los dos espejos, uno al lado del otro, en el lateral opuesto.
        drawSensor(ctx, project, beam1X, PHOTO_Y_FAR, beamZ, '#a78bfa', 'Espejo 1');
        drawSensor(ctx, project, beam2X, PHOTO_Y_FAR, beamZ, '#a78bfa', 'Espejo 2');
        // Haces cruzados: Muting 1 → Espejo 2 y Muting 2 → Espejo 1.
        drawBeam(ctx, project, { x: beam1X, y: PHOTO_Y_NEAR, z: beamZ }, { x: beam2X, y: PHOTO_Y_FAR, z: beamZ }, beam1Color, beam1Blocked);
        drawBeam(ctx, project, { x: beam2X, y: PHOTO_Y_NEAR, z: beamZ }, { x: beam1X, y: PHOTO_Y_FAR, z: beamZ }, beam2Color, beam2Blocked);
      }
      if (layers.measures) {
        drawFloorMeasureX(ctx, project, beam2X, barrierX, 1450, 0, '≈200 mm', '#38bdf8');
        drawFloorMeasureX(ctx, project, beam1X, beam2X, 1515, 0, '≈200 mm', '#38bdf8');
        // Acotación dinámica: altura del haz respecto a la misma referencia que la barrera.
        drawMeasure(ctx, project, 600, 1440, referenceZ, beamZ, `${mutingHeight} mm`, '#38bdf8');
        const heightBase = project(600, 1440, referenceZ);
        const heightTop = project(600, 1440, beamZ);
        drawCanvasLabel(ctx, heightBase.x - 12, heightBase.y, barrierRef === 'rollers' ? 'RODILLOS' : 'SUELO', '#94a3b8', { align: 'right', size: 9 });
        drawCanvasLabel(ctx, heightTop.x - 12, heightTop.y, 'HAZ', '#38bdf8', { align: 'right', size: 9 });
      }
      if (mutingFaultDemo !== 'none') {
        const faultPoint = project(BARRIER_X, 980, referenceZ + 430);
        drawCanvasLabel(ctx, faultPoint.x, faultPoint.y, MUTING_FAULT_DEMO_LABEL[mutingFaultDemo], '#fecaca', {
          align: 'center',
          size: 11,
          weight: 800,
        });
      }
    }

    if (topic === 'mirror') {
      const sensorY = PHOTO_Y_NEAR + 40;
      const mirrorY = PHOTO_Y_FAR - 40;
      // En diagonal la fotocélula va 50 mm sobre el pallet; enfrentada, a media altura.
      const highZ = mirrorMode === 'diagonal' ? PALLET_TOP + 50 : 220;
      // El espejo va justo por encima de la tangente de los rodillos (20 mm sobre el conveyor).
      const lowZ = mirrorMode === 'diagonal' ? CONVEYOR_TOP + 20 : 220;
      const diagonal = mirrorMode === 'diagonal';
      if (layers.sensors) {
        drawAdjustmentRail(ctx, project, MIRROR_X, sensorY, highZ);
        drawSensor(ctx, project, MIRROR_X, sensorY, highZ, '#38bdf8', 'Fotocélula');
        drawSensor(ctx, project, MIRROR_X, mirrorY, lowZ, '#a78bfa', 'Espejo');
        drawBeam(ctx, project, { x: MIRROR_X, y: sensorY, z: highZ }, { x: MIRROR_X, y: mirrorY, z: lowZ }, diagonal ? '#34d399' : '#fb7185', false);
        if (diagonal) {
          // Intersection of the diagonal beam with the top deck (z≈PALLET_TOP).
          const t = (highZ - PALLET_TOP) / Math.max(highZ - lowZ, 1);
          const hitY = sensorY + (mirrorY - sensorY) * t;
          const hit = project(MIRROR_X, hitY, PALLET_TOP);
          ctx.save();
          ctx.beginPath();
          ctx.arc(hit.x, hit.y, 8, 0, Math.PI * 2);
          ctx.fillStyle = '#fbbf24';
          ctx.fill();
          ctx.strokeStyle = '#fde68a';
          ctx.lineWidth = 2;
          ctx.stroke();
          drawCanvasLabel(ctx, hit.x + 12, hit.y - 10, 'CORTA LA TABLA SUPERIOR', '#fde68a', { size: 11, weight: 800 });
          ctx.restore();
        } else {
          const hit = project(MIRROR_X, (sensorY + mirrorY) / 2, 220);
          drawCanvasLabel(ctx, hit.x + 12, hit.y - 10, 'PASA ENTRE LOS TACOS', '#fda4af', { size: 11, weight: 800 });
        }
      }

    }

    if (topic === 'loto') {
      drawLotoScene(ctx, project, lotoStep);
    }
    if (topic === 'teach') {
      drawTeachScene(ctx, project, teachEnable, teachSpeed);
    }

  }, [topic, size, view, barrierHeight, barrierRef, mutingHeight, loaded, mirrorMode, simState, simPos, simTime, mutingMachine, shortPallet, layers, simSpeed, simDirection, mutingFaultDemo, lotoStep, teachEnable, teachSpeed]);

  const pointerPos = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  };

  const barrierLow = barrierHeight < BARRIER_MIN_GAP;
  const barrierOk = !barrierLow && barrierHeight <= BARRIER_MAX_GAP;
  const mutingBelowPallet = mutingHeight <= 150;
  const mutingLow = mutingHeight < 200;
  const mutingHigh = mutingHeight > 250;
  const mutingOk = !mutingLow && !mutingHigh;
  const mirrorOk = mirrorMode === 'diagonal';
  const isConveyorTopic = topic === 'barriers' || topic === 'muting' || topic === 'mirror';
  const mutingDemoFault = topic === 'muting' && mutingFaultDemo !== 'none';
  const topicOk =
    topic === 'barriers'
      ? barrierOk
      : topic === 'muting'
        ? mutingOk && !mutingDemoFault
        : topic === 'mirror'
          ? mirrorOk
          : topic === 'teach'
            ? teachEnable === 1 && teachSpeed <= 10
            : true;
  const mutingDisplayOssd =
    mutingFaultDemo === 'empty'
      ? true
      : mutingFaultDemo === 'timeout' || mutingFaultDemo === 'person'
        ? false
        : mutingMachine.ossd;
  const mutingStatusLabel = mutingDemoFault ? 'FALLO SIMULADO' : MUTING_PHASE_LABEL[mutingMachine.phase];

  const currentTopic = TOPICS.find((t) => t.id === topic) ?? TOPICS[0];
  const safetyCheckedCount = SAFETY_CHECKS.filter((item) => safetyChecks[item.id]).length;
  const canSimulate = topic === 'barriers' || topic === 'muting';
  const simStartPos = faultScenario === 'm2-first' ? 1800 : simDirection === 'forward' ? SIM_START_X : SIM_END_X;
  const simProgress =
    simDirection === 'forward'
      ? Math.max(0, Math.min(100, Math.round(((simPos - SIM_START_X) / (SIM_END_X - SIM_START_X)) * 100)))
      : Math.max(0, Math.min(100, Math.round(((SIM_END_X - simPos) / (SIM_END_X - SIM_START_X)) * 100)));
  const simLoadX0 = simPos + 100;
  const simLoadX1 = simPos + 100 + (shortPallet ? 400 : 1000);
  const simBeam1Cut = loaded && simLoadX1 > MUTING_BEAM_1_X && simLoadX0 < MUTING_BEAM_1_X;
  const simBeam2Cut = loaded && simLoadX1 > MUTING_BEAM_2_X && simLoadX0 < MUTING_BEAM_2_X;
  const simBarrierCut = loaded && simLoadX1 > BARRIER_X && simLoadX0 < BARRIER_X;
  const simMutingActive =
    topic === 'muting' &&
    (mutingFaultDemo === 'empty' || (mutingFaultDemo === 'none' && mutingMachine.phase === 'active'));
  const simFaulted = topic === 'muting' && (mutingMachine.phase === 'fault' || mutingDemoFault);
  const sequenceElapsedMs =
    mutingMachine.sequenceStart === null
      ? null
      : mutingMachine.sequenceMs !== null
        ? mutingMachine.sequenceMs
        : Math.max(0, simTime * 1000 - mutingMachine.sequenceStart);

  const toggleSimulation = () => {
    if (simState === 'running') {
      setSimState('paused');
      return;
    }
    if (mutingFaultDemo !== 'none') {
      if (mutingFaultDemo === 'empty') {
        setLoaded(true);
        setMutingHeight(225);
      }
      setMutingFaultDemo('none');
    }
    if (simState === 'idle' || mutingMachine.phase === 'fault') {
      const idle = resetMutingState();
      mutingMachineRef.current = idle;
      setMutingMachine(idle);
      setSimPos(simStartPos);
      setSimTime(0);
    }
    setSimState('running');
  };

  const stopSimulation = () => {
    setSimState('idle');
    setSimPos(simStartPos);
    setSimTime(0);
    setMutingFaultDemo('none');
    const idle = resetMutingState();
    mutingMachineRef.current = idle;
    setMutingMachine(idle);
  };

  const stepSimulation = () => {
    if (simState === 'running') setSimState('paused');
    if (mutingFaultDemo !== 'none') {
      if (mutingFaultDemo === 'empty') {
        setLoaded(true);
        setMutingHeight(225);
      }
      setMutingFaultDemo('none');
    }
    let basePos = simPos;
    let baseTime = simTime;
    if (simState === 'idle' || mutingMachine.phase === 'fault') {
      const idle = resetMutingState();
      mutingMachineRef.current = idle;
      setMutingMachine(idle);
      basePos = simStartPos;
      baseTime = 0;
    }
    const stepMm = 100;
    const dt = stepMm / (SIM_SPEED * simSpeed);
    let nextPos = basePos + (simDirection === 'forward' ? stepMm : -stepMm);
    if (simDirection === 'forward' && nextPos > SIM_END_X) nextPos = SIM_START_X;
    if (simDirection === 'reverse' && nextPos < SIM_START_X) nextPos = SIM_END_X;
    setSimPos(nextPos);
    setSimTime(baseTime + dt);
    setSimState('paused');
  };

  // Un fallo de secuencia detiene la animación para que se pueda inspeccionar.
  useEffect(() => {
    if (topic === 'muting' && mutingMachine.phase === 'fault' && simState === 'running') {
      setSimState('paused');
    }
  }, [topic, mutingMachine.phase, simState]);

  const applyMutingDemoFault = (kind: Exclude<MutingFaultDemo, 'none'>) => {
    setSimState('idle');
    setSimTime(0);
    setMutingFaultDemo(kind);
    setFaultScenario('none');
    const idle = resetMutingState();
    mutingMachineRef.current = idle;
    setMutingMachine(idle);
    if (kind === 'empty') {
      setLoaded(false);
      setMutingHeight(170);
    } else {
      setLoaded(true);
      setMutingHeight(225);
    }
  };

  const clearMutingDemoFault = () => {
    setMutingFaultDemo('none');
    setLoaded(true);
    setMutingHeight(225);
    setFaultScenario('none');
    setSimState('idle');
    const idle = resetMutingState();
    mutingMachineRef.current = idle;
    setMutingMachine(idle);
  };

  return (
    <div className="mx-auto w-full max-w-[1700px] space-y-4 px-3 py-4 sm:px-5 lg:px-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold tracking-tight text-white">
            <HelpCircle className="h-6 w-6 text-amber-400" /> Ayuda 3D para nuevos
          </h1>
          <p className="text-sm text-slate-400">
            Criterios prácticos de montaje, seguridad, consignación y modo teach, explicados con escenas 3D interactivas.
          </p>
        </div>
        <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-[11px] font-extrabold uppercase tracking-wide text-amber-300">
          Guía de campo
        </span>
      </div>

      <div className="flex flex-wrap gap-2">
        {TOPICS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTopic(item.id)}
            className={`rounded-xl border px-3.5 py-2.5 text-left transition ${
              topic === item.id
                ? 'border-amber-400 bg-amber-500/15 text-amber-100'
                : 'border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-600 hover:bg-slate-800'
            }`}
          >
            <div className="text-xs font-extrabold">{item.label}</div>
            <div className="mt-0.5 text-[10px] text-slate-400">{item.subtitle}</div>
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_390px]">
        <div className="min-w-0 space-y-2">
        <div className="relative h-[560px] min-h-[420px] overflow-hidden rounded-2xl border border-slate-800 bg-slate-950">
          <div ref={wrapRef} className="absolute inset-0">
            <canvas
              ref={canvasRef}
              className="h-full w-full touch-none select-none"
              style={{ cursor: 'default' }}
              onContextMenu={(event) => event.preventDefault()}
              onDoubleClick={() => setView(DEFAULT_VIEW)}
              onPointerDown={(event) => {
                const pos = pointerPos(event);
                const isTouch = event.pointerType === 'touch';
                if (isTouch) {
                  touchPointersRef.current.set(event.pointerId, pos);
                  if (touchPointersRef.current.size === 2) {
                    const [a, b] = Array.from(touchPointersRef.current.values());
                    pinchRef.current = { distance: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)), zoom: viewRef.current.zoom };
                    dragRef.current = null;
                    tapRef.current = null;
                    event.currentTarget.setPointerCapture(event.pointerId);
                    return;
                  }
                  tapRef.current = { x: pos.x, y: pos.y, time: performance.now() };
                }
                if (event.pointerType === 'mouse' && event.button !== 1 && event.button !== 2) return;
                dragRef.current = { x: pos.x, y: pos.y, yaw: view.yaw, pitch: view.pitch };
                event.currentTarget.setPointerCapture(event.pointerId);
              }}
              onPointerMove={(event) => {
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
                if (!drag) return;
                setView({
                  ...viewRef.current,
                  yaw: drag.yaw + (pos.x - drag.x) * 0.006,
                  pitch: Math.max(0.35, Math.min(1.32, drag.pitch - (pos.y - drag.y) * 0.004)),
                });
              }}
              onPointerUp={(event) => {
                if (event.pointerType === 'touch') {
                  touchPointersRef.current.delete(event.pointerId);
                  if (touchPointersRef.current.size < 2) pinchRef.current = null;
                  const tap = tapRef.current;
                  if (tap) {
                    const pos = pointerPos(event);
                    const now = performance.now();
                    if (Math.hypot(pos.x - tap.x, pos.y - tap.y) <= 8) {
                      const lastTap = lastTapRef.current;
                      if (lastTap && now - lastTap.time < 350 && Math.hypot(pos.x - lastTap.x, pos.y - lastTap.y) < 30) {
                        setView(DEFAULT_VIEW);
                        lastTapRef.current = null;
                      } else {
                        lastTapRef.current = { x: pos.x, y: pos.y, time: now };
                      }
                    }
                    tapRef.current = null;
                  }
                }
                if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
                dragRef.current = null;
              }}
              onPointerCancel={() => {
                touchPointersRef.current.clear();
                pinchRef.current = null;
                tapRef.current = null;
                dragRef.current = null;
              }}
              onWheel={(event) => {
                event.preventDefault();
                const factor = event.deltaY > 0 ? 0.9 : 1.1;
                setView((prev) => ({ ...prev, zoom: Math.max(0.45, Math.min(3, prev.zoom * factor)) }));
              }}
            />
          </div>

          <div className="pointer-events-none absolute left-3 top-3 flex flex-wrap gap-2">
            <span
              className={`rounded-lg border px-2.5 py-1.5 text-[10px] font-extrabold backdrop-blur ${
                topicOk
                  ? 'border-emerald-400/40 bg-emerald-500/15 text-emerald-300'
                  : 'border-rose-400/40 bg-rose-500/15 text-rose-300'
              }`}
            >
              {topic === 'barriers'
                ? barrierRef === 'rollers'
                  ? `Desde rodillos · ${barrierHeight} mm`
                  : `Desde suelo · ${barrierHeight} mm`
                : topic === 'muting'
                  ? `Altura ${mutingHeight} mm sobre ${barrierRef === 'rollers' ? 'rodillos' : 'suelo'} · ${loaded ? 'con carga' : 'pallet vacío'}`
                  : topic === 'mirror'
                    ? mirrorMode === 'diagonal'
                      ? 'Montaje diagonal'
                      : 'Montaje enfrentado'
                    : topic === 'loto'
                      ? `Consignación · paso ${Math.min(lotoStep + 1, LOTO_STEPS.length)}/${LOTO_STEPS.length}`
                      : teachEnable === 0
                        ? 'Teach · habilitación libre (paro)'
                        : teachEnable === 2
                          ? 'Teach · pulsado a fondo (paro)'
                          : teachSpeed <= 10
                            ? 'Teach · posición media · 10%'
                            : 'Teach · velocidad 100% no permitida'}
            </span>
          </div>

          {isConveyorTopic && (
            <div className="pointer-events-none absolute bottom-3 left-3 flex flex-wrap gap-2 text-[10px] font-bold text-slate-400">
              <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-cyan-400" /> Fotocélula / haz</span>
              <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-amber-400" /> Pallet / carga</span>
              <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-emerald-400" /> Correcto</span>
              <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/75 px-2 py-1 backdrop-blur"><i className="h-2 w-2 rounded-full bg-rose-400" /> Incorrecto</span>
            </div>
          )}
        </div>
        <div className="flex justify-end">
          <ViewerCameraControls
            className="w-full sm:w-auto"
            onZoomIn={() => setView((prev) => ({ ...prev, zoom: Math.min(3, prev.zoom * 1.15) }))}
            onZoomOut={() => setView((prev) => ({ ...prev, zoom: Math.max(0.45, prev.zoom / 1.15) }))}
            onRotateLeft={() => setView((prev) => ({ ...prev, yaw: prev.yaw - 0.25 }))}
            onRotateRight={() => setView((prev) => ({ ...prev, yaw: prev.yaw + 0.25 }))}
            onReset={() => setView(DEFAULT_VIEW)}
            presets={VIEW_PRESETS.map((preset) => ({
              label: preset.label,
              active:
                Math.abs(view.yaw - preset.view.yaw) < 0.01 &&
                Math.abs(view.pitch - preset.view.pitch) < 0.01 &&
                Math.abs(view.zoom - preset.view.zoom) < 0.01,
              onClick: () => setView(preset.view),
            }))}
          />
        </div>
          {canSimulate && (
            <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-950 p-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-[10px] font-extrabold uppercase tracking-widest text-sky-400">
                  <Play className="h-3.5 w-3.5" /> Simulación de paso
                </div>
                <span
                  className={`rounded-md px-2 py-0.5 text-[10px] font-extrabold ${
                    simFaulted
                      ? 'bg-rose-500/20 text-rose-300'
                      : simState === 'running'
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : simState === 'paused'
                          ? 'bg-amber-500/15 text-amber-300'
                          : 'bg-slate-800 text-slate-400'
                  }`}
                >
                  {simFaulted ? 'Fallo' : simState === 'running' ? 'En marcha' : simState === 'paused' ? 'Pausada' : 'Detenida'}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[9px] font-bold uppercase tracking-wide text-slate-500">Sentido</span>
                <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5">
                  <button type="button" onClick={() => setSimDirection('forward')} title="Avance del pallet" className={`min-h-[28px] rounded-md px-2 text-[10px] font-bold ${simDirection === 'forward' ? 'bg-sky-500 text-slate-950' : 'text-slate-300'}`}>→ Avance</button>
                  <button type="button" onClick={() => setSimDirection('reverse')} title="Marcha atrás" className={`min-h-[28px] rounded-md px-2 text-[10px] font-bold ${simDirection === 'reverse' ? 'bg-amber-500 text-slate-950' : 'text-slate-300'}`}>← Retroceso</button>
                </div>
                <span className="ml-auto text-[9px] font-bold uppercase tracking-wide text-slate-500">Velocidad</span>
                <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5">
                  {[0.5, 1, 2].map((speed) => (
                    <button key={speed} type="button" onClick={() => setSimSpeed(speed)} className={`min-h-[28px] rounded-md px-2 text-[10px] font-bold ${simSpeed === speed ? 'bg-sky-500 text-slate-950' : 'text-slate-300'}`}>{speed}×</button>
                  ))}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  onClick={toggleSimulation}
                  className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border px-3 text-[11px] font-extrabold transition ${
                    simState === 'running'
                      ? 'border-amber-500/40 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20'
                      : simFaulted
                        ? 'border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20'
                        : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20'
                  }`}
                >
                  {simState === 'running' ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                  {simState === 'running' ? 'Pausar' : simFaulted ? 'Reiniciar' : simState === 'paused' ? 'Reanudar' : 'Iniciar'}
                </button>
                <button
                  type="button"
                  onClick={stopSimulation}
                  disabled={simState === 'idle'}
                  className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 text-[11px] font-extrabold text-slate-300 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Square className="h-3.5 w-3.5" /> Detener
                </button>
                <button
                  type="button"
                  onClick={stepSimulation}
                  title="Avanza 100 mm y deja la simulación en pausa"
                  className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 text-[11px] font-extrabold text-slate-300 hover:bg-slate-800"
                >
                  <ChevronRight className="h-3.5 w-3.5" /> Paso
                </button>
                <button
                  type="button"
                  onClick={() => setShortPallet((value) => !value)}
                  title="Simula un pallet corto de 600 mm en lugar de 1200 mm"
                  className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border px-3 text-[11px] font-extrabold ${
                    shortPallet
                      ? 'border-amber-500/50 bg-amber-500/15 text-amber-300 hover:bg-amber-500/20'
                      : 'border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  Pallet corto
                </button>
                <button
                  type="button"
                  onClick={() => setFaultScenario((value) => (value === 'm2-first' ? 'none' : 'm2-first'))}
                  title="Arranca el pallet entre las dos fotocélulas para mostrar el fallo de Muting 2 primero"
                  className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border px-3 text-[11px] font-extrabold ${
                    faultScenario === 'm2-first'
                      ? 'border-rose-500/50 bg-rose-500/15 text-rose-300 hover:bg-rose-500/20'
                      : 'border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  Fallo M2 primero
                </button>
                {simState !== 'idle' && (
                  <span className="ml-auto font-mono-ind text-[10px] text-slate-500">{simProgress}%</span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[9px] font-bold uppercase tracking-wide text-slate-500">Cola de pallets</span>
                <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5">
                  {[1, 2, 3].map((count) => (
                    <button key={count} type="button" onClick={() => setQueueCount(count)} className={`min-h-[28px] rounded-md px-2 text-[10px] font-bold ${queueCount === count ? 'bg-sky-500 text-slate-950' : 'text-slate-300'}`}>{count}</button>
                  ))}
                </div>
                {queueCount > 1 && (
                  <span className="ml-auto rounded-md border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 text-[10px] font-bold text-sky-300">
                    Pallet {palletPass + 1} de {queueCount}
                  </span>
                )}
              </div>
              {topic === 'muting' && (
                <>
                  <div className="grid grid-cols-3 gap-1 text-center text-[9px] font-extrabold">
                    <span className={`rounded-md border px-1 py-1 ${mutingOk && simBeam1Cut ? 'border-sky-400/60 bg-sky-500/20 text-sky-200' : 'border-slate-800 bg-slate-950 text-slate-500'}`}>
                      1. Muting 1
                    </span>
                    <span className={`rounded-md border px-1 py-1 ${mutingOk && simBeam2Cut ? 'border-sky-400/60 bg-sky-500/20 text-sky-200' : 'border-slate-800 bg-slate-950 text-slate-500'}`}>
                      2. Muting 2
                    </span>
                    <span className={`rounded-md border px-1 py-1 ${mutingOk && simBarrierCut ? 'border-emerald-400/60 bg-emerald-500/20 text-emerald-200' : 'border-slate-800 bg-slate-950 text-slate-500'}`}>
                      3. Barrera
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-1 text-[10px]">
                    <span className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-slate-400">
                      Estado: <b className={mutingMachine.phase === 'fault' || mutingDemoFault ? 'text-rose-300' : mutingMachine.phase === 'active' ? 'text-emerald-300' : 'text-slate-200'}>{mutingStatusLabel}</b>
                    </span>
                    <span className="rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-slate-400">
                      Tiempo: <b className="font-mono-ind text-slate-200">{sequenceElapsedMs === null ? '—' : `${(sequenceElapsedMs / 1000).toFixed(1)} s`}</b>
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2 rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[10px]">
                    <span className="font-bold text-slate-400">Salida de seguridad</span>
                    <span className="inline-flex items-center gap-1.5">
                      <i className={`h-2 w-2 rounded-full ${mutingDisplayOssd ? 'bg-emerald-400 shadow-[0_0_8px_2px_rgba(52,211,153,0.55)]' : 'bg-rose-400 shadow-[0_0_8px_2px_rgba(251,113,133,0.55)]'}`} />
                      <b className={mutingDisplayOssd ? 'text-emerald-300' : 'text-rose-300'}>OSSD {mutingDisplayOssd ? 'ON' : 'OFF'}</b>
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2 text-[10px] leading-snug text-slate-500">
                    <span>Secuencia: 1.ª fotocélula → 2.ª fotocélula → barrera.</span>
                    <span className="whitespace-nowrap font-mono-ind">Timeout {MUTING_TIMEOUT_MS / 1000} s</span>
                  </div>
                  {mutingMachine.phase === 'fault' && (
                    <div className="rounded-lg border border-rose-500/50 bg-rose-500/10 p-2 text-[10px] font-bold leading-snug text-rose-200">
                      {mutingFaultLabel(mutingMachine.fault)}
                    </div>
                  )}
                  {mutingFaultDemo !== 'none' && (
                    <div className="rounded-lg border border-rose-500/50 bg-rose-500/10 p-2 text-[10px] font-bold leading-snug text-rose-200">
                      {MUTING_FAULT_DEMO_LABEL[mutingFaultDemo]}
                    </div>
                  )}
                </>
              )}
              {simMutingActive && (
                <div className="flex items-center gap-1.5 rounded-lg border border-white/30 bg-white/10 px-2 py-1 text-[10px] font-extrabold text-white">
                  <i className="h-2 w-2 animate-pulse rounded-full bg-white shadow-[0_0_12px_3px_rgba(255,255,255,0.9)]" />
                  {mutingFaultDemo === 'empty'
                    ? 'MUTING INDEBIDO · pallet vacío detectado'
                    : 'MUTING ACTIVO · carga detectada antes de la barrera'}
                </div>
              )}
              <p className="text-[10px] leading-snug text-slate-500">
                {simState === 'idle'
                  ? 'Pulsa Iniciar para ver el pallet pasar bajo la barrera.'
                  : simFaulted
                    ? 'Simulación detenida por fallo. Reinicia o pulsa Detener para volver a la vista fija.'
                    : simState === 'paused'
                      ? 'Pausada. Puedes ajustar los valores y reanudar o detener.'
                      : topic === 'muting'
                        ? 'Puedes ajustar altura, referencia o carga mientras se mueve.'
                        : 'Puedes ajustar altura o referencia mientras se mueve.'}
              </p>
            </div>
          )}

        </div>

        <aside className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900 p-4">
          <div>
            <div className="text-[10px] font-extrabold uppercase tracking-widest text-amber-400">Consejo de montaje</div>
            <h2 className="mt-1 text-lg font-black text-white">{currentTopic.label}</h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">{currentTopic.subtitle}.</p>
          </div>

          {isConveyorTopic && (
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
              <div className="mb-1.5 text-[10px] font-extrabold uppercase tracking-widest text-sky-400">Capas</div>
              <div className="flex flex-wrap gap-1.5">
                {LAYER_OPTIONS.map((layer) => (
                  <button
                    key={layer.id}
                    type="button"
                    onClick={() => setLayers((prev) => ({ ...prev, [layer.id]: !prev[layer.id] }))}
                    className={`min-h-[28px] rounded-lg border px-2.5 text-[10px] font-bold ${
                      layers[layer.id]
                        ? 'border-sky-400/50 bg-sky-500/15 text-sky-300'
                        : 'border-slate-700 bg-slate-900 text-slate-500'
                    }`}
                  >
                    {layer.label}
                  </button>
                ))}
              </div>
            </div>
          )}


          {topic === 'barriers' && (
            <>
              <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950 p-3">
                <div className="flex items-center justify-between text-[11px] font-bold text-slate-300">
                  <span>Altura del hueco inferior</span>
                  <span className="font-mono-ind text-amber-300">{barrierHeight} mm</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={600}
                  step={10}
                  value={barrierHeight}
                  onChange={(e) => setBarrierHeight(Number(e.target.value))}
                  className="w-full accent-amber-400"
                />
                <div className="flex flex-wrap gap-1.5">
                  <button type="button" onClick={() => setBarrierHeight(150)} className="min-h-[32px] rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 text-[10px] font-bold text-rose-300 hover:bg-rose-500/20">150 mm</button>
                  <button type="button" onClick={() => setBarrierHeight(200)} className="min-h-[32px] rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 text-[10px] font-bold text-emerald-300 hover:bg-emerald-500/20">200 mm</button>
                  <button type="button" onClick={() => setBarrierHeight(300)} className="min-h-[32px] rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 text-[10px] font-bold text-rose-300 hover:bg-rose-500/20">300 mm</button>
                </div>
                <div className="text-[10px] leading-snug text-slate-500">
                  Válido: <b className="text-slate-300">165–200 mm</b>. Pallet vacío: 130–165 mm.
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Referencia</span>
                  <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5">
                    <button type="button" onClick={() => setBarrierRef('floor')} className={`min-h-[30px] rounded-md px-2.5 text-[10px] font-bold ${barrierRef === 'floor' ? 'bg-amber-500 text-slate-950' : 'text-slate-300'}`}>Suelo</button>
                    <button type="button" onClick={() => setBarrierRef('rollers')} className={`min-h-[30px] rounded-md px-2.5 text-[10px] font-bold ${barrierRef === 'rollers' ? 'bg-amber-500 text-slate-950' : 'text-slate-300'}`}>Rodillos</button>
                  </div>
                </div>
              </div>
              <div className={`rounded-xl border p-3 text-xs ${barrierOk ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200' : 'border-rose-500/40 bg-rose-500/10 text-rose-200'}`}>
                <div className="flex items-center gap-2 font-extrabold">
                  {barrierOk ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
                  {barrierOk ? `Correcto: hueco de ${barrierHeight} mm` : `No cumple: hueco de ${barrierHeight} mm`}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed opacity-90">
                  {barrierLow
                    ? 'Hueco inferior a 165 mm: el pallet vacío (130–165 mm) puede cortar o golpear la barrera.'
                    : barrierOk
                      ? 'La barrera fotoeléctrica deja un hueco válido entre 165 y 200 mm. Comprueba emisor y receptor y también los extremos.'
                      : 'El hueco inferior supera los 200 mm. Una persona podría acceder por debajo y la barrera no protege.'}
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-[11px] leading-relaxed text-slate-400">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-slate-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Cómo comprobarlo</div>
                Con <b className="text-slate-200">Suelo</b>, el pallet se muestra apoyado en el suelo y se oculta el conveyor; con <b className="text-slate-200">Rodillos</b>, se muestra sobre el conveyor. Mide con cinta desde la referencia elegida hasta el borde inferior de la barrera fotoeléctrica. El hueco debe quedar entre <b className="text-slate-200">165 y 200 mm</b>: por debajo de 165 mm el pallet vacío (130–165 mm) golpea la barrera; por encima de 200 mm queda un acceso inseguro.
              </div>
            </>
          )}

          {topic === 'muting' && (
            <>
              <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950 p-3">
                <div className="flex items-center justify-between text-[11px] font-bold text-slate-300">
                  <span>Altura de las fotocélulas</span>
                  <span className="font-mono-ind text-amber-300">{mutingHeight} mm</span>
                </div>
                <input
                  type="range"
                  min={100}
                  max={700}
                  step={10}
                  value={mutingHeight}
                  onChange={(e) => setMutingHeight(Number(e.target.value))}
                  className="w-full accent-amber-400"
                />
                <div className="flex items-center justify-between gap-2 text-[10px]">
                  <span className="text-slate-500">Sobre la parte superior del pallet</span>
                  <span className={`font-bold ${mutingOk ? 'text-emerald-300' : 'text-rose-300'}`}>
                    {mutingHeight <= 150 ? 'Por debajo del pallet' : `${mutingHeight - 150} mm`}
                  </span>
                </div>
                <div className="text-[10px] leading-snug text-slate-500">
                  Correcto: <b className="text-slate-300">50–100 mm</b> por encima del pallet.
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Pallet</span>
                  <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5">
                    <button type="button" onClick={() => setLoaded(false)} className={`min-h-[30px] rounded-md px-2.5 text-[10px] font-bold ${!loaded ? 'bg-sky-500 text-slate-950' : 'text-slate-300'}`}>Vacío</button>
                    <button type="button" onClick={() => setLoaded(true)} className={`min-h-[30px] rounded-md px-2.5 text-[10px] font-bold ${loaded ? 'bg-amber-500 text-slate-950' : 'text-slate-300'}`}>Con carga</button>
                  </div>
                  <button type="button" onClick={() => setMutingHeight(225)} className="min-h-[30px] rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 text-[10px] font-bold text-emerald-300 hover:bg-emerald-500/20">Altura correcta</button>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Referencia</span>
                  <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5">
                    <button type="button" onClick={() => setBarrierRef('floor')} className={`min-h-[30px] rounded-md px-2.5 text-[10px] font-bold ${barrierRef === 'floor' ? 'bg-amber-500 text-slate-950' : 'text-slate-300'}`}>Suelo</button>
                    <button type="button" onClick={() => setBarrierRef('rollers')} className={`min-h-[30px] rounded-md px-2.5 text-[10px] font-bold ${barrierRef === 'rollers' ? 'bg-amber-500 text-slate-950' : 'text-slate-300'}`}>Rodillos</button>
                  </div>
                </div>
              </div>
              <div className={`rounded-xl border p-3 text-xs ${mutingOk ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200' : 'border-rose-500/40 bg-rose-500/10 text-rose-200'}`}>
                <div className="flex items-center gap-2 font-extrabold">
                  {mutingOk ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
                  {mutingBelowPallet ? 'Por debajo del pallet' : mutingLow ? 'Demasiado cerca del pallet' : mutingHigh ? 'Demasiado alta' : 'Altura correcta'}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed opacity-90">
                  {mutingBelowPallet
                    ? 'El haz queda por debajo de la parte superior del pallet (150 mm): el pallet vacío lo corta y el muting se activa sin carga.'
                    : mutingLow
                      ? 'El haz queda a menos de 50 mm sobre la parte superior del pallet; debe estar entre 50 y 100 mm por encima.'
                      : mutingHigh
                        ? 'El haz queda a más de 100 mm sobre la parte superior del pallet; puede no detectar correctamente la carga.'
                        : loaded
                          ? 'Con carga, el haz queda cortado y el muting se activa.'
                          : 'Con el pallet vacío, el haz queda libre: el muting no se activa.'}
                </p>
              </div>
              <div className="rounded-xl border border-sky-500/20 bg-sky-500/5 p-3 text-[11px] leading-relaxed text-slate-300">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-sky-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Montaje</div>
                Barrera fotoeléctrica (emisor/receptor) entre los postes. La altura de las fotocélulas se mide desde la <b className="text-slate-100">misma referencia</b> que la barrera: <b className="text-slate-100">Suelo</b> (sin conveyor) o <b className="text-slate-100">Rodillos</b> (con conveyor). Dos fotocélulas <b className="text-slate-100">una al lado de la otra</b> en el lateral cercano (Muting 1 a 400 mm y Muting 2 a 200 mm antes de la barrera) y dos espejos en el lateral opuesto. Muting 1 apunta al espejo de Muting 2 y viceversa, formando <b className="text-slate-100">haces cruzados</b>. La secuencia debe ser <b className="text-slate-100">Muting 1 → Muting 2 → barrera</b>, sin dejar de cortar las anteriores; la baliza blanca del emisor se enciende al completarse.
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-[11px] leading-relaxed text-slate-400">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-slate-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Cómo comprobarlo</div>
                Ajusta las fotocélulas <b className="text-slate-200">justo por encima del pallet vacío</b>. Pasa un pallet vacío: no debe activar el muting. Pasa uno cargado: sí debe activarlo. Prueba ambos casos.
              </div>
              <div className="grid grid-cols-2 gap-2 text-[10px] leading-snug">
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-2.5 text-emerald-100">
                  <div className="mb-1 font-extrabold uppercase tracking-wide text-emerald-200">Sí puede</div>
                  Solo con carga real que corta Muting 1 → Muting 2 → barrera, dentro de 10 s, sin persona en la zona y con OSSD y baliza coherentes.
                </div>
                <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-2.5 text-rose-100">
                  <div className="mb-1 font-extrabold uppercase tracking-wide text-rose-200">No puede</div>
                  Con pallet vacío, secuencia 2 → 1, liberar antes de tiempo, timeout, persona en la zona o altura fuera de rango.
                </div>
              </div>
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-[11px] font-extrabold uppercase tracking-wide text-rose-200">
                    Escena de fallos
                  </div>
                  {mutingFaultDemo !== 'none' && (
                    <button
                      type="button"
                      onClick={clearMutingDemoFault}
                      className="min-h-[28px] rounded-md border border-slate-600 bg-slate-900 px-2 text-[10px] font-bold text-slate-300 hover:bg-slate-800"
                    >
                      Salir del fallo
                    </button>
                  )}
                </div>
                <div className="grid grid-cols-3 gap-1.5">
                  {([
                    ['empty', 'Pallet vacío'],
                    ['timeout', 'Timeout'],
                    ['person', 'Persona'],
                  ] as const).map(([kind, label]) => (
                    <button
                      key={kind}
                      type="button"
                      onClick={() => applyMutingDemoFault(kind)}
                      className={`min-h-[38px] rounded-lg border px-2 text-[10px] font-bold ${
                        mutingFaultDemo === kind
                          ? 'border-rose-400 bg-rose-500/20 text-rose-100'
                          : 'border-rose-500/30 bg-slate-950 text-rose-200 hover:bg-rose-500/10'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {mutingFaultDemo !== 'none' ? (
                  <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2 text-[10px] font-bold leading-snug text-rose-100">
                    {MUTING_FAULT_DEMO_LABEL[mutingFaultDemo]}
                    {mutingFaultDemo === 'empty' && (
                      <span className="mt-1 block font-normal text-rose-200/80">
                        Aquí la salida OSSD sigue ON: el peligro es que el muting está activo sin una carga real. Debe corregirse el montaje o la lógica.
                      </span>
                    )}
                  </div>
                ) : (
                  <div className="text-[10px] leading-snug text-slate-400">
                    Prueba cada fallo y compara la salida OSSD. La secuencia 2 → 1 se prueba con <b className="text-slate-200">Fallo M2 primero</b>.
                  </div>
                )}
                <div className="flex flex-wrap gap-2 text-[9px] leading-snug text-rose-200/80">
                  <span><b>IEC 62046</b></span>
                  <span><b>IEC 61496</b></span>
                  <span><b>ISO 13849-1</b></span>
                </div>
              </div>
            </>
          )}

          {topic === 'mirror' && (
            <>
              <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950 p-3">
                <div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Orientación del haz</div>
                <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5">
                  <button type="button" onClick={() => setMirrorMode('diagonal')} className={`min-h-[34px] flex-1 rounded-md px-2.5 text-[11px] font-bold ${mirrorMode === 'diagonal' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300'}`}>Diagonal (correcta)</button>
                  <button type="button" onClick={() => setMirrorMode('opposed')} className={`min-h-[34px] flex-1 rounded-md px-2.5 text-[11px] font-bold ${mirrorMode === 'opposed' ? 'bg-rose-500 text-white' : 'text-slate-300'}`}>Enfrentadas</button>
                </div>
              </div>
              <div className={`rounded-xl border p-3 text-xs ${mirrorOk ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200' : 'border-rose-500/40 bg-rose-500/10 text-rose-200'}`}>
                <div className="flex items-center gap-2 font-extrabold">
                  {mirrorOk ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
                  {mirrorOk ? 'Montaje en diagonal: detecta la tabla superior' : 'Enfrentadas: puede pasar entre los tacos'}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed opacity-90">
                  {mirrorOk
                    ? 'Fotocélula a unos 50 mm sobre la parte superior del pallet en un lado y espejo justo por encima de la tangente de los rodillos en el opuesto: el haz cruza la tabla superior y detecta el pallet.'
                    : 'Con emisor y receptor enfrentados a media altura, el haz puede colarse entre los tacos y no detectar el pallet.'}
                </p>
              </div>
              <div className="rounded-xl border border-sky-500/20 bg-sky-500/5 p-3 text-[11px] leading-relaxed text-slate-300">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-sky-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Montaje</div>
                Soportes laterales del transportador. La fotocélula va a unos <b className="text-slate-100">50 mm sobre la parte superior del pallet</b> y el espejo justo por encima de la <b className="text-slate-100">tangente de los rodillos</b>; el soporte tiene un <b className="text-slate-100">ajuste máximo de 300 mm</b>.
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-[11px] leading-relaxed text-slate-400">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-slate-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Cómo comprobarlo</div>
                La fotocélula debe ir <b className="text-slate-200">por encima del pallet</b> en un lado y el espejo <b className="text-slate-200">justo por encima de la tangente de los rodillos</b> en el lado opuesto. Comprueba con un pallet real que el haz se corta en la tabla superior y no pasa por el hueco entre tacos.
              </div>
            </>
          )}

          {topic === 'loto' && (
            <>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-[10px] font-extrabold uppercase tracking-wide text-amber-300">
                    Paso {lotoStep + 1} de {LOTO_STEPS.length}
                  </div>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => setLotoStep((step) => Math.max(0, step - 1))}
                      disabled={lotoStep === 0}
                      className="min-h-[30px] rounded-md border border-slate-600 bg-slate-900 px-2 text-[10px] font-bold text-slate-300 disabled:opacity-40"
                    >
                      Anterior
                    </button>
                    <button
                      type="button"
                      onClick={() => setLotoStep((step) => Math.min(LOTO_STEPS.length - 1, step + 1))}
                      disabled={lotoStep === LOTO_STEPS.length - 1}
                      className="min-h-[30px] rounded-md border border-amber-500/40 bg-amber-500/10 px-2 text-[10px] font-bold text-amber-300 disabled:opacity-40"
                    >
                      Siguiente
                    </button>
                  </div>
                </div>
                <div className="text-sm font-extrabold text-white">{LOTO_STEPS[lotoStep].title}</div>
                <p className="text-xs leading-relaxed text-slate-300">{LOTO_STEPS[lotoStep].detail}</p>
                <div className="space-y-1">
                  {LOTO_STEPS.map((item, index) => (
                    <button
                      key={item.title}
                      type="button"
                      onClick={() => setLotoStep(index)}
                      className={`flex w-full items-start gap-2 rounded-lg border px-2 py-1.5 text-left text-[10px] ${
                        index === lotoStep
                          ? 'border-amber-400/50 bg-amber-500/10 text-amber-100'
                          : index < lotoStep
                            ? 'border-emerald-500/30 bg-emerald-500/5 text-emerald-200'
                            : 'border-slate-800 bg-slate-950 text-slate-400'
                      }`}
                    >
                      <span className="mt-[1px] font-mono-ind">{index < lotoStep ? '✓' : index === lotoStep ? '●' : '○'}</span>
                      <span>{item.title}</span>
                    </button>
                  ))}
                </div>
              </div>
              <div className="rounded-xl border border-sky-500/20 bg-sky-500/5 p-3 text-[11px] leading-relaxed text-slate-300">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-sky-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Cuatro energías, una sola regla</div>
                Aísla y verifica <b className="text-slate-100">eléctrico, neumático, gravedad y acumuladores</b>. No basta con cortar el seccionador: el aire atrapado, la carga suspendida o un acumulador pueden seguir siendo peligrosos. Un candado sin tarjeta no identifica quién trabaja; una tarjeta sin candado no impide un rearranque.
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-[11px] leading-relaxed text-slate-400">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-slate-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Referencias</div>
                <b>ISO 14118</b> · procedimiento LOTO del centro · en EE. UU., <b>OSHA 1910.147</b>. La retirada debe ser ordenada y comprobar que no queda nadie en la zona.
              </div>
            </>
          )}

          {topic === 'teach' && (
            <>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 space-y-2">
                <div className="text-[10px] font-extrabold uppercase tracking-wide text-amber-300">Habilitación de 3 posiciones</div>
                <div className="grid grid-cols-3 gap-1.5">
                  {([
                    [0, 'Soltar'],
                    [1, 'Posición media'],
                    [2, 'A fondo'],
                  ] as const).map(([position, label]) => (
                    <button
                      key={position}
                      type="button"
                      onClick={() => setTeachEnable(position)}
                      className={`min-h-[40px] rounded-lg border px-2 text-[10px] font-bold ${
                        teachEnable === position
                          ? position === 1
                            ? 'border-emerald-400/60 bg-emerald-500/15 text-emerald-200'
                            : 'border-rose-400/60 bg-rose-500/15 text-rose-200'
                          : 'border-slate-700 bg-slate-900 text-slate-300'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <p className="text-[10px] leading-snug text-slate-400">
                  Solo la <b className="text-slate-200">posición media</b> habilita el movimiento. Al soltar o apretar a fondo, el robot debe parar.
                </p>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Velocidad</span>
                  <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5">
                    {[10, 100].map((speed) => (
                      <button
                        key={speed}
                        type="button"
                        onClick={() => setTeachSpeed(speed)}
                        className={`min-h-[30px] rounded-md px-2.5 text-[10px] font-bold ${teachSpeed === speed ? 'bg-sky-500 text-slate-950' : 'text-slate-300'}`}
                      >
                        {speed}%
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              <div className={`rounded-xl border p-3 text-xs ${teachEnable === 1 && teachSpeed <= 10 ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200' : 'border-rose-500/40 bg-rose-500/10 text-rose-200'}`}>
                <div className="flex items-center gap-2 font-extrabold">
                  {teachEnable === 1 && teachSpeed <= 10 ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
                  {teachEnable === 0
                    ? 'Robot no habilitado: habilitación libre.'
                    : teachEnable === 2
                      ? 'Robot no habilitado: pulsado a fondo.'
                      : teachSpeed > 10
                        ? 'Velocidad no permitida en modo teach.'
                        : 'Habilitado en posición media a velocidad reducida.'}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed opacity-90">
                  {teachEnable === 1 && teachSpeed <= 10
                    ? 'Cumple: dispositivo de habilitación en posición media y velocidad de teach (10%).'
                    : 'No cumple: el robot no debe moverse con el dispositivo suelto, pulsado a fondo o a velocidad de producción.'}
                </p>
              </div>
              <div className="rounded-xl border border-sky-500/20 bg-sky-500/5 p-3 text-[11px] leading-relaxed text-slate-300">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-sky-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Qué se permite y qué no</div>
                En teach se permite la marcha lenta con el dispositivo en posición media y el pulsador de habilitación activo. No se permite la velocidad de producción, el movimiento con el dispositivo suelto o a fondo, ni que el robot rearranque al soltar y volver a pulsar sin una acción consciente.
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-[11px] leading-relaxed text-slate-400">
                <div className="mb-1 flex items-center gap-1.5 font-extrabold text-slate-200"><Info className="h-3.5 w-3.5 text-sky-400" /> Referencias</div>
                <b>ISO 10218-1/-2</b> · <b>ISO/TS 15066</b> si la aplicación es colaborativa. Comprueba la velocidad real y la distancia de seguridad con el robot en movimiento.
              </div>
            </>
          )}

          <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-[11px] leading-relaxed text-amber-100/80">
            <div className="mb-1 flex items-center gap-1.5 font-extrabold text-amber-200"><ShieldCheck className="h-3.5 w-3.5" /> Regla de oro</div>
            Antes de dar por buena una protección: párate a mirar el hueco, prueba con pallet vacío y cargado y comprueba que el dispositivo actúa cuando debe y NO cuando no debe.
          </div>
        </aside>
      </div>

      <section className="rounded-2xl border border-slate-800 bg-slate-900 p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-2 text-sm font-extrabold text-white">
              <ShieldCheck className="h-4 w-4 text-emerald-400" /> Checklist de puesta en marcha segura
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Antes de dar por buena una instalación, comprueba y documenta cada punto.
            </p>
          </div>
          <span className={`rounded-lg border px-2.5 py-1 text-[11px] font-extrabold ${safetyCheckedCount === SAFETY_CHECKS.length ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' : 'border-amber-500/40 bg-amber-500/10 text-amber-300'}`}>
            {safetyCheckedCount}/{SAFETY_CHECKS.length} comprobados
          </span>
        </div>
        <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
          {SAFETY_CHECKS.map((item) => (
            <label
              key={item.id}
              className={`flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-xs leading-snug transition ${
                safetyChecks[item.id]
                  ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-100'
                  : 'border-slate-800 bg-slate-950 text-slate-300 hover:border-slate-700'
              }`}
            >
              <input
                type="checkbox"
                checked={Boolean(safetyChecks[item.id])}
                onChange={(e) =>
                  setSafetyChecks((prev) => ({ ...prev, [item.id]: e.target.checked }))
                }
                className="mt-0.5 h-4 w-4 shrink-0 accent-emerald-500"
              />
              <span>{item.label}</span>
            </label>
          ))}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
          <span>
            Referencias: <b className="text-slate-300">ISO 12100</b>, <b className="text-slate-300">ISO 13849-2</b> y procedimiento interno de validación.
          </span>
          <button
            type="button"
            onClick={() => setSafetyChecks({})}
            className="min-h-[32px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-[11px] font-bold text-slate-300 hover:bg-slate-800"
          >
            Limpiar checklist
          </button>
        </div>
        {safetyCheckedCount === SAFETY_CHECKS.length && (
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs font-bold text-emerald-200">
            Checklist completo. Falta registrar la fecha, la persona que valida y las pruebas realizadas.
          </div>
        )}
      </section>

      <div className="px-1 text-[11px] leading-relaxed text-slate-500">
        También puedes consultar la sección <b className="text-slate-300">Layout 3D</b> para ver los elementos reales del proyecto en su posición y probar sus señales.
        Los ejemplos son orientativos: la solución final debe salir del análisis de riesgos y de la normativa vigente aplicable.
      </div>
    </div>
  );
}
