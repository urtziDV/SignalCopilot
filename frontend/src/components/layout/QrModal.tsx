import { useEffect, useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import { Smartphone, X, Copy, Check } from 'lucide-react';
import { api } from '../../api/client';
import { useUiStore } from '../../store/stores';
import type { NetworkInfo } from '../../types';

export function QrModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const selectedSourceIp = useUiStore((s) => s.selectedSourceIp);
  const [info, setInfo] = useState<NetworkInfo | null>(null);
  const [selectedUrl, setSelectedUrl] = useState<string>('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return;
    api
      .getNetworkInfo()
      .then((res) => {
        setInfo(res);
        setSelectedUrl(res.interfaces?.[0]?.url || res.urls[0] || window.location.origin);
      })
      .catch(() => {
        setSelectedUrl(window.location.origin);
      });
  }, [open]);

  if (!open) return null;

  const globalInterface = info?.interfaces?.find((iface) => iface.ip === selectedSourceIp) ?? null;
  const activeUrl = globalInterface?.url || selectedUrl || window.location.origin;
  const activeInterface =
    globalInterface || info?.interfaces?.find((iface) => iface.url === activeUrl) || null;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(activeUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors on non-https origins
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4" onClick={onClose}>
      <div
        className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2 text-lg font-bold text-slate-100">
            <Smartphone className="w-5 h-5 text-amber-400" />
            Acceso Móvil / Tablet (Wi-Fi)
          </div>
          <button
            onClick={onClose}
            className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-lg hover:bg-slate-800 text-slate-400"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-sm text-slate-400 mb-4">
          Escanea este código con tu móvil o tablet conectado a la misma red Wi-Fi local que el portátil.
        </p>

        <div className="flex justify-center bg-white rounded-xl p-5 mb-4">
          <QRCodeSVG value={activeUrl} size={200} level="M" />
        </div>

        {info && activeInterface && (
          <div className="mb-3 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-[11px] text-slate-400">
            Tarjeta de red global:{' '}
            <b className="text-slate-200">{activeInterface.name || `Interfaz ${activeInterface.ip}`}</b>
            {' · '}
            <span className="font-mono-ind text-sky-300">{activeInterface.ip}</span>
          </div>
        )}

        <div className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5">
          <span className="flex-1 truncate font-mono-ind text-sm text-amber-300">{activeUrl}</span>
          <button
            onClick={handleCopy}
            className="min-h-[36px] px-3 rounded-md bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100 flex items-center gap-1.5"
          >
            {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4" />}
            {copied ? 'Copiado' : 'Copiar'}
          </button>
        </div>
        <p className="mt-3 text-xs text-slate-500">
          Host: <span className="font-mono-ind text-slate-400">{info?.hostname || '...'}</span> · Para acceso en planta usa{' '}
          <span className="font-mono-ind text-slate-400">scripts/start-signalcopilot.ps1</span> (sirve frontend y API en el puerto 8000).
        </p>
      </div>
    </div>
  );
}
