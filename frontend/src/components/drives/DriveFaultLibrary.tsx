import { useDeferredValue, useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileText,
  HelpCircle,
  Plus,
  Search,
  ShieldAlert,
  Trash2,
  Wrench,
  X,
} from 'lucide-react';
import { api } from '../../api/client';
import { SearchableSelect } from '../common/SearchableSelect';
import { useUiStore } from '../../store/stores';
import type {
  DriveAsset,
  DriveCategory,
  DriveFaultEntry,
  DriveFaultEventType,
  DriveFaultIntervention,
  DriveFaultMeta,
  DriveVendor,
} from '../../types';

type Props = {
  projectId: number | null;
  drives: DriveAsset[];
};

const VENDOR_LABEL: Record<string, string> = {
  siemens: 'Siemens',
  omron: 'Omron',
  lenze: 'Lenze',
};

const EVENT_META: Record<DriveFaultEventType, { label: string; cls: string }> = {
  fault: { label: 'Fallo', cls: 'border-rose-500/40 bg-rose-500/15 text-rose-200' },
  warning: { label: 'Aviso', cls: 'border-amber-500/40 bg-amber-500/15 text-amber-200' },
  symptom: { label: 'Síntoma', cls: 'border-sky-500/40 bg-sky-500/15 text-sky-200' },
};

function EventBadge({ eventType }: { eventType: DriveFaultEventType }) {
  const meta = EVENT_META[eventType] ?? EVENT_META.fault;
  return (
    <span className={`rounded-md border px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide ${meta.cls}`}>
      {meta.label}
    </span>
  );
}

function SourceBadge({ fault }: { fault: DriveFaultEntry }) {
  if (fault.source_kind === 'field' || !fault.source_url) {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-[10px] font-bold text-slate-400">
        <BookOpen className="h-3 w-3" /> Guía de campo
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-sky-500/30 bg-sky-500/10 px-1.5 py-0.5 text-[10px] font-bold text-sky-300">
      <BookOpen className="h-3 w-3" /> {fault.source_version || 'Manual'}
    </span>
  );
}

function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: React.ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex items-start justify-center overflow-y-auto bg-black/75 p-3 sm:p-6"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div
        className={`w-full ${wide ? 'max-w-4xl' : 'max-w-2xl'} my-4 rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl`}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 p-4 sm:p-5">
          <h2 className="text-base sm:text-lg font-extrabold text-white">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar"
            title="Cerrar (Esc)"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="p-4 sm:p-5">{children}</div>
      </div>
    </div>,
    document.body,
  );
}

function FaultDetailModal({
  fault,
  onClose,
  onAddToReport,
}: {
  fault: DriveFaultEntry;
  onClose: () => void;
  onAddToReport: () => void;
}) {
  return (
    <Modal title={`${fault.code} · ${fault.title}`} onClose={onClose} wide>
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <EventBadge eventType={fault.event_type} />
          <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] font-bold text-slate-300">
            {VENDOR_LABEL[fault.vendor] ?? fault.vendor}
          </span>
          <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] font-bold text-slate-300">
            {fault.families.join(' / ')}
          </span>
          <SourceBadge fault={fault} />
          <span className="ml-auto text-[10px] text-slate-500">Revisado: {fault.reviewed_at}</span>
        </div>

        <p className="text-sm leading-relaxed text-slate-300">{fault.meaning}</p>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <InfoList title="Causas posibles" icon={<AlertTriangle className="h-4 w-4 text-amber-400" />} items={fault.causes} tone="text-amber-200" />
          <InfoList title="Comprobaciones" icon={<Wrench className="h-4 w-4 text-sky-400" />} items={fault.checks} tone="text-sky-200" />
          <InfoList title="Resolución recomendada" icon={<CheckCircle2 className="h-4 w-4 text-emerald-400" />} items={fault.resolution} tone="text-emerald-200" />
          <InfoList title="Seguridad" icon={<ShieldAlert className="h-4 w-4 text-rose-400" />} items={fault.safety} tone="text-rose-200" />
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-xs">
          <div className="mb-1 font-extrabold uppercase tracking-wide text-slate-400">Fuente</div>
          <div className="text-slate-200">{fault.source_title || 'Guía de campo SignalCopilot'}</div>
          <div className="mt-1 text-[11px] text-slate-500">
            {fault.source_version ? `Versión ${fault.source_version} · ` : ''}
            {fault.source_section || 'Sin sección'} · Revisado {fault.reviewed_at}
          </div>
          {fault.source_url && (
            <a
              href={fault.source_url}
              target="_blank"
              rel="noreferrer"
              className="mt-2 inline-flex items-center gap-1.5 font-bold text-sky-300 hover:text-sky-200"
            >
              Abrir manual del fabricante <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-4">
          <p className="text-[11px] text-slate-500">
            Ficha orientativa. Verifica siempre el manual y las medidas de seguridad antes de intervenir.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={onClose}
              className="min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-bold text-slate-200 hover:bg-slate-800"
            >
              Cerrar
            </button>
            <button
              type="button"
              onClick={onAddToReport}
              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 text-xs font-extrabold text-emerald-200 hover:bg-emerald-500/25"
            >
              <Plus className="h-3.5 w-3.5" /> Añadir al informe PEM
            </button>
          </div>
        </div>
      </div>
    </Modal>
  );
}

