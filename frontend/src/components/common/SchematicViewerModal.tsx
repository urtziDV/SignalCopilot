import { useEffect, useState } from 'react';
import { ExternalLink, FileText, Search, X } from 'lucide-react';
import { api } from '../../api/client';
import { useProjectStore, useUiStore } from '../../store/stores';
import type { SchematicDocument, SchematicMatch } from '../../types';
import { SearchableSelect } from './SearchableSelect';

export function SchematicViewerModal() {
  const { activeProjectId } = useProjectStore();
  const { schematicViewer, closeSchematicViewer, setActiveTab } = useUiStore();

  const [docs, setDocs] = useState<SchematicDocument[]>([]);
  const [matches, setMatches] = useState<SchematicMatch[]>([]);
  const [search, setSearch] = useState('');
  const [activeDocId, setActiveDocId] = useState<number | null>(null);
  const [activePage, setActivePage] = useState<number>(1);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!schematicViewer.open || !activeProjectId) return;
    setSearch(schematicViewer.query || '');
    setLoading(true);

    const load = async () => {
      try {
        const list = await api.listSchematics(activeProjectId);
        setDocs(list);
        if (list.length === 0) {
          setMatches([]);
          setActiveDocId(null);
          return;
        }

        if (schematicViewer.docId && !schematicViewer.query) {
          setActiveDocId(schematicViewer.docId);
          setActivePage(schematicViewer.page || 1);
          const bms = await api.listSchematicBookmarks(schematicViewer.docId, '', 150);
          setMatches(bms);
          return;
        }

        if (schematicViewer.query || schematicViewer.busType) {
          const found = await api.lookupSchematics(activeProjectId, {
            q: schematicViewer.query,
            wireNumber: schematicViewer.wireNumber,
            busType: schematicViewer.busType,
            busNode: schematicViewer.busNode,
            limit: 30,
          });
          if (found.length > 0) {
            setMatches(found);
            setActiveDocId(found[0].doc_id);
            setActivePage(found[0].page);
          } else {
            const firstId = schematicViewer.docId || list[0].id;
            setActiveDocId(firstId);
            setActivePage(schematicViewer.page || 1);
            setMatches(await api.listSchematicBookmarks(firstId, '', 120));
          }
        } else {
          const firstId = list[0].id;
          setActiveDocId(firstId);
          setActivePage(1);
          setMatches(await api.listSchematicBookmarks(firstId, '', 150));
        }
      } finally {
        setLoading(false);
      }
    };

    load();
  }, [schematicViewer, activeProjectId]);

  if (!schematicViewer.open) return null;

  const runSearch = async (term: string) => {
    setSearch(term);
    if (!activeProjectId || docs.length === 0) return;
    setLoading(true);
    try {
      if (term.trim()) {
        const found = await api.lookupSchematics(activeProjectId, { q: term.trim(), limit: 35 });
        setMatches(found);
        if (found.length > 0) {
          setActiveDocId(found[0].doc_id);
          setActivePage(found[0].page);
        }
      } else if (activeDocId || docs[0]) {
        setMatches(await api.listSchematicBookmarks(activeDocId || docs[0].id, '', 150));
      }
    } finally {
      setLoading(false);
    }
  };

  const pdfUrl = activeDocId ? `/api/schematics/${activeDocId}/file#page=${activePage}` : null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-2 sm:p-4"
      onClick={closeSchematicViewer}
    >
      <div
        className="w-full max-w-[1400px] h-[92vh] rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-slate-800 bg-slate-950">
          <div className="flex items-center gap-2 min-w-0">
            <FileText className="h-5 w-5 text-amber-400 shrink-0" />
            <div className="min-w-0">
              <div className="text-sm font-extrabold text-white truncate">
                Visor de Esquemas Eléctricos PDF
                {schematicViewer.query ? ` — ${schematicViewer.query}` : ''}
              </div>
              <div className="text-[11px] text-slate-400 truncate">
                {docs.length > 0
                  ? `${docs.length} PDF(s) indexados · Mostrando página ${activePage}`
                  : 'Sin PDF adjunto al proyecto'}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {pdfUrl && (
              <a
                href={pdfUrl}
                target="_blank"
                rel="noreferrer"
                className="min-h-[36px] px-3 flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs font-bold text-sky-300"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Abrir en nueva pestaña
              </a>
            )}
            <button
              onClick={closeSchematicViewer}
              className="min-h-[36px] min-w-[36px] flex items-center justify-center rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-300 hover:text-white"
              title="Cerrar"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        {docs.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center gap-3">
            <FileText className="h-12 w-12 text-slate-600" />
            <div className="text-base font-bold text-slate-200">
              No hay ningún esquema eléctrico PDF asociado a este proyecto
            </div>
            <p className="text-xs text-slate-400 max-w-md">
              Sube el PDF exportado de SEE Electrical o EPLAN en la pestaña <b>Proyectos</b> para indexar automáticamente sus marcadores y saltar a la página exacta desde I/O Check, Servos o ASi/IO-Link.
            </p>
            <button
              onClick={() => {
                closeSchematicViewer();
                setActiveTab('projects');
              }}
              className="hidden md:inline-flex min-h-[42px] px-5 items-center rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold text-sm"
            >
              Ir a Proyectos para subir PDF
            </button>
          </div>
        ) : (
          <div className="flex-1 flex flex-col md:flex-row min-h-0">
            {/* Sidebar bookmarks */}
            <aside className="w-full md:w-80 lg:w-96 border-b md:border-b-0 md:border-r border-slate-800 bg-slate-950/60 flex flex-col max-h-[38vh] md:max-h-none">
              <div className="p-3 border-b border-slate-800 space-y-2">
                <div className="relative">
                  <Search className="h-4 w-4 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    value={search}
                    onChange={(e) => runSearch(e.target.value)}
                    placeholder="Buscar tag, hoja IEC, ASi, servo..."
                    className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-900 pl-8 pr-3 text-xs text-white focus:border-amber-500 focus:outline-none"
                  />
                </div>
                {docs.length > 1 && (
                  <SearchableSelect
                    value={activeDocId !== null ? String(activeDocId) : ''}
                    onChange={async (val) => {
                      const nextId = Number(val);
                      setActiveDocId(nextId);
                      setActivePage(1);
                      setMatches(await api.listSchematicBookmarks(nextId, search, 150));
                    }}
                    options={docs.map((d) => ({
                      value: String(d.id),
                      label: `${d.filename} (${d.page_count} págs.)`,
                      keywords: d.filename,
                    }))}
                    searchPlaceholder="Buscar PDF..."
                    buttonClassName="min-h-[34px] bg-slate-900 px-2 py-1 text-xs text-slate-200"
                    ariaLabel="Seleccionar esquema PDF"
                  />
                )}
              </div>

              <div className="flex-1 overflow-y-auto divide-y divide-slate-800/70">
                {loading ? (
                  <div className="p-4 text-xs text-slate-400">Buscando en marcadores...</div>
                ) : matches.length === 0 ? (
                  <div className="p-4 text-xs text-slate-500">
                    Sin coincidencias en los marcadores para «{search}».
                  </div>
                ) : (
                  matches.map((m, idx) => {
                    const isSelected = m.doc_id === activeDocId && m.page === activePage;
                    return (
                      <button
                        key={`${m.doc_id}-${m.page}-${idx}`}
                        onClick={() => {
                          setActiveDocId(m.doc_id);
                          setActivePage(m.page);
                        }}
                        className={`w-full text-left px-3 py-2.5 transition ${
                          isSelected
                            ? 'bg-amber-500/20 border-l-4 border-amber-400'
                            : 'hover:bg-slate-800/50'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-slate-100 truncate">
                            {m.title}
                          </span>
                          <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-mono-ind font-bold text-amber-300">
                            Pág. {m.page}
                          </span>
                        </div>
                        {(m.section || m.match_reason) && (
                          <div className="text-[10px] text-slate-400 truncate mt-0.5">
                            {m.match_reason ? `${m.match_reason}` : m.section}
                          </div>
                        )}
                      </button>
                    );
                  })
                )}
              </div>
            </aside>

            {/* PDF Frame */}
            <div className="flex-1 bg-slate-950 min-h-0">
              {pdfUrl && (
                <iframe
                  key={pdfUrl}
                  src={pdfUrl}
                  title="Esquema Eléctrico PDF"
                  className="w-full h-full border-0"
                />
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
