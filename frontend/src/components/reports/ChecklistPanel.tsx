import { useEffect, useState } from 'react';
import { Check, ClipboardCheck, Minus, Plus, ShieldCheck, Trash2, X } from 'lucide-react';
import { api } from '../../api/client';
import { useProjectStore, useUiStore } from '../../store/stores';
import type { ChecklistItem, ChecklistStatus } from '../../types';
import { SearchableSelect } from '../common/SearchableSelect';

const SECTIONS = ['Seguridad', 'Puesta en marcha segura', 'Eléctrico & Neumática', 'Motores & Ejes', 'Comunicaciones', 'General'];

export function ChecklistPanel() {
  const { activeProjectId } = useProjectStore();
  const { showToast, technicianName } = useUiStore();

  const [items, setItems] = useState<ChecklistItem[]>([]);
  const [summary, setSummary] = useState({ total: 0, ok: 0, nok: 0, na: 0, pending: 0, progress_pct: 0 });
  const [newSection, setNewSection] = useState('Seguridad');
  const [newTitle, setNewTitle] = useState('');
  const [noteDrafts, setNoteDrafts] = useState<Record<number, string>>({});

  const loadChecklist = async () => {
    if (!activeProjectId) return;
    try {
      const res = await api.listChecklist(activeProjectId);
      setItems(res.items);
      setSummary(res.summary);
      setNoteDrafts((prev) => {
        const next = { ...prev };
        for (const it of res.items) {
          if (next[it.id] === undefined) next[it.id] = it.notes;
        }
        return next;
      });
    } catch (e) {
      showToast(`Error cargando checklist: ${(e as Error).message}`, 'error');
    }
  };

  useEffect(() => {
    loadChecklist();
  }, [activeProjectId]);

  if (!activeProjectId) return null;

  const setStatus = async (item: ChecklistItem, status: ChecklistStatus) => {
    try {
      await api.updateChecklistItem(activeProjectId, item.id, {
        status,
        notes: noteDrafts[item.id] ?? item.notes,
        checked_by: technicianName || undefined,
      });
      await loadChecklist();
    } catch (e) {
      showToast(`Error actualizando: ${(e as Error).message}`, 'error');
    }
  };

  const saveNote = async (item: ChecklistItem) => {
    const draft = noteDrafts[item.id] ?? '';
    if (draft === item.notes) return;
    try {
      await api.updateChecklistItem(activeProjectId, item.id, { notes: draft });
      await loadChecklist();
      showToast('Nota guardada', 'ok');
    } catch (e) {
      showToast(`Error guardando nota: ${(e as Error).message}`, 'error');
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    try {
      await api.createChecklistItem(activeProjectId, { section: newSection, title: newTitle.trim() });
      setNewTitle('');
      await loadChecklist();
      showToast('Punto añadido al checklist', 'ok');
    } catch (e) {
      showToast(`Error añadiendo punto: ${(e as Error).message}`, 'error');
    }
  };

  const handleDelete = async (item: ChecklistItem) => {
    try {
      await api.deleteChecklistItem(activeProjectId, item.id);
      await loadChecklist();
    } catch (e) {
      showToast(`Error eliminando: ${(e as Error).message}`, 'error');
    }
  };

  const grouped: Array<[string, ChecklistItem[]]> = [];
  const map = new Map<string, ChecklistItem[]>();
  for (const it of items) {
    const arr = map.get(it.section) ?? [];
    arr.push(it);
    map.set(it.section, arr);
  }
  for (const entry of map.entries()) grouped.push(entry);

  return (
    <div className="space-y-4">
      {/* Progress & KPIs */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-extrabold text-white">
            <ClipboardCheck className="h-5 w-5 text-emerald-400" />
            Checklist de puesta en marcha segura y pre-arranque (incluido en el Acta PDF / Excel)
          </div>
          <div className="font-mono-ind text-sm font-black text-emerald-400">
            {summary.progress_pct}% completado
          </div>
        </div>
        <div className="h-2.5 rounded-full bg-slate-800 overflow-hidden">
          <div
            className="h-full bg-emerald-500 transition-all duration-300"
            style={{ width: `${summary.progress_pct}%` }}
          />
        </div>
        <div className="flex flex-wrap gap-3 text-xs font-mono-ind text-slate-300">
          <span>Total: <b>{summary.total}</b></span>
          <span className="text-emerald-400">OK: <b>{summary.ok}</b></span>
          <span className="text-rose-400">NOK: <b>{summary.nok}</b></span>
          <span className="text-sky-400">Pend.: <b>{summary.pending}</b></span>
          <span className="text-slate-400">N/A: <b>{summary.na}</b></span>
        </div>
      </div>

      <div className="rounded-2xl border border-sky-500/30 bg-sky-950/20 p-3.5 text-xs leading-relaxed text-slate-300 space-y-1.5">
        <div className="flex items-center gap-2 font-extrabold text-sky-200">
          <ShieldCheck className="h-4 w-4 text-sky-400" /> Puesta en marcha segura
        </div>
        <p>
          Comprueba las funciones de safety, prueba cada acceso, seta y reset, verifica con y sin carga y registra el responsable.
          El estado, las notas, el técnico y la fecha se incluyen en el <b className="text-slate-100">Acta PDF / Excel</b>.
        </p>
        <p className="text-[11px] text-slate-400">
          Referencias orientativas: <b className="text-slate-200">ISO 12100</b> (análisis de riesgos),{' '}
          <b className="text-slate-200">ISO 13849-2</b> (validación), <b className="text-slate-200">ISO 13850</b> (paro de emergencia),{' '}
          <b className="text-slate-200">ISO 14118</b> (prevención de rearranque), <b className="text-slate-200">ISO 14119</b> (enclavamientos),{' '}
          <b className="text-slate-200">ISO 10218-1/-2</b> (robots), <b className="text-slate-200">IEC 62046</b> (muting) e{' '}
          <b className="text-slate-200">ISO 4414</b> (neumática). La aplicación concreta debe salir del análisis de riesgos.
        </p>
      </div>

      {/* Add new item */}
      <form onSubmit={handleAdd} className="rounded-2xl border border-slate-800 bg-slate-900 p-3.5 flex flex-wrap items-center gap-2">
        <SearchableSelect
          value={newSection}
          onChange={(val) => setNewSection(val)}
          options={SECTIONS.map((s) => ({ value: s, label: s }))}
          searchPlaceholder="Sección..."
          className="w-full sm:w-52"
          buttonClassName="min-h-[40px] px-3 text-xs font-bold"
          ariaLabel="Sección del checklist"
        />
        <input
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          placeholder="Nuevo punto de verificación (ej. Verificar paro de emergencia pupitre 2)..."
          className="flex-1 min-w-[220px] min-h-[40px] rounded-xl border border-slate-700 bg-slate-950 px-3 text-xs text-white"
        />
        <button
          type="submit"
          className="min-h-[40px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-extrabold flex items-center gap-1.5"
        >
          <Plus className="h-4 w-4" /> Añadir punto
        </button>
      </form>

      {/* Sections */}
      {grouped.map(([section, secItems]) => (
        <section key={section} className="rounded-2xl border border-slate-800 bg-slate-900 overflow-hidden">
          <div className="bg-slate-950 px-4 py-2.5 flex items-center justify-between border-b border-slate-800">
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-amber-300">{section}</h3>
            <span className="font-mono-ind text-[11px] text-slate-400">
              {secItems.filter((i) => i.status === 'OK').length}/{secItems.filter((i) => i.status !== 'NA').length} OK
            </span>
          </div>
          <div className="divide-y divide-slate-800">
            {secItems.map((it) => (
              <div
                key={it.id}
                className={`p-3.5 flex flex-wrap items-center gap-3 ${
                  it.status === 'NOK'
                    ? 'bg-rose-950/20'
                    : it.status === 'OK'
                      ? 'bg-emerald-950/10'
                      : ''
                }`}
              >
                <div className="flex-1 min-w-[240px] space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs sm:text-sm font-bold text-white">{it.title}</span>
                    {it.checked_by && (
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold text-slate-300">
                        por {it.checked_by}
                      </span>
                    )}
                  </div>
                  <input
                    value={noteDrafts[it.id] ?? ''}
                    onChange={(e) => setNoteDrafts((p) => ({ ...p, [it.id]: e.target.value }))}
                    onBlur={() => saveNote(it)}
                    placeholder="Nota / observación (opcional)..."
                    className="w-full min-h-[30px] rounded-lg border border-slate-800 bg-slate-950 px-2.5 text-[11px] text-slate-200"
                  />
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => setStatus(it, 'OK')}
                    className={`min-h-[34px] px-2.5 rounded-lg border text-[11px] font-extrabold inline-flex items-center gap-1 ${
                      it.status === 'OK'
                        ? 'border-emerald-400 bg-emerald-500 text-slate-950'
                        : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    }`}
                  >
                    <Check className="h-3.5 w-3.5" /> OK
                  </button>
                  <button
                    type="button"
                    onClick={() => setStatus(it, 'NOK')}
                    className={`min-h-[34px] px-2.5 rounded-lg border text-[11px] font-extrabold inline-flex items-center gap-1 ${
                      it.status === 'NOK'
                        ? 'border-rose-400 bg-rose-600 text-white'
                        : 'border-rose-500/40 bg-rose-500/15 text-rose-300'
                    }`}
                  >
                    <X className="h-3.5 w-3.5" /> NOK
                  </button>
                  <button
                    type="button"
                    onClick={() => setStatus(it, 'NA')}
                    className={`min-h-[34px] px-2.5 rounded-lg border text-[11px] font-bold inline-flex items-center gap-1 ${
                      it.status === 'NA'
                        ? 'border-slate-500 bg-slate-600 text-white'
                        : 'border-slate-700 bg-slate-950 text-slate-400'
                    }`}
                  >
                    <Minus className="h-3 w-3" /> N/A
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(it)}
                    className="p-2 text-slate-500 hover:text-rose-400"
                    title="Eliminar punto"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