function InfoList({
  title,
  icon,
  items,
  tone,
}: {
  title: string;
  icon: React.ReactNode;
  items: string[];
  tone: string;
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
      <div className="mb-2 flex items-center gap-1.5 text-[11px] font-extrabold uppercase tracking-wide text-slate-300">
        {icon}
        {title}
      </div>
      <ul className="space-y-1.5 text-xs text-slate-400">
        {items.length ? (
          items.map((item, index) => (
            <li key={index} className={`flex gap-2 leading-relaxed ${tone}`}>
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-current opacity-70" />
              <span className="text-slate-300">{item}</span>
            </li>
          ))
        ) : (
          <li>Sin datos.</li>
        )}
      </ul>
    </div>
  );
}

function AddToReportModal({
  fault,
  projectId,
  drives,
  onClose,
  onCreated,
}: {
  fault: DriveFaultEntry;
  projectId: number | null;
  drives: DriveAsset[];
  onClose: () => void;
  onCreated: () => void;
}) {
  const { showToast, technicianName } = useUiStore();
  const defaultDrive = drives.find((drive) => drive.vendor === fault.vendor)?.id ?? null;
  const [driveId, setDriveId] = useState<number | null>(defaultDrive);
  const [selectedChecks, setSelectedChecks] = useState<Set<number>>(() => new Set());
  const [resolution, setResolution] = useState(fault.resolution.join('\n'));
  const [notes, setNotes] = useState('');
  const [technician, setTechnician] = useState(technicianName || '');
  const [resolved, setResolved] = useState(true);
  const [saving, setSaving] = useState(false);

  const toggleCheck = (index: number) => {
    setSelectedChecks((previous) => {
      const next = new Set(previous);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!projectId) {
      showToast('Selecciona un proyecto para guardar el diagnóstico', 'warn');
      return;
    }
    setSaving(true);
    try {
      await api.createDriveIntervention(projectId, {
        drive_id: driveId,
        fault_id: fault.id,
        checks: fault.checks.filter((_, index) => selectedChecks.has(index)),
        resolution,
        notes,
        technician,
        resolved,
      });
      showToast(`Diagnóstico ${fault.code} añadido al informe PEM`, 'ok');
      onCreated();
      onClose();
    } catch (error) {
      showToast(`No se pudo guardar el diagnóstico: ${(error as Error).message}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal title={`Añadir ${fault.code} al informe PEM`} onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-4">
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
          <div className="text-sm font-extrabold text-white">{fault.title}</div>
          <div className="mt-1 text-xs text-slate-400">{fault.meaning}</div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="space-y-1.5 text-xs font-bold text-slate-300">
            Variador / servo vinculado
            <select
              value={driveId ?? ''}
              onChange={(event) => setDriveId(event.target.value ? Number(event.target.value) : null)}
              className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100"
            >
              <option value="">Sin vincular</option>
              {drives.map((drive) => (
                <option key={drive.id} value={drive.id}>
                  {drive.tag} · {drive.name || drive.model || 'Equipo'}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-1.5 text-xs font-bold text-slate-300">
            Técnico
            <input
              value={technician}
              onChange={(event) => setTechnician(event.target.value)}
              className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100"
              placeholder="Nombre del técnico"
            />
          </label>
        </div>

        <div>
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-extrabold uppercase tracking-wide text-slate-300">
              Comprobaciones realizadas
            </div>
            <div className="flex gap-1.5">
              <button
                type="button"
                onClick={() => setSelectedChecks(new Set(fault.checks.map((_, index) => index)))}
                className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[10px] font-bold text-slate-300"
              >
                Marcar todas
              </button>
              <button
                type="button"
                onClick={() => setSelectedChecks(new Set())}
                className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[10px] font-bold text-slate-300"
              >
                Quitar todas
              </button>
            </div>
          </div>
          <div className="space-y-1.5 rounded-xl border border-slate-800 bg-slate-950 p-3">
            {fault.checks.map((check, index) => (
              <label key={index} className="flex cursor-pointer items-start gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={selectedChecks.has(index)}
                  onChange={() => toggleCheck(index)}
                  className="mt-0.5 h-4 w-4 rounded border-slate-600 bg-slate-950 accent-sky-500"
                />
                <span>{check}</span>
              </label>
            ))}
          </div>
        </div>

        <label className="block space-y-1.5 text-xs font-bold text-slate-300">
          Resolución aplicada
          <textarea
            value={resolution}
            onChange={(event) => setResolution(event.target.value)}
            rows={4}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
          />
        </label>

        <label className="block space-y-1.5 text-xs font-bold text-slate-300">
          Notas de campo
          <textarea
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
            rows={2}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            placeholder="Observaciones, contexto o pendientes..."
          />
        </label>

        <label className="flex items-center gap-2 text-xs font-bold text-slate-300">
          <input
            type="checkbox"
            checked={resolved}
            onChange={(event) => setResolved(event.target.checked)}
            className="h-4 w-4 rounded border-slate-600 bg-slate-950 accent-sky-500"
          />
          Marcar como resuelto
        </label>

        <div className="flex justify-end gap-2 border-t border-slate-800 pt-4">
          <button
            type="button"
            onClick={onClose}
            className="min-h-[38px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-bold text-slate-200 hover:bg-slate-800"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={saving || !projectId}
            className="min-h-[38px] rounded-lg bg-emerald-500 px-4 text-xs font-extrabold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            {saving ? 'Guardando...' : 'Añadir al informe PEM'}
          </button>
        </div>
      </form>
    </Modal>
  );
}

type GuidedAnswers = {
  vendor: string;
  category: string;
  motorRotates: string;
  when: string;
  safety: string;
};

const GUIDED_KEYWORDS: Record<string, string[]> = {
  motorNo: ['no gira', 'freno', 'motor bloqueado', 'atasco', 'no arranca'],
  motorSometimes: ['intermitente', 'sobrecarga', 'térmico', 'motor caliente'],
  start: ['arranque', 'aceleración', 'arranque', 'par', 'sobrecorriente'],
  stop: ['deceleración', 'frenado', 'sobretensión', 'inercia', 'regeneración'],
  running: ['constante', 'sobrecarga', 'térmico', 'motor caliente', 'velocidad'],
  disable: ['enable', 'freno', 'eje cae', 'vertical', 'desconexión'],
  safety: ['STO', 'seguridad', 'emergencia', 'parada segura'],
};

function scoreGuidedFault(fault: DriveFaultEntry, answers: GuidedAnswers): number {
  const hay = [
    fault.code,
    fault.title,
    fault.meaning,
    ...fault.symptoms,
    ...fault.causes,
    ...fault.checks,
    ...fault.resolution,
  ]
    .join(' ')
    .toLowerCase();
  const keywords: string[] = [];
  if (answers.motorRotates === 'no') keywords.push(...GUIDED_KEYWORDS.motorNo);
  if (answers.motorRotates === 'sometimes') keywords.push(...GUIDED_KEYWORDS.motorSometimes);
  if (answers.when) keywords.push(...(GUIDED_KEYWORDS[answers.when] || []));
  if (answers.safety === 'yes') keywords.push(...GUIDED_KEYWORDS.safety);
  return keywords.reduce((score, keyword) => (hay.includes(keyword.toLowerCase()) ? score + 1 : score), 0);
}

function GuidedTroubleshootingModal({
  catalog,
  meta,
  onClose,
  onOpenFault,
}: {
  catalog: DriveFaultEntry[];
  meta: DriveFaultMeta | null;
  onClose: () => void;
  onOpenFault: (fault: DriveFaultEntry) => void;
}) {
  const [answers, setAnswers] = useState<GuidedAnswers>({
    vendor: '',
    category: '',
    motorRotates: '',
    when: '',
    safety: '',
  });
  const [results, setResults] = useState<DriveFaultEntry[] | null>(null);

  const update = (key: keyof GuidedAnswers, value: string) => {
    setAnswers((previous) => ({ ...previous, [key]: value }));
    setResults(null);
  };

  const runGuide = () => {
    const candidates = catalog.filter((fault) => {
      if (answers.vendor && fault.vendor !== answers.vendor) return false;
      if (answers.category && !fault.categories.includes(answers.category as DriveCategory)) return false;
      return true;
    });
    const scored = candidates
      .map((fault) => ({ fault, score: scoreGuidedFault(fault, answers) }))
      .sort((a, b) => b.score - a.score || a.fault.code.localeCompare(b.fault.code))
      .slice(0, 6)
      .map((item) => item.fault);
    setResults(scored);
  };

  return (
    <Modal title="Diagnóstico guiado de accionamientos" onClose={onClose} wide>
      <div className="space-y-5">
        <p className="text-xs leading-relaxed text-slate-400">
          Responde a las preguntas para acotar los fallos más probables. El resultado es orientativo: confirma siempre
          con el manual oficial y las medidas de seguridad.
        </p>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="space-y-2 text-xs font-bold text-slate-300">
            1. Fabricante
            <select
              value={answers.vendor}
              onChange={(event) => update('vendor', event.target.value)}
              className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100"
            >
              <option value="">Cualquiera</option>
              {(meta?.vendors ?? ['siemens', 'omron', 'lenze']).map((vendor) => (
                <option key={vendor} value={vendor}>
                  {VENDOR_LABEL[vendor] ?? vendor}
                </option>
              ))}
            </select>
          </label>
          <label className="space-y-2 text-xs font-bold text-slate-300">
            2. Tipo de equipo
            <select
              value={answers.category}
              onChange={(event) => update('category', event.target.value)}
              className="w-full min-h-[42px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100"
            >
              <option value="">Variador o servo</option>
              <option value="vfd">Variador (VFD)</option>
              <option value="servo">Servo</option>
            </select>
          </label>
        </div>

        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950 p-4">
          <div className="text-xs font-extrabold uppercase tracking-wide text-slate-300">3. ¿El motor gira?</div>
          <div className="flex flex-wrap gap-2">
            {[
              ['yes', 'Sí'],
              ['no', 'No'],
              ['sometimes', 'A veces / intermitente'],
            ].map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => update('motorRotates', value)}
                className={`min-h-[36px] rounded-lg border px-3 text-xs font-bold ${
                  answers.motorRotates === value
                    ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                    : 'border-slate-700 bg-slate-900 text-slate-300'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950 p-4">
          <div className="text-xs font-extrabold uppercase tracking-wide text-slate-300">
            4. ¿Cuándo aparece el problema?
          </div>
          <div className="flex flex-wrap gap-2">
            {[
              ['start', 'Al arrancar / acelerar'],
              ['stop', 'Al frenar / decelerar'],
              ['running', 'En velocidad constante'],
              ['disable', 'Al quitar Enable / frenar'],
              ['unknown', 'No lo sé'],
            ].map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => update('when', value)}
                className={`min-h-[36px] rounded-lg border px-3 text-xs font-bold ${
                  answers.when === value
                    ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                    : 'border-slate-700 bg-slate-900 text-slate-300'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950 p-4">
          <div className="text-xs font-extrabold uppercase tracking-wide text-slate-300">
            5. ¿Hay error de seguridad / STO?
          </div>
          <div className="flex flex-wrap gap-2">
            {[
              ['yes', 'Sí'],
              ['no', 'No'],
              ['unknown', 'No lo sé'],
            ].map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => update('safety', value)}
                className={`min-h-[36px] rounded-lg border px-3 text-xs font-bold ${
                  answers.safety === value
                    ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                    : 'border-slate-700 bg-slate-900 text-slate-300'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <button
          type="button"
          onClick={runGuide}
          className="inline-flex min-h-[42px] items-center gap-2 rounded-xl bg-sky-500 px-4 text-sm font-extrabold text-slate-950 hover:bg-sky-400"
        >
          <HelpCircle className="h-4 w-4" /> Ver posibles fallos
        </button>

        {results && (
          <div className="space-y-2">
            <div className="text-xs font-extrabold uppercase tracking-wide text-slate-300">
              Resultados orientativos ({results.length})
            </div>
            {results.length ? (
              <div className="space-y-2">
                {results.map((fault) => (
                  <button
                    key={fault.id}
                    type="button"
                    onClick={() => onOpenFault(fault)}
                    className="flex w-full flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 p-3 text-left hover:border-sky-500/50"
                  >
                    <div className="min-w-0">
                      <div className="font-mono-ind text-sm font-black text-rose-300">{fault.code}</div>
                      <div className="text-xs font-bold text-slate-200">{fault.title}</div>
                      <div className="text-[10px] text-slate-500">
                        {VENDOR_LABEL[fault.vendor] ?? fault.vendor} · {fault.families.join(' / ')}
                      </div>
                    </div>
                    <span className="text-[11px] font-bold text-sky-300">Ver ficha</span>
                  </button>
                ))}
              </div>
            ) : (
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-xs text-slate-400">
                No hay coincidencias con esas respuestas. Prueba a quitar algún filtro o consulta directamente el código
                de fallo en el variador/servo.
              </div>
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}

export function DriveFaultLibrary({ projectId, drives }: Props) {
  const { showToast } = useUiStore();
  const [query, setQuery] = useState('');
  const deferredQuery = useDeferredValue(query);
  const [vendor, setVendor] = useState('');
  const [category, setCategory] = useState('');
  const [family, setFamily] = useState('');
  const [eventType, setEventType] = useState('');
  const [meta, setMeta] = useState<DriveFaultMeta | null>(null);
  const [catalog, setCatalog] = useState<DriveFaultEntry[]>([]);
  const [faults, setFaults] = useState<DriveFaultEntry[]>([]);
  const [loadingFaults, setLoadingFaults] = useState(false);
  const [interventions, setInterventions] = useState<DriveFaultIntervention[]>([]);
  const [loadingInterventions, setLoadingInterventions] = useState(false);
  const [historyDriveId, setHistoryDriveId] = useState<number | null>(null);
  const [interventionsVersion, setInterventionsVersion] = useState(0);
  const [detail, setDetail] = useState<DriveFaultEntry | null>(null);
  const [reportFault, setReportFault] = useState<DriveFaultEntry | null>(null);
  const [guidedOpen, setGuidedOpen] = useState(false);

  useEffect(() => {
    api.getDriveFaultMeta().then(setMeta).catch(() => undefined);
    api.searchDriveFaults('', '', '', '', '').then(setCatalog).catch(() => undefined);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoadingFaults(true);
    api
      .searchDriveFaults(deferredQuery, vendor, category, family, eventType)
      .then((list) => {
        if (!cancelled) setFaults(list);
      })
      .catch(() => {
        if (!cancelled) setFaults([]);
      })
      .finally(() => {
        if (!cancelled) setLoadingFaults(false);
      });
    return () => {
      cancelled = true;
    };
  }, [deferredQuery, vendor, category, family, eventType]);

  useEffect(() => {
    if (!projectId) {
      setInterventions([]);
      return;
    }
    let cancelled = false;
    setLoadingInterventions(true);
    api
      .listDriveInterventions(projectId, historyDriveId)
      .then((list) => {
        if (!cancelled) setInterventions(list);
      })
      .catch(() => {
        if (!cancelled) setInterventions([]);
      })
      .finally(() => {
        if (!cancelled) setLoadingInterventions(false);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, historyDriveId, interventionsVersion]);

  const families = meta?.families ?? [];
  const vendorOptions = useMemo(
    () => [
      { value: '', label: 'Todos fabricantes' },
      { value: 'siemens', label: 'Siemens' },
      { value: 'omron', label: 'Omron' },
      { value: 'lenze', label: 'Lenze' },
    ],
    [],
  );
  const familyOptions = useMemo(
    () => [{ value: '', label: 'Todas familias' }, ...families.map((item) => ({ value: item, label: item }))],
    [families],
  );
  const eventOptions = useMemo(
    () => [
      { value: '', label: 'Todos eventos' },
      { value: 'fault', label: 'Fallos' },
      { value: 'warning', label: 'Avisos' },
      { value: 'symptom', label: 'Síntomas' },
    ],
    [],
  );

  const openReport = (fault: DriveFaultEntry) => {
    if (!projectId) {
      showToast('Selecciona un proyecto para añadir el diagnóstico al informe PEM', 'warn');
      return;
    }
    setDetail(null);
    setReportFault(fault);
  };

  const removeIntervention = async (id: number) => {
    if (!window.confirm('¿Eliminar esta intervención del historial?')) return;
    try {
      await api.deleteDriveIntervention(id);
      setInterventionsVersion((value) => value + 1);
      showToast('Intervención eliminada', 'info');
    } catch (error) {
      showToast(`No se pudo eliminar: ${(error as Error).message}`, 'error');
    }
  };

  const toggleInterventionResolved = async (item: DriveFaultIntervention) => {
    try {
      await api.updateDriveIntervention(item.id, { resolved: !item.resolved });
      setInterventionsVersion((value) => value + 1);
    } catch (error) {
      showToast(`No se pudo actualizar: ${(error as Error).message}`, 'error');
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-extrabold text-white">
              <BookOpen className="h-5 w-5 text-rose-400" /> Biblioteca de fallos de accionamientos
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Códigos y síntomas contrastados con manuales oficiales de Siemens, Omron y Lenze. Fichas revisadas el{' '}
              {meta?.reviewed_at || '2026-12-25'}.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-[11px] font-bold text-slate-300">
              {meta?.total ?? catalog.length} fichas
            </span>
            <button
              type="button"
              onClick={() => setGuidedOpen(true)}
              className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 text-xs font-extrabold text-sky-300 hover:bg-sky-500/20"
            >
              <HelpCircle className="h-3.5 w-3.5" /> Diagnóstico guiado
            </button>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-[230px] flex-1">
            <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Código (F07900, 7900, Err 16.0, 0x3210) o síntoma (vibra, STO, eje cae)..."
              className="w-full min-h-[44px] rounded-xl border border-slate-700 bg-slate-950 pl-9 pr-3 text-sm text-white"
            />
          </div>
          <SearchableSelect
            value={vendor}
            onChange={setVendor}
            options={vendorOptions}
            searchPlaceholder="Fabricante..."
            className="min-w-[160px]"
            buttonClassName="min-h-[44px] rounded-xl bg-slate-950 px-3 text-xs font-bold"
            ariaLabel="Filtrar fallos por fabricante"
          />
          <SearchableSelect
            value={category}
            onChange={setCategory}
            options={[
              { value: '', label: 'Servos y variadores' },
              { value: 'servo', label: 'Servos' },
              { value: 'vfd', label: 'Variadores' },
            ]}
            searchPlaceholder="Categoría..."
            className="min-w-[170px]"
            buttonClassName="min-h-[44px] rounded-xl bg-slate-950 px-3 text-xs font-bold"
            ariaLabel="Filtrar fallos por categoría"
          />
          <SearchableSelect
            value={family}
            onChange={setFamily}
            options={familyOptions}
            searchPlaceholder="Familia..."
            className="min-w-[155px]"
            buttonClassName="min-h-[44px] rounded-xl bg-slate-950 px-3 text-xs font-bold"
            ariaLabel="Filtrar fallos por familia"
          />
          <SearchableSelect
            value={eventType}
            onChange={setEventType}
            options={eventOptions}
            searchPlaceholder="Tipo de evento..."
            className="min-w-[155px]"
            buttonClassName="min-h-[44px] rounded-xl bg-slate-950 px-3 text-xs font-bold"
            menuAlign="right"
            ariaLabel="Filtrar fallos por tipo de evento"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-slate-400">
            {loadingFaults ? 'Buscando...' : `${faults.length} resultado${faults.length === 1 ? '' : 's'}`}
          </span>
          {(query || vendor || category || family || eventType) && (
            <button
              type="button"
              onClick={() => {
                setQuery('');
                setVendor('');
                setCategory('');
                setFamily('');
                setEventType('');
              }}
              className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] font-bold text-slate-300 hover:bg-slate-800"
            >
              Limpiar filtros
            </button>
          )}
          <span className="ml-auto text-[10px] text-slate-500">
            Fuentes: manuales del fabricante + guía de campo. Verifica siempre la versión de firmware del equipo.
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
        {faults.map((fault) => (
          <article
            key={fault.id}
            className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900 p-4"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="font-mono-ind text-lg font-black text-rose-300">{fault.code}</div>
                <h3 className="mt-0.5 text-sm font-bold text-white">{fault.title}</h3>
              </div>
              <EventBadge eventType={fault.event_type} />
            </div>
            <div className="flex flex-wrap gap-1.5">
              <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] font-bold text-slate-300">
                {VENDOR_LABEL[fault.vendor] ?? fault.vendor}
              </span>
              <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] font-bold text-slate-300">
                {fault.families.join(' / ')}
              </span>
              <SourceBadge fault={fault} />
            </div>
            <p className="text-xs leading-relaxed text-slate-400">{fault.meaning}</p>
            <div className="rounded-lg border border-amber-500/20 bg-amber-950/20 p-2 text-xs text-amber-200">
              <span className="font-bold">Causa probable: </span>
              {fault.causes[0] || 'Consulta la ficha completa.'}
            </div>
            <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
              <button
                type="button"
                onClick={() => setDetail(fault)}
                className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-bold text-slate-200 hover:bg-slate-800"
              >
                <FileText className="h-3.5 w-3.5" /> Ver ficha
              </button>
              <button
                type="button"
                onClick={() => openReport(fault)}
                className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 text-xs font-extrabold text-emerald-300 hover:bg-emerald-500/20"
              >
                <Plus className="h-3.5 w-3.5" /> Añadir al PEM
              </button>
              {fault.source_url && (
                <a
                  href={fault.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="ml-auto inline-flex items-center gap-1 text-[11px] font-bold text-sky-300 hover:text-sky-200"
                  title="Abrir manual del fabricante"
                >
                  Manual <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </article>
        ))}
      </div>

      {!loadingFaults && faults.length === 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
          No hay fichas para esos filtros.
        </div>
      )}

      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-extrabold text-white">
              <Clock className="h-5 w-5 text-sky-400" /> Historial de intervenciones
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              Cada diagnóstico añadido queda vinculado al proyecto y se incluye en la próxima exportación PEM.
            </p>
          </div>
          <select
            value={historyDriveId ?? ''}
            onChange={(event) => setHistoryDriveId(event.target.value ? Number(event.target.value) : null)}
            className="min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-bold text-slate-200"
          >
            <option value="">Todos los equipos</option>
            {drives.map((drive) => (
              <option key={drive.id} value={drive.id}>
                {drive.tag} · {drive.name || drive.model || 'Equipo'}
              </option>
            ))}
          </select>
        </div>

        {loadingInterventions ? (
          <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 text-xs text-slate-400">
            Cargando historial...
          </div>
        ) : interventions.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 text-sm text-slate-400">
            Todavía no hay intervenciones guardadas. Abre una ficha y pulsa “Añadir al informe PEM”.
          </div>
        ) : (
          <div className="space-y-3">
            {interventions.map((item) => (
              <div key={item.id} className="rounded-xl border border-slate-800 bg-slate-950 p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono-ind text-sm font-black text-rose-300">{item.fault_code}</span>
                      <span className="text-xs font-bold text-white">{item.fault_title}</span>
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] font-extrabold ${
                          item.resolved
                            ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                            : 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                        }`}
                      >
                        {item.resolved ? 'RESUELTO' : 'ABIERTO'}
                      </span>
                    </div>
                    <div className="mt-1 text-[11px] text-slate-400">
                      {item.drive_id ? `${item.drive_tag} · ${item.drive_name || item.drive_model}` : 'Sin equipo vinculado'}
                      {' · '}
                      {item.fault_vendor?.toUpperCase()} {item.fault_family}
                      {' · '}
                      {item.created_at ? new Date(item.created_at).toLocaleString('es-ES') : ''}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => void toggleInterventionResolved(item)}
                      className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-[10px] font-bold text-slate-300 hover:bg-slate-800"
                    >
                      {item.resolved ? 'Reabrir' : 'Marcar resuelto'}
                    </button>
                    <button
                      type="button"
                      onClick={() => void removeIntervention(item.id)}
                      aria-label={`Eliminar intervención ${item.fault_code}`}
                      title="Eliminar intervención"
                      className="rounded-md border border-slate-700 bg-slate-900 p-1.5 text-slate-400 hover:border-rose-500/50 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                {item.checks.length > 0 && (
                  <div className="mt-2 text-xs text-slate-300">
                    <span className="font-bold text-slate-400">Comprobaciones: </span>
                    {item.checks.join(' · ')}
                  </div>
                )}
                {item.resolution && (
                  <div className="mt-2 rounded-lg border border-emerald-500/20 bg-emerald-950/20 p-2 text-xs text-emerald-200">
                    <span className="font-bold">Resolución: </span>
                    {item.resolution}
                  </div>
                )}
                {item.notes && <div className="mt-2 text-xs text-slate-400">Notas: {item.notes}</div>}
                <div className="mt-2 flex flex-wrap items-center gap-2 text-[10px] text-slate-500">
                  {item.technician && <span>Técnico: {item.technician}</span>}
                  {item.source_title && (
                    <span>
                      Fuente: {item.source_title}
                      {item.source_version ? ` (${item.source_version})` : ''}
                    </span>
                  )}
                  {item.source_url && (
                    <a
                      href={item.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-bold text-sky-300"
                    >
                      Manual <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {detail && (
        <FaultDetailModal
          fault={detail}
          onClose={() => setDetail(null)}
          onAddToReport={() => openReport(detail)}
        />
      )}
      {reportFault && (
        <AddToReportModal
          fault={reportFault}
          projectId={projectId}
          drives={drives}
          onClose={() => setReportFault(null)}
          onCreated={() => setInterventionsVersion((value) => value + 1)}
        />
      )}
      {guidedOpen && (
        <GuidedTroubleshootingModal
          catalog={catalog}
          meta={meta}
          onClose={() => setGuidedOpen(false)}
          onOpenFault={(fault) => {
            setGuidedOpen(false);
            setDetail(fault);
          }}
        />
      )}
    </div>
  );
}
