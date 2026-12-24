import { useEffect, useState } from 'react';
import {
  ChevronRight,
  Copy,
  Database,
  Eye,
  FolderOpen,
  RefreshCw,
  Search,
  Variable,
} from 'lucide-react';
import { api } from '../../api/client';
import { useProjectStore, useUiStore } from '../../store/stores';
import type { OpcUaBrowseNode } from '../../types';

interface Crumb {
  nodeId: string;
  label: string;
}

export function OpcUaBrowserPanel({ dbMode = false }: { dbMode?: boolean } = {}) {
  const { activeProjectId } = useProjectStore();
  const { showToast } = useUiStore();

  const defaultRoot: Crumb = dbMode
    ? { nodeId: 'ns=3;s="PLC"', label: 'DB.PLC' }
    : { nodeId: 'i=85', label: 'Objects' };
  const [crumbs, setCrumbs] = useState<Crumb[]>([defaultRoot]);
  const [nodes, setNodes] = useState<OpcUaBrowseNode[]>([]);
  const [simulated, setSimulated] = useState(true);
  const [forceSim, setForceSim] = useState(false);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [addingId, setAddingId] = useState<string | null>(null);

  const currentNodeId = crumbs[crumbs.length - 1]?.nodeId ?? 'i=85';

  const loadNode = async (nodeId: string, simFlag = forceSim) => {
    if (!activeProjectId) return;
    setLoading(true);
    try {
      const res = dbMode
        ? await api.browsePlcDb(activeProjectId, nodeId, false)
        : await api.browseOpcUa(activeProjectId, nodeId, simFlag);
      setNodes(res.nodes);
      setSimulated(res.simulated);
    } catch (e) {
      setNodes([]);
      showToast(`Error navegando OPC UA: ${(e as Error).message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!activeProjectId) return;
    const root: Crumb = dbMode
      ? { nodeId: 'ns=3;s="PLC"', label: 'DB.PLC' }
      : { nodeId: 'i=85', label: 'Objects' };
    setCrumbs([root]);
    loadNode(root.nodeId, forceSim);
  }, [activeProjectId, forceSim, dbMode]);

  const jumpToDbRoot = (nodeId: string, label: string) => {
    setCrumbs([{ nodeId, label }]);
    setSearch('');
    loadNode(nodeId, false);
  };

  const enterFolder = (n: OpcUaBrowseNode) => {
    if (!n.has_children) return;
    setCrumbs((prev) => [...prev, { nodeId: n.node_id, label: n.browse_name }]);
    setSearch('');
    loadNode(n.node_id, forceSim);
  };

  const jumpToCrumb = (idx: number) => {
    const next = crumbs.slice(0, idx + 1);
    setCrumbs(next);
    setSearch('');
    loadNode(next[next.length - 1].nodeId, forceSim);
  };

  const handleCopy = async (nid: string) => {
    try {
      await navigator.clipboard.writeText(nid);
      showToast(`Copiado: ${nid}`, 'ok');
    } catch {
      showToast(nid, 'info');
    }
  };

  const handleAddWatch = async (n: OpcUaBrowseNode) => {
    if (!activeProjectId) return;
    setAddingId(n.node_id);
    try {
      const dt = n.data_type.toUpperCase();
      const mappedType =
        dt === 'BOOL' || dt === 'INT' || dt === 'WORD' || dt === 'REAL' ? dt : 'BOOL';
      await api.createWatchItem(activeProjectId, {
        signal_id: n.signal_id ?? null,
        label: n.browse_name,
        address: n.node_id,
        data_type: mappedType,
        plc_ref: n.plc_ref || '',
        notes: n.display_name !== n.browse_name ? n.display_name : 'Añadido desde Explorador OPC UA',
      });
      showToast(`${n.browse_name} añadido a Watchtable`, 'ok');
    } catch (e) {
      showToast(`Error añadiendo a Watchtable: ${(e as Error).message}`, 'error');
    } finally {
      setAddingId(null);
    }
  };

  const filtered = nodes.filter((n) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      n.browse_name.toLowerCase().includes(q) ||
      n.display_name.toLowerCase().includes(q) ||
      n.node_id.toLowerCase().includes(q) ||
      (n.plc_ref || '').toLowerCase().includes(q)
    );
  });

  if (!activeProjectId) return null;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div>
            <div className="text-sm font-extrabold text-white flex items-center gap-2">
              <Database className="h-4 w-4 text-sky-400" />
              {dbMode ? 'Visor de estructura DB.PLC / DB.SISTEMA / DB.PROYECTO' : 'Explorador de Nodos OPC UA (UaExpert ligero)'}
              {!dbMode && (
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-black uppercase ${
                    simulated
                      ? 'border border-amber-500/40 bg-amber-500/15 text-amber-300'
                      : 'border border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                  }`}
                >
                  {simulated ? 'Árbol virtual del proyecto' : 'OPC UA en vivo'}
                </span>
              )}
            </div>
            <div className="text-xs text-slate-400">
              {dbMode ? (
                <>
                  Navega las estructuras y lee sus valores en vivo por OPC UA. Usa las pestañas para entrar directamente en
                  <b> PLC</b>, <b>SISTEMA</b> o <b>PROYECTO</b>; si el driver principal es S7 se abre una conexión OPC UA
                  independiente al PLC.
                </>
              ) : (
                <>
                  Navega carpetas y variables del PLC (<span className="font-mono-ind">ns=3;s=&quot;PLC&quot;.&quot;IN&quot;</span>), copia el <span className="font-mono-ind">NodeId</span> exacto y añádelo en un clic a la <b>Watchtable</b>.
                </>
              )}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {!dbMode && (
              <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-300 cursor-pointer px-1">
                <input
                  type="checkbox"
                  checked={forceSim}
                  onChange={(e) => setForceSim(e.target.checked)}
                  className="h-4 w-4 accent-amber-500"
                />
                Modo virtual
              </label>
            )}
            <button
              type="button"
              onClick={() => loadNode(currentNodeId, forceSim)}
              className="min-h-[38px] px-3 rounded-xl border border-slate-700 bg-slate-950 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refrescar
            </button>
          </div>
        </div>

        {dbMode && (
          <div className="flex flex-wrap items-center gap-2">
            {[
              { nodeId: 'ns=3;s="PLC"', label: 'DB.PLC' },
              { nodeId: 'ns=3;s="SISTEMA"', label: 'DB.SISTEMA' },
              { nodeId: 'ns=3;s="PROYECTO"', label: 'DB.PROYECTO' },
              { nodeId: 'i=85', label: 'Objects' },
            ].map((root) => (
              <button
                key={root.nodeId}
                type="button"
                onClick={() => jumpToDbRoot(root.nodeId, root.label)}
                className={`min-h-[34px] px-3 rounded-lg border text-xs font-bold transition ${
                  currentNodeId === root.nodeId
                    ? 'border-amber-400 bg-amber-500/15 text-amber-200'
                    : 'border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800'
                }`}
              >
                {root.label}
              </button>
            ))}
          </div>
        )}

        {/* Breadcrumb + Search */}
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-1 rounded-xl border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs">
            {crumbs.map((c, idx) => (
              <div key={`${c.nodeId}-${idx}`} className="flex items-center gap-1">
                {idx > 0 && <ChevronRight className="h-3.5 w-3.5 text-slate-500" />}
                <button
                  type="button"
                  onClick={() => jumpToCrumb(idx)}
                  className={`px-1.5 py-0.5 rounded font-mono-ind font-bold transition ${
                    idx === crumbs.length - 1
                      ? 'bg-sky-500/20 text-sky-300'
                      : 'text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  {c.label}
                </button>
              </div>
            ))}
          </div>

          <div className="relative min-w-[220px] flex-1 sm:max-w-xs">
            <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filtrar nombre, NodeId, PLC.IN..."
              className="w-full min-h-[38px] rounded-xl border border-slate-700 bg-slate-950 pl-9 pr-3 text-xs text-white focus:border-sky-400 focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Node table */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-950 text-slate-400 uppercase text-[10px]">
            <tr>
              <th className="px-3.5 py-2.5">Nodo / BrowseName</th>
              <th className="px-3.5 py-2.5">NodeId OPC UA</th>
              <th className="px-3.5 py-2.5">Tipo</th>
              <th className="px-3.5 py-2.5">Valor vivo</th>
              <th className="px-3.5 py-2.5 text-right">Acciones</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                  {loading ? 'Cargando nodos OPC UA...' : 'Sin nodos en esta carpeta.'}
                </td>
              </tr>
            ) : (
              filtered.map((n) => {
                const isFolder = n.node_class === 'Object';
                return (
                  <tr
                    key={n.node_id}
                    className={isFolder && n.has_children ? 'hover:bg-slate-800/60 cursor-pointer' : 'hover:bg-slate-800/35'}
                    onClick={() => {
                      if (isFolder && n.has_children) enterFolder(n);
                    }}
                  >
                    <td className="px-3.5 py-2.5">
                      <div className="flex items-center gap-2">
                        {isFolder ? (
                          <FolderOpen className="h-4 w-4 text-amber-400 shrink-0" />
                        ) : (
                          <Variable className="h-4 w-4 text-sky-400 shrink-0" />
                        )}
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5 font-bold text-white">
                            <span>{n.browse_name}</span>
                            {n.plc_ref && (
                              <span className="rounded border border-violet-500/40 bg-violet-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-extrabold text-violet-300">
                                {n.plc_ref}
                              </span>
                            )}
                          </div>
                          {n.display_name && n.display_name !== n.browse_name && (
                            <div className="text-[11px] text-slate-400 truncate max-w-md">{n.display_name}</div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-3.5 py-2.5 font-mono-ind text-sky-300 whitespace-nowrap">{n.node_id}</td>
                    <td className="px-3.5 py-2.5 font-mono-ind text-slate-300 whitespace-nowrap">{n.data_type}</td>
                    <td className="px-3.5 py-2.5 font-mono-ind whitespace-nowrap">
                      {n.value === null || n.value === undefined ? (
                        <span className="text-slate-500">—</span>
                      ) : typeof n.value === 'boolean' ? (
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-black ${
                            n.value
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : 'bg-slate-800 text-slate-400'
                          }`}
                        >
                          {n.value ? 'TRUE (1)' : 'FALSE (0)'}
                        </span>
                      ) : (
                        <span className="font-bold text-emerald-300">{String(n.value)}</span>
                      )}
                    </td>
                    <td
                      className="px-3.5 py-2.5 text-right whitespace-nowrap"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleCopy(n.node_id)}
                          title="Copiar NodeId"
                          className="min-h-[30px] px-2 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-300 text-[11px] font-bold inline-flex items-center gap-1"
                        >
                          <Copy className="h-3 w-3" /> Copiar
                        </button>
                        {!isFolder && (
                          <button
                            type="button"
                            disabled={addingId === n.node_id}
                            onClick={() => handleAddWatch(n)}
                            className="min-h-[30px] px-2.5 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 text-[11px] font-bold inline-flex items-center gap-1 disabled:opacity-50"
                          >
                            <Eye className="h-3 w-3" /> + Watchtable
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
