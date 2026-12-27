import { useState } from 'react';
import { FileText, Trash2, Upload } from 'lucide-react';
import { api } from '../../api/client';
import { useProjectStore, useUiStore } from '../../store/stores';
import type { SchematicDocument } from '../../types';

/**
 * Gestión de los PDF de esquema del proyecto activo.
 * Vive en el Comprobador para no mezclar la biblioteca del proyecto con la
 * pantalla de alta de proyectos.
 */
export function SchematicDocumentsPanel() {
  const { activeProjectId, schematics, fetchSchematics } = useProjectStore();
  const { showToast, openSchematicViewer } = useUiStore();
  const [busy, setBusy] = useState(false);

  if (!activeProjectId) return null;

  const handleUpload = async (file: File) => {
    setBusy(true);
    try {
      const doc = await api.uploadSchematic(activeProjectId, file);
      await fetchSchematics(activeProjectId);
      showToast(`Esquema indexado: ${doc.page_count} págs. · ${doc.bookmark_count} marcadores`, 'ok');
    } catch (e) {
      showToast(`Error indexando PDF: ${(e as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (doc: SchematicDocument) => {
    try {
      await api.deleteSchematic(doc.id);
      await fetchSchematics(activeProjectId);
      showToast(`Esquema eliminado: ${doc.filename}`, 'info');
    } catch (e) {
      showToast(`Error eliminando esquema: ${(e as Error).message}`, 'error');
    }
  };

  return (
    <section className="rounded-2xl border border-amber-500/30 bg-slate-900/90 p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-extrabold text-white flex items-center gap-2">
            <FileText className="h-5 w-5 text-amber-400" />
            Esquemas eléctricos (PDF) del proyecto
          </h2>
          <p className="text-xs text-slate-400">
            Los PDF se guardan en el proyecto y se usan en el Comprobador, I/O Check, Auditoría y Layout 3D. Admite exportaciones de SEE Electrical o EPLAN con marcadores.
          </p>
        </div>
        <label className="flex cursor-pointer min-h-[42px] px-4 items-center gap-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-extrabold text-xs">
          <Upload className="h-4 w-4" />
          {busy ? 'Indexando...' : 'Subir esquema PDF'}
          <input
            type="file"
            accept=".pdf,application/pdf"
            disabled={busy}
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void handleUpload(f);
              e.target.value = '';
            }}
          />
        </label>
      </div>

      {schematics.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-700 p-5 text-center text-xs text-slate-400">
          No hay ningún esquema PDF adjunto a este proyecto todavía.
        </div>
      ) : (
        <div className="divide-y divide-slate-800 rounded-xl border border-slate-800 bg-slate-950/60 overflow-hidden">
          {schematics.map((doc) => (
            <div key={doc.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <div className="text-sm font-bold text-slate-100 truncate">{doc.filename}</div>
                <div className="text-[11px] font-mono-ind text-slate-400">
                  {doc.page_count} páginas · {doc.bookmark_count} marcadores indexados ·{' '}
                  {(doc.file_size_bytes / (1024 * 1024)).toFixed(1)} MB
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => openSchematicViewer({ docId: doc.id, page: 1 })}
                  className="min-h-[36px] px-3 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/30 text-amber-200 text-xs font-bold flex items-center gap-1.5"
                >
                  <FileText className="h-3.5 w-3.5" />
                  Abrir visor
                </button>
                <button
                  type="button"
                  onClick={() => void handleDelete(doc)}
                  className="min-h-[36px] px-2.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-rose-950/60 text-slate-400 hover:text-rose-300"
                  title="Eliminar esquema"
                  aria-label={`Eliminar ${doc.filename}`}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
