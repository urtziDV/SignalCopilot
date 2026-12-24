import { useEffect, useMemo, useState } from 'react';
import { Boxes, Check, RefreshCw, Search } from 'lucide-react';
import { api } from '../../api/client';
import { useProjectStore, useUiStore } from '../../store/stores';
import type { ElementAsset, ElementsResponse } from '../../types';

type TestKey = 'test_io' | 'test_prog' | 'test_hmi';
type ElementState = 'PENDING' | 'PARTIAL' | 'DONE' | 'NA';

const TEST_LABELS: Record<TestKey, string> = {
  test_io: 'TEST I/O',
  test_prog: 'TEST PROG.',
  test_hmi: 'TEST HMI',
};

const TYPE_LABELS: Record<string, string> = {
  ZONA: 'Zona',
  ROBOT: 'Robot',
  MOT: 'Motor',
  EV: 'Electroválvula',
  PUERTA: 'Puerta',
  PTO: 'Puesto',
  PRODUCTO: 'Producto',
  PALLET: 'Pallet',
};

const TYPE_ORDER = ['MOT', 'EV', 'ROBOT', 'PUERTA', 'PTO', 'PRODUCTO', 'PALLET', 'ZONA'];

function elementState(element: ElementAsset): ElementState {
  const values = [element.test_io, element.test_prog, element.test_hmi].filter((v) => v !== null) as boolean[];
  if (values.length === 0) return 'NA';
  const done = values.filter(Boolean).length;
  if (done === 0) return 'PENDING';
  if (done === values.length) return 'DONE';
  return 'PARTIAL';
}

function TestToggle({
  value,
  busy,
  onClick,
  label,
}: {
  value: boolean | null;
  busy: boolean;
  onClick: () => void;
  label: string;
}) {
  if (value === null) {
    return (
      <span className="text-slate-600" title={`La hoja de origen no tiene la columna ${label}`}>
        —
      </span>
    );
  }
  return (
    <button
      type="button"
      disabled={busy}
      onClick={onClick}
      title={value ? `${label}: hecho. Clic para volver a pendiente` : `${label}: pendiente. Clic para marcar hecho`}
      className={`min-h-[28px] min-w-[28px] px-2 rounded-md border text-[10px] font-extrabold transition disabled:opacity-40 ${
        value
          ? 'border-emerald-500/50 bg-emerald-500/20 text-emerald-300'
          : 'border-slate-700 bg-slate-950 text-slate-500 hover:border-sky-500/50 hover:text-sky-300'
      }`}
    >
      {value ? <Check className="h-3.5 w-3.5 mx-auto" /> : 'Pend.'}
    </button>
  );
}

export function ElementsPanel() {
  const { activeProjectId } = useProjectStore();
  const { showToast } = useUiStore();
  const [data, setData] = useState<ElementsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [zoneFilter, setZoneFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState<'ALL' | ElementState>('ALL');
  const [search, setSearch] = useState('');
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = async (silent = false) => {
    if (!activeProjectId) return;
    setLoading(true);
    try {
      const res = await api.listElements(activeProjectId);
      setData(res);
      setError(null);
    } catch (e) {
      const message = (e as Error).message;
      setError(message);
      if (!silent) showToast(`Error cargando elementos: ${message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setData(null);
    setError(null);
    setTypeFilter('ALL');
    setZoneFilter('ALL');
    setStatusFilter('ALL');
    setSearch('');
    if (activeProjectId) void load(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProjectId]);

  const toggleTest = async (element: ElementAsset, key: TestKey) => {
    if (!activeProjectId) return;
    const current = element[key];
    if (current === null) return;
    const next = !current;
    setBusyId(element.id);
    setData((prev) =>
      prev
        ? {
            ...prev,
            elements: prev.elements.map((item) => (item.id === element.id ? { ...item, [key]: next } : item)),
          }
        : prev,
    );
    try {
      await api.updateElement(element.id, { [key]: next });
      const fresh = await api.listElements(activeProjectId);
      setData(fresh);
    } catch (e) {
      showToast(`No se pudo actualizar ${TEST_LABELS[key]}: ${(e as Error).message}`, 'error');
      await load(true);
    } finally {
      setBusyId(null);
    }
  };

  const elements = data?.elements || [];
  const typeOptions = useMemo(() => {
    const present = new Set(elements.map((e) => e.element_type));
    return TYPE_ORDER.filter((t) => present.has(t));
  }, [elements]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return elements.filter((element) => {
      if (typeFilter !== 'ALL' && element.element_type !== typeFilter) return false;
      if (zoneFilter !== 'ALL' && element.zone !== zoneFilter) return false;
      if (statusFilter !== 'ALL' && elementState(element) !== statusFilter) return false;
      if (!q) return true;
      const hay = [
        element.element_type,
        element.element_group,
        element.number,
        element.name,
        element.description,
        element.hmi_tag,
        element.zone,
        element.zone_label,
        element.program_ref,
        element.source_sheet,
      ]
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
  }, [elements, typeFilter, zoneFilter, statusFilter, search]);

  const stateCounts = useMemo(() => {
    const counts: Record<ElementState, number> = { PENDING: 0, PARTIAL: 0, DONE: 0, NA: 0 };
    for (const element of elements) counts[elementState(element)] += 1;
    return counts;
  }, [elements]);

  if (!activeProjectId) {
    return <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">Selecciona un proyecto.</div>;
  }

  const totalTestsDone = elements.reduce(
    (sum, e) => sum + [e.test_io, e.test_prog, e.test_hmi].filter((v) => v === true).length,
    0,
  );
  const totalTests = elements.reduce(
    (sum, e) => sum + [e.test_io, e.test_prog, e.test_hmi].filter((v) => v !== null).length,
    0,
  );
  const overallPct = totalTests ? Math.round((totalTestsDone / totalTests) * 100) : 0;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-extrabold text-white flex items-center gap-2">
              <Boxes className="h-5 w-5 text-sky-400" /> Inventario de elementos y avance PEM
            </h2>
            <p className="text-xs text-slate-400">
              Elementos importados del RESUMEN y avance por zonas. Marca TEST I/O, TEST PROG. y TEST HMI aquí; tus marcas se
              conservan al reimportar si el Excel sigue en blanco.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="min-h-[38px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5 disabled:opacity-40"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Actualizar
          </button>
        </div>

        {error && <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">{error}</div>}

        {elements.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/40 p-6 text-center text-xs text-slate-400">
            No hay elementos importados todavía. Reimporta el <b>RESUMEN</b> desde Proyectos → Importar para cargar las hojas
            ZONA, ROBOT, MOT, EV, PUERTA, PTO, PRODUCTO y PALLET.
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="text-[10px] font-bold uppercase text-slate-500">Elementos</div>
                <div className="text-2xl font-black font-mono-ind text-sky-300">{elements.length}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="text-[10px] font-bold uppercase text-slate-500">Avance PEM</div>
                <div className="text-2xl font-black font-mono-ind text-emerald-300">{overallPct}%</div>
                <div className="text-[10px] text-slate-500">{totalTestsDone} / {totalTests} tests</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="text-[10px] font-bold uppercase text-slate-500">Pendientes</div>
                <div className="text-2xl font-black font-mono-ind text-amber-300">{stateCounts.PENDING}</div>
                <div className="text-[10px] text-slate-500">{stateCounts.PARTIAL} en curso · {stateCounts.DONE} completos</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="text-[10px] font-bold uppercase text-slate-500">Sin tests definidos</div>
                <div className="text-2xl font-black font-mono-ind text-slate-400">{stateCounts.NA}</div>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2">
              {(data?.zones || []).map((zone) => {
                const active = zoneFilter === zone.zone;
                return (
                  <button
                    key={`zone-${zone.zone || 'none'}`}
                    type="button"
                    onClick={() => setZoneFilter(active ? 'ALL' : zone.zone)}
                    className={`text-left rounded-xl border p-3 transition ${
                      active ? 'border-amber-400 bg-amber-500/10' : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-extrabold text-slate-100 truncate">{zone.label}</span>
                      <span className="font-mono-ind text-xs font-black text-emerald-300">{zone.pct}%</span>
                    </div>
                    <div className="mt-1.5 h-1.5 rounded-full bg-slate-800 overflow-hidden">
                      <div className="h-full rounded-full bg-emerald-500" style={{ width: `${zone.pct}%` }} />
                    </div>
                    <div className="mt-1 text-[10px] text-slate-500">
                      {zone.elements} elem. · {zone.tests_done}/{zone.tests_total} tests
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
                <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Buscar elemento, descripción, tag..."
                  className="w-full min-h-[36px] rounded-lg border border-slate-700 bg-slate-950 pl-9 pr-3 text-xs text-slate-100"
                />
              </div>
              <div className="flex flex-wrap items-center gap-1">
                {(['ALL', ...typeOptions] as string[]).map((type) => (
                  <button
                    key={type}
                    type="button"
                    onClick={() => setTypeFilter(type)}
                    className={`min-h-[34px] px-2.5 rounded-lg text-[11px] font-bold border ${
                      typeFilter === type
                        ? 'border-sky-500/60 bg-sky-500/20 text-sky-200'
                        : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-100'
                    }`}
                  >
                    {type === 'ALL' ? 'Todos' : TYPE_LABELS[type] || type}
                    {type !== 'ALL' && (
                      <span className="ml-1 font-mono-ind text-slate-500">
                        {elements.filter((e) => e.element_type === type).length}
                      </span>
                    )}
                  </button>
                ))}
              </div>
              <select
                value={zoneFilter}
                onChange={(e) => setZoneFilter(e.target.value)}
                className="min-h-[34px] rounded-lg border border-slate-700 bg-slate-950 px-2 text-[11px] text-slate-200"
                aria-label="Filtrar por zona"
              >
                <option value="ALL">Todas las zonas</option>
                {(data?.zones || []).map((zone) => (
                  <option key={`zone-select-${zone.zone || 'none'}`} value={zone.zone}>
                    {zone.label}
                  </option>
                ))}
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as 'ALL' | ElementState)}
                className="min-h-[34px] rounded-lg border border-slate-700 bg-slate-950 px-2 text-[11px] text-slate-200"
                aria-label="Filtrar por estado"
              >
                <option value="ALL">Todos los estados</option>
                <option value="PENDING">Pendientes</option>
                <option value="PARTIAL">En curso</option>
                <option value="DONE">Completos</option>
                <option value="NA">Sin tests</option>
              </select>
              <span className="text-[11px] text-slate-500">{filtered.length} de {elements.length}</span>
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-800">
              <table className="w-full text-left text-[11px]">
                <thead className="bg-slate-950 text-[10px] uppercase text-slate-400">
                  <tr>
                    <th className="px-2.5 py-2">Tipo</th>
                    <th className="px-2.5 py-2">Nº</th>
                    <th className="px-2.5 py-2">Nombre / descripción</th>
                    <th className="px-2.5 py-2">Tag HMI / zona</th>
                    <th className="px-2 py-2 text-center">TEST I/O</th>
                    <th className="px-2 py-2 text-center">TEST PROG.</th>
                    <th className="px-2 py-2 text-center">TEST HMI</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {filtered.map((element) => (
                    <tr key={element.id} className="hover:bg-slate-800/30">
                      <td className="px-2.5 py-2 align-top">
                        <span className="inline-flex rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-extrabold text-sky-300">
                          {TYPE_LABELS[element.element_type] || element.element_type}
                        </span>
                        <div className="mt-0.5 text-[10px] text-slate-500 font-mono-ind">{element.element_group}</div>
                      </td>
                      <td className="px-2.5 py-2 align-top font-mono-ind font-bold text-slate-300">{element.number}</td>
                      <td className="px-2.5 py-2 align-top">
                        <div className="font-bold text-slate-100">{element.name || '—'}</div>
                        {element.description && <div className="text-slate-400">{element.description}</div>}
                        {element.program_ref && (
                          <div className="text-[10px] text-slate-500 font-mono-ind">{element.program_ref}</div>
                        )}
                      </td>
                      <td className="px-2.5 py-2 align-top">
                        <div className="font-mono-ind text-sky-300">{element.hmi_tag || '—'}</div>
                        <div className="text-[10px] text-slate-500">{element.zone_label || 'Sin zona'}</div>
                      </td>
                      <td className="px-2 py-2 text-center align-top">
                        <TestToggle
                          value={element.test_io}
                          busy={busyId === element.id}
                          onClick={() => void toggleTest(element, 'test_io')}
                          label={TEST_LABELS.test_io}
                        />
                      </td>
                      <td className="px-2 py-2 text-center align-top">
                        <TestToggle
                          value={element.test_prog}
                          busy={busyId === element.id}
                          onClick={() => void toggleTest(element, 'test_prog')}
                          label={TEST_LABELS.test_prog}
                        />
                      </td>
                      <td className="px-2 py-2 text-center align-top">
                        <TestToggle
                          value={element.test_hmi}
                          busy={busyId === element.id}
                          onClick={() => void toggleTest(element, 'test_hmi')}
                          label={TEST_LABELS.test_hmi}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
