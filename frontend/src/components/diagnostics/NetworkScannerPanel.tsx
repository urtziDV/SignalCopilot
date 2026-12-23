import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Info,
  Lightbulb,
  Network,
  Pencil,
  Plus,
  Radar,
  RefreshCw,
  Search,
  ShieldAlert,
  Wifi,
} from 'lucide-react';
import { api } from '../../api/client';
import { SearchableSelect } from '../common/SearchableSelect';
import { useUiStore } from '../../store/stores';
import type {
  DeviceCategory,
  EthercatScanResponse,
  IpScanHost,
  IpScanResponse,
  NetworkAdapter,
  NetworkCapabilities,
  NetworkDiagnosticIssue,
  ProfinetDevice,
  ProfinetScanResponse,
} from '../../types';

function DiagnosticsBanner({ diagnostics, label }: { diagnostics?: NetworkDiagnosticIssue[]; label: string }) {
  const list = diagnostics ?? [];
  if (list.length === 0) {
    return (
      <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2.5 flex items-center gap-2 text-xs font-bold text-emerald-300">
        <CheckCircle2 className="h-4 w-4 shrink-0" />
        <span>{label}: red sana — sin anomalías ni duplicidades detectadas.</span>
      </div>
    );
  }
  const critCount = list.filter((d) => d.severity === 'CRITICAL').length;
  const warnCount = list.filter((d) => d.severity === 'WARNING').length;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-xs font-extrabold uppercase tracking-wide">
        <span className="text-slate-300">{label} · Diagnóstico automático:</span>
        {critCount > 0 && (
          <span className="rounded bg-rose-600 px-2 py-0.5 text-[10px] text-white">
            {critCount} crítico{critCount > 1 ? 's' : ''}
          </span>
        )}
        {warnCount > 0 && (
          <span className="rounded bg-amber-500 px-2 py-0.5 text-[10px] text-slate-950">
            {warnCount} aviso{warnCount > 1 ? 's' : ''}
          </span>
        )}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-2.5">
        {list.map((d, idx) => {
          const isCrit = d.severity === 'CRITICAL';
          const isWarn = d.severity === 'WARNING';
          return (
            <div
              key={`${d.code}-${idx}`}
              className={`rounded-xl border p-3 space-y-1 text-xs ${
                isCrit
                  ? 'border-rose-500 bg-rose-950/35'
                  : isWarn
                    ? 'border-amber-500/50 bg-amber-950/25'
                    : 'border-sky-500/35 bg-sky-500/10'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="font-extrabold flex items-center gap-1.5 text-white">
                  {isCrit ? (
                    <ShieldAlert className="h-4 w-4 text-rose-400 shrink-0" />
                  ) : isWarn ? (
                    <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0" />
                  ) : (
                    <Info className="h-4 w-4 text-sky-400 shrink-0" />
                  )}
                  <span>{d.title}</span>
                </div>
                <span
                  className={`rounded px-1.5 py-0.5 text-[9px] font-black uppercase shrink-0 ${
                    isCrit
                      ? 'bg-rose-600 text-white'
                      : isWarn
                        ? 'bg-amber-500 text-slate-950'
                        : 'bg-sky-500 text-slate-950'
                  }`}
                >
                  {d.severity}
                </span>
              </div>
              <div className="text-slate-200">{d.detail}</div>
              <div className="text-[11px] text-slate-400">
                <b className="text-slate-300">Qué revisar:</b> {d.recommendation}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

type ScannerMode = 'ip' | 'profinet' | 'ethercat';

interface NetworkScannerPanelProps {
  projectId: number;
  adapters: NetworkAdapter[];
  onDeviceAdded: () => void;
}

const CAT_LABEL: Record<DeviceCategory, string> = {
  plc: 'PLC',
  servo: 'Servo',
  vfd: 'Variador',
  gateway: 'Pasarela ASi/Bus',
  iolink_master: 'Master IO-Link',
  io_module: 'Módulo E/S',
  conveylinx: 'ConveyLinx',
  hmi: 'HMI',
  switch: 'Switch',
  robot: 'Robot',
  other: 'Otro',
};

function inferCategoryFromProfinet(d: ProfinetDevice): DeviceCategory {
  const txt = `${d.device_type} ${d.name_of_station} ${d.role}`.toLowerCase();
  if (d.role.toLowerCase().includes('controller') || txt.includes('cpu') || txt.includes('s7-')) return 'plc';
  if (txt.includes('servo') || txt.includes('s200') || txt.includes('s210') || txt.includes('1s')) return 'servo';
  if (txt.includes('vfd') || txt.includes('g120') || txt.includes('i550') || txt.includes('motec') || txt.includes('mx2')) return 'vfd';
  if (txt.includes('asi') || txt.includes('bwu')) return 'gateway';
  if (txt.includes('io-link') || txt.includes('iol') || txt.includes('al13')) return 'iolink_master';
  if (txt.includes('conveylinx') || txt.includes('ersc')) return 'conveylinx';
  if (txt.includes('et200') || txt.includes('im 155') || txt.includes('io')) return 'io_module';
  if (txt.includes('hmi')) return 'hmi';
  if (txt.includes('switch') || txt.includes('scalance')) return 'switch';
  return 'other';
}

function subnetFromIp(ip: string): string {
  const parts = (ip || '').split('.');
  if (parts.length === 4 && parts.every((p) => /^\d+$/.test(p))) {
    return `${parts[0]}.${parts[1]}.${parts[2]}.0/24`;
  }
  return '192.168.0.0/24';
}

export function NetworkScannerPanel({ projectId, adapters, onDeviceAdded }: NetworkScannerPanelProps) {
  const { showToast, selectedSourceIp, setSelectedSourceIp } = useUiStore();

  const [mode, setMode] = useState<ScannerMode>('ip');
  const [caps, setCaps] = useState<NetworkCapabilities | null>(null);
  const [simulate, setSimulate] = useState(false);

  // IP Scanner state
  const [target, setTarget] = useState(() => subnetFromIp(selectedSourceIp));
  const [ipBusy, setIpBusy] = useState(false);
  const [ipResult, setIpResult] = useState<IpScanResponse | null>(null);
  const [ipFilter, setIpFilter] = useState('');
  const [addingKey, setAddingKey] = useState<string | null>(null);
  const [bulkAdding, setBulkAdding] = useState(false);

  // PROFINET state
  const [pnBusy, setPnBusy] = useState(false);
  const [pnResult, setPnResult] = useState<ProfinetScanResponse | null>(null);
  const [flashingMac, setFlashingMac] = useState<string | null>(null);
  const [editingPn, setEditingPn] = useState<ProfinetDevice | null>(null);
  const [pnNameDraft, setPnNameDraft] = useState('');
  const [pnIpDraft, setPnIpDraft] = useState('');
  const [pnMaskDraft, setPnMaskDraft] = useState('255.255.255.0');
  const [pnGwDraft, setPnGwDraft] = useState('0.0.0.0');
  const [pnPermanent, setPnPermanent] = useState(true);
  const [pnSaving, setPnSaving] = useState(false);

  // EtherCAT state
  const [ecatBusy, setEcatBusy] = useState(false);
  const [ecatResult, setEcatResult] = useState<EthercatScanResponse | null>(null);
  const [selectedSlavePos, setSelectedSlavePos] = useState<number | null>(null);

  useEffect(() => {
    api
      .getNetworkCapabilities(projectId)
      .then((c) => {
        setCaps(c);
        if (!c.npcap_available) {
          setSimulate(true);
        }
      })
      .catch(() => setCaps(null));
  }, [projectId]);

  useEffect(() => {
    if (selectedSourceIp && target === '192.168.0.0/24') {
      setTarget(subnetFromIp(selectedSourceIp));
    }
  }, [selectedSourceIp]);

  const handleScanIp = async () => {
    if (!target.trim() || ipBusy) return;
    setIpBusy(true);
    try {
      const res = await api.scanIpSubnet(projectId, {
        target: target.trim(),
        source_ip: selectedSourceIp || undefined,
        timeout_ms: 800,
        simulate,
      });
      setIpResult(res);
      showToast(
        `IP Scanner: ${res.alive_count} equipos encontrados en ${Math.round(res.elapsed_ms)} ms`,
        res.alive_count > 0 ? 'ok' : 'info',
      );
    } catch (e) {
      showToast(`Error escaneando subred: ${(e as Error).message}`, 'error');
    } finally {
      setIpBusy(false);
    }
  };

  const handleAddIpHost = async (host: IpScanHost) => {
    if (host.in_project) return;
    setAddingKey(host.ip);
    try {
      await api.createNetworkDevice(projectId, {
        tag: host.ip,
        name: host.suggested_name || host.ip,
        category: host.category,
        vendor: host.vendor,
        ip_address: host.ip,
        tcp_port: host.default_tcp_port,
        notes: host.mac ? `MAC: ${host.mac}` : '',
      });
      setIpResult((prev) =>
        prev
          ? {
              ...prev,
              hosts: prev.hosts.map((h) => (h.ip === host.ip ? { ...h, in_project: true } : h)),
            }
          : prev,
      );
      onDeviceAdded();
      showToast(`${host.ip} añadido a Red / Dispositivos`, 'ok');
    } catch (e) {
      showToast(`Error añadiendo ${host.ip}: ${(e as Error).message}`, 'error');
    } finally {
      setAddingKey(null);
    }
  };

  const handleBulkAddIp = async () => {
    if (!ipResult) return;
    const toAdd = ipResult.hosts.filter((h) => !h.in_project);
    if (toAdd.length === 0) return;
    setBulkAdding(true);
    let added = 0;
    try {
      for (const h of toAdd) {
        await api.createNetworkDevice(projectId, {
          tag: h.ip,
          name: h.suggested_name || h.ip,
          category: h.category,
          vendor: h.vendor,
          ip_address: h.ip,
          tcp_port: h.default_tcp_port,
          notes: h.mac ? `MAC: ${h.mac}` : '',
        });
        added += 1;
      }
      setIpResult((prev) =>
        prev ? { ...prev, hosts: prev.hosts.map((h) => ({ ...h, in_project: true })) } : prev,
      );
      onDeviceAdded();
      showToast(`${added} dispositivos añadidos a Red / Dispositivos`, 'ok');
    } catch (e) {
      showToast(`Añadidos ${added} antes del error: ${(e as Error).message}`, 'error');
    } finally {
      setBulkAdding(false);
    }
  };

  const handleScanProfinet = async () => {
    if (pnBusy) return;
    setPnBusy(true);
    try {
      const res = await api.scanProfinet(projectId, {
        source_ip: selectedSourceIp || undefined,
        listen_sec: 1.5,
        simulate,
      });
      setPnResult(res);
      showToast(
        `PROFINET DCP: ${res.device_count} dispositivos (${res.anomaly_count} con anomalías)`,
        res.anomaly_count > 0 ? 'warn' : 'ok',
      );
    } catch (e) {
      showToast(`Error PROFINET DCP: ${(e as Error).message}`, 'error');
    } finally {
      setPnBusy(false);
    }
  };

  const handleFlashLed = async (dev: ProfinetDevice) => {
    setFlashingMac(dev.mac);
    try {
      const res = await api.flashProfinetLed(projectId, {
        mac: dev.mac,
        source_ip: selectedSourceIp || undefined,
        simulate,
      });
      showToast(res.message, 'ok');
    } catch (e) {
      showToast(`Error Flash LED: ${(e as Error).message}`, 'error');
    } finally {
      setFlashingMac(null);
    }
  };

  const openPnEditor = (dev: ProfinetDevice) => {
    setEditingPn(dev);
    setPnNameDraft(dev.name_of_station || '');
    setPnIpDraft(dev.ip && dev.ip !== '0.0.0.0' ? dev.ip : '');
    setPnMaskDraft(dev.netmask && dev.netmask !== '0.0.0.0' ? dev.netmask : '255.255.255.0');
    setPnGwDraft(dev.gateway || '0.0.0.0');
    setPnPermanent(true);
  };

  const handleSavePnName = async () => {
    if (!editingPn || !pnNameDraft.trim()) return;
    setPnSaving(true);
    try {
      const res = await api.setProfinetName(projectId, {
        mac: editingPn.mac,
        name_of_station: pnNameDraft.trim().toLowerCase(),
        permanent: pnPermanent,
        source_ip: selectedSourceIp || undefined,
        simulate,
      });
      setPnResult((prev) =>
        prev
          ? {
              ...prev,
              devices: prev.devices.map((d) =>
                d.mac === editingPn.mac ? { ...d, name_of_station: res.name_of_station } : d,
              ),
            }
          : prev,
      );
      setEditingPn((prev) => (prev ? { ...prev, name_of_station: res.name_of_station } : prev));
      showToast(res.message, 'ok');
    } catch (e) {
      showToast(`Error asignando NameOfStation: ${(e as Error).message}`, 'error');
    } finally {
      setPnSaving(false);
    }
  };

  const handleSavePnIp = async () => {
    if (!editingPn || !pnIpDraft.trim()) return;
    setPnSaving(true);
    try {
      const res = await api.setProfinetIp(projectId, {
        mac: editingPn.mac,
        ip: pnIpDraft.trim(),
        netmask: pnMaskDraft.trim() || '255.255.255.0',
        gateway: pnGwDraft.trim() || '0.0.0.0',
        permanent: pnPermanent,
        source_ip: selectedSourceIp || undefined,
        simulate,
      });
      setPnResult((prev) =>
        prev
          ? {
              ...prev,
              devices: prev.devices.map((d) =>
                d.mac === editingPn.mac
                  ? { ...d, ip: res.ip, netmask: res.netmask, gateway: res.gateway }
                  : d,
              ),
            }
          : prev,
      );
      setEditingPn((prev) =>
        prev ? { ...prev, ip: res.ip, netmask: res.netmask, gateway: res.gateway } : prev,
      );
      showToast(res.message, 'ok');
    } catch (e) {
      showToast(`Error asignando IP PROFINET: ${(e as Error).message}`, 'error');
    } finally {
      setPnSaving(false);
    }
  };

  const handleAddProfinetDevice = async (dev: ProfinetDevice) => {
    if (!dev.ip || dev.ip === '0.0.0.0' || dev.in_project) return;
    setAddingKey(dev.mac);
    try {
      const cat = inferCategoryFromProfinet(dev);
      await api.createNetworkDevice(projectId, {
        tag: dev.name_of_station || dev.ip,
        name: dev.device_type || dev.name_of_station || dev.ip,
        category: cat,
        vendor: dev.vendor,
        model: dev.device_type,
        ip_address: dev.ip,
        tcp_port: cat === 'plc' ? 102 : 80,
        notes: `PROFINET MAC: ${dev.mac}`,
      });
      setPnResult((prev) =>
        prev
          ? {
              ...prev,
              devices: prev.devices.map((d) =>
                d.ip === dev.ip ? { ...d, in_project: true } : d,
              ),
            }
          : prev,
      );
      onDeviceAdded();
      showToast(`${dev.name_of_station || dev.ip} añadido a Red / Dispositivos`, 'ok');
    } catch (e) {
      showToast(`Error añadiendo dispositivo: ${(e as Error).message}`, 'error');
    } finally {
      setAddingKey(null);
    }
  };

  const handleScanEthercat = async () => {
    if (ecatBusy) return;
    setEcatBusy(true);
    try {
      const res = await api.scanEthercat(projectId, {
        source_ip: selectedSourceIp || undefined,
        simulate,
      });
      setEcatResult(res);
      const errSlave = res.slaves.find((s) => s.al_error_flag || s.al_state !== 'OP' || s.total_rx_errors > 0);
      setSelectedSlavePos(errSlave?.position ?? res.slaves[0]?.position ?? null);
      showToast(
        `EtherCAT: ${res.slave_count} esclavos (${res.op_count} OP / ${res.error_count} con incidencias)`,
        res.error_count > 0 ? 'warn' : 'ok',
      );
    } catch (e) {
      showToast(`Error EtherCAT: ${(e as Error).message}`, 'error');
    } finally {
      setEcatBusy(false);
    }
  };

  const ipHostsFiltered = (ipResult?.hosts ?? []).filter((h) => {
    const q = ipFilter.trim().toLowerCase();
    if (!q) return true;
    return (
      h.ip.toLowerCase().includes(q) ||
      h.mac.toLowerCase().includes(q) ||
      h.vendor.toLowerCase().includes(q) ||
      h.port_labels.some((l) => l.toLowerCase().includes(q)) ||
      (h.suggested_name || '').toLowerCase().includes(q)
    );
  });

  const newIpCount = (ipResult?.hosts ?? []).filter((h) => !h.in_project).length;

  return (
    <div className="space-y-4">
      {/* Shared Controls Bar */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-3.5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          {/* Sub-mode pills */}
          <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950 p-1">
            {[
              { id: 'ip' as ScannerMode, label: 'IP Scanner', icon: Radar },
              { id: 'profinet' as ScannerMode, label: 'PROFINET (DCP / PRONETA)', icon: Network },
              { id: 'ethercat' as ScannerMode, label: 'EtherCAT', icon: Cpu },
            ].map((m) => {
              const Icon = m.icon;
              const active = mode === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setMode(m.id)}
                  className={`min-h-[38px] px-3.5 rounded-lg text-xs font-extrabold flex items-center gap-1.5 transition ${
                    active
                      ? 'bg-sky-500 text-slate-950'
                      : 'text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {m.label}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {caps && (
              <span
                className={`rounded-full border px-2.5 py-1 text-[11px] font-bold flex items-center gap-1.5 ${
                  caps.npcap_available
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    : 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                }`}
                title={caps.npcap_path || caps.npcap_error || ''}
              >
                <span
                  className={`h-2 w-2 rounded-full ${
                    caps.npcap_available ? 'bg-emerald-400' : 'bg-amber-400'
                  }`}
                />
                {caps.npcap_available ? 'Npcap OK' : 'Npcap no detectado'}
              </span>
            )}
            <SearchableSelect
              value={selectedSourceIp}
              onChange={(val) => {
                setSelectedSourceIp(val);
                if (val) setTarget(subnetFromIp(val));
              }}
              options={[
                { value: '', label: 'NIC: Automática' },
                ...adapters.map((a) => ({
                  value: a.ip,
                  label: `${a.name} · ${a.ip}`,
                  sublabel: a.description || (a.status !== 'Up' ? `Estado: ${a.status}` : undefined),
                  keywords: `${a.name} ${a.ip} ${a.description}`,
                })),
              ]}
              searchPlaceholder="Tarjeta de red / USB Wi-Fi..."
              className="w-full sm:w-[240px]"
              buttonClassName="min-h-[38px] px-3 text-xs font-bold"
              menuWidthClass="min-w-[260px]"
              ariaLabel="Seleccionar tarjeta de red para escaneo"
            />
            <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-300 cursor-pointer px-1">
              <input
                type="checkbox"
                checked={simulate}
                onChange={(e) => setSimulate(e.target.checked)}
                className="h-4 w-4 accent-amber-500"
              />
              Simular
            </label>
          </div>
        </div>
      </div>

      {(mode === 'profinet' || mode === 'ethercat') && (
        <div className="rounded-xl border border-sky-500/35 bg-sky-500/10 px-3.5 py-2.5 text-xs text-slate-200 flex items-start gap-2.5">
          <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
          <div>
            <b>Uso real en planta (Layer-2):</b> para escaneos reales de <b>PROFINET DCP</b> y <b>EtherCAT</b>, desactiva la casilla{' '}
            <b>Simular</b>, selecciona la <b>tarjeta Ethernet</b> conectada a la red de máquina y asegúrate de ejecutar{' '}
            <b>SignalCopilot</b> con permisos suficientes para abrir la interfaz en <b>Npcap</b> (normalmente como{' '}
            <b>Administrador</b> en Windows si Npcap está en modo <i>Admin-only</i>).
          </div>
        </div>
      )}

      {/* ================== IP SCANNER ================== */}
      {mode === 'ip' && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 flex flex-wrap items-center gap-2.5">
            <div className="flex-1 min-w-[220px] max-w-md">
              <input
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') handleScanIp();
                }}
                placeholder="Subred CIDR o rango (ej. 192.168.0.0/24 o 10.61.0.1-50)"
                className="w-full min-h-[42px] rounded-xl border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white focus:border-sky-400 focus:outline-none"
              />
            </div>
            <button
              type="button"
              disabled={ipBusy || !target.trim()}
              onClick={handleScanIp}
              className="min-h-[42px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-xs font-extrabold uppercase tracking-wide flex items-center gap-2"
            >
              <RefreshCw className={`h-4 w-4 ${ipBusy ? 'animate-spin' : ''}`} />
              {ipBusy ? 'Escaneando...' : 'Escanear subred'}
            </button>
            {ipResult && newIpCount > 0 && (
              <button
                type="button"
                disabled={bulkAdding}
                onClick={handleBulkAddIp}
                className="min-h-[42px] px-3.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
              >
                <Plus className="h-4 w-4" />
                {bulkAdding ? 'Añadiendo...' : `Añadir todos los nuevos (${newIpCount})`}
              </button>
            )}
            <div className="relative flex-1 min-w-[180px] max-w-xs ml-auto">
              <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={ipFilter}
                onChange={(e) => setIpFilter(e.target.value)}
                placeholder="Filtrar IP, MAC, fabricante..."
                className="w-full min-h-[42px] rounded-xl border border-slate-700 bg-slate-950 pl-9 pr-3 text-xs text-white focus:border-sky-400 focus:outline-none"
              />
            </div>
          </div>

          {ipResult && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Escaneados</div>
                  <div className="text-2xl font-black font-mono-ind text-white mt-0.5">{ipResult.scanned_count}</div>
                </div>
                <div className="rounded-xl border border-emerald-500/40 bg-slate-900 p-3">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Activos</div>
                  <div className="text-2xl font-black font-mono-ind text-emerald-400 mt-0.5">{ipResult.alive_count}</div>
                </div>
                <div className="rounded-xl border border-sky-500/40 bg-slate-900 p-3">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Nuevos</div>
                  <div className="text-2xl font-black font-mono-ind text-sky-300 mt-0.5">{newIpCount}</div>
                </div>
                <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">
                    Tiempo {ipResult.simulated ? '(Sim)' : '(Real)'}
                  </div>
                  <div className="text-2xl font-black font-mono-ind text-slate-200 mt-0.5">
                    {Math.round(ipResult.elapsed_ms)} ms
                  </div>
                </div>
              </div>

              <DiagnosticsBanner diagnostics={ipResult.diagnostics} label="IP Scanner" />

              {ipResult.missing_project_devices && ipResult.missing_project_devices.length > 0 && (
                <div className="rounded-xl border border-rose-500/50 bg-rose-950/20 px-3.5 py-2.5 flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-extrabold uppercase text-rose-300">Ausentes del proyecto:</span>
                  {ipResult.missing_project_devices.slice(0, 12).map((m) => (
                    <span
                      key={m.ip}
                      className="rounded border border-rose-500/40 bg-rose-950/40 px-2 py-0.5 font-mono-ind text-[11px] font-bold text-rose-200"
                      title={m.name}
                    >
                      {m.tag} · {m.ip}
                    </span>
                  ))}
                  {ipResult.missing_project_devices.length > 12 && (
                    <span className="text-rose-300 font-bold">
                      +{ipResult.missing_project_devices.length - 12} más
                    </span>
                  )}
                </div>
              )}

              <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950 text-slate-400 uppercase text-[10px]">
                    <tr>
                      <th className="px-3.5 py-2.5">IP</th>
                      <th className="px-3.5 py-2.5">Latencia</th>
                      <th className="px-3.5 py-2.5">MAC</th>
                      <th className="px-3.5 py-2.5">Fabricante (OUI)</th>
                      <th className="px-3.5 py-2.5">Puertos industriales</th>
                      <th className="px-3.5 py-2.5">Tipo sugerido</th>
                      <th className="px-3.5 py-2.5">Anomalías</th>
                      <th className="px-3.5 py-2.5 text-right">Acción</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {ipHostsFiltered.map((h) => {
                      const hasAnom = Boolean(h.anomalies && h.anomalies.length > 0);
                      return (
                      <tr key={h.ip} className={hasAnom ? 'bg-rose-950/20' : 'hover:bg-slate-800/40'}>
                        <td className="px-3.5 py-2.5 font-mono-ind font-bold text-sky-300 whitespace-nowrap">
                          <span className="inline-flex items-center gap-2">
                            <span
                              className={`h-2.5 w-2.5 rounded-full ${
                                hasAnom
                                  ? 'bg-amber-400 shadow-[0_0_6px_#fbbf24]'
                                  : 'bg-emerald-400 shadow-[0_0_6px_#34d399]'
                              }`}
                            />
                            {h.ip}
                          </span>
                        </td>
                        <td className={`px-3.5 py-2.5 font-mono-ind whitespace-nowrap ${h.latency_ms !== null && h.latency_ms > 25 ? 'text-amber-300 font-bold' : 'text-slate-300'}`}>
                          {h.latency_ms !== null ? `${h.latency_ms} ms` : '-'}
                        </td>
                        <td className="px-3.5 py-2.5 font-mono-ind text-slate-300 whitespace-nowrap">
                          {h.mac || '-'}
                        </td>
                        <td className="px-3.5 py-2.5 text-slate-200 font-semibold">
                          {h.vendor || <span className="text-slate-500 font-normal">Desconocido</span>}
                        </td>
                        <td className="px-3.5 py-2.5">
                          <div className="flex flex-wrap gap-1">
                            {h.open_ports.length === 0 ? (
                              <span className="text-slate-500">—</span>
                            ) : (
                              h.open_ports.map((p, idx) => (
                                <span
                                  key={p}
                                  className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 font-mono-ind text-[10px] font-bold text-sky-300"
                                >
                                  {h.port_labels[idx] || p}:{p}
                                </span>
                              ))
                            )}
                          </div>
                        </td>
                        <td className="px-3.5 py-2.5">
                          <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-200">
                            {CAT_LABEL[h.category] || h.category}
                          </span>
                        </td>
                        <td className="px-3.5 py-2.5">
                          {hasAnom ? (
                            <div className="flex flex-wrap gap-1">
                              {(h.anomalies ?? []).map((a, i) => (
                                <span
                                  key={i}
                                  className={`rounded px-1.5 py-0.5 text-[10px] font-extrabold ${
                                    a.includes('DUPLICADA') || a.includes('CRÍTICA')
                                      ? 'bg-rose-600 text-white'
                                      : 'bg-amber-500 text-slate-950'
                                  }`}
                                >
                                  {a}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <span className="rounded border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
                              OK
                            </span>
                          )}
                        </td>
                        <td className="px-3.5 py-2.5 text-right whitespace-nowrap">
                          {h.in_project ? (
                            <span className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 text-[11px] font-bold text-emerald-300">
                              <CheckCircle2 className="h-3.5 w-3.5" /> En proyecto
                            </span>
                          ) : (
                            <button
                              type="button"
                              disabled={addingKey === h.ip}
                              onClick={() => handleAddIpHost(h)}
                              className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 bg-sky-500/15 hover:bg-sky-500/25 px-2.5 py-1 text-[11px] font-bold text-sky-300 disabled:opacity-50"
                            >
                              <Plus className="h-3.5 w-3.5" /> Añadir
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {!ipResult && (
            <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400 space-y-1">
              <Wifi className="h-8 w-8 mx-auto text-slate-500 mb-2" />
              <div>Introduce una subred (ej. <b className="font-mono-ind text-slate-200">192.168.0.0/24</b>) o rango (<b className="font-mono-ind text-slate-200">10.61.0.1-50</b>) y pulsa <b>Escanear subred</b>.</div>
              <div className="text-xs text-slate-500">Detecta equipos activos por ICMP + ARP, resuelve fabricante OUI y prueba los puertos S7 (102), OPC UA (4840), EIP/CIP (44818), Modbus (502) y HTTP/HTTPS.</div>
            </div>
          )}
        </div>
      )}

      {/* ================== PROFINET DCP (PRONETA STYLE) ================== */}
      {mode === 'profinet' && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <div className="text-sm font-extrabold text-white flex items-center gap-2">
                <Network className="h-4 w-4 text-sky-400" />
                Escáner PROFINET DCP (Layer-2 · 0x8892)
              </div>
              <div className="text-xs text-slate-400">
                Descubre equipos PROFINET sin necesidad de tener IP configurada, detecta IPs/nombres duplicados y permite hacer parpadear el LED físico.
              </div>
            </div>
            <button
              type="button"
              disabled={pnBusy}
              onClick={handleScanProfinet}
              className="min-h-[42px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-xs font-extrabold uppercase tracking-wide flex items-center gap-2"
            >
              <RefreshCw className={`h-4 w-4 ${pnBusy ? 'animate-spin' : ''}`} />
              {pnBusy ? 'Enviando DCP Identify...' : 'Escanear PROFINET (DCP)'}
            </button>
          </div>

          {pnResult && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Equipos DCP</div>
                  <div className="text-2xl font-black font-mono-ind text-white mt-0.5">{pnResult.device_count}</div>
                </div>
                <div
                  className={`rounded-xl border p-3 ${
                    pnResult.anomaly_count > 0
                      ? 'border-rose-500 bg-rose-950/35 ring-1 ring-rose-500/40'
                      : 'border-emerald-500/40 bg-slate-900'
                  }`}
                >
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Con anomalías</div>
                  <div
                    className={`text-2xl font-black font-mono-ind mt-0.5 ${
                      pnResult.anomaly_count > 0 ? 'text-rose-400' : 'text-emerald-400'
                    }`}
                  >
                    {pnResult.anomaly_count}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-700 bg-slate-900 p-3 col-span-2">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Interfaz</div>
                  <div className="text-xs font-mono-ind text-slate-200 mt-1.5 truncate" title={pnResult.interface}>
                    {pnResult.interface} · {Math.round(pnResult.elapsed_ms)} ms
                  </div>
                </div>
              </div>

              <DiagnosticsBanner diagnostics={pnResult.diagnostics} label="PROFINET DCP" />

              <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950 text-slate-400 uppercase text-[10px]">
                    <tr>
                      <th className="px-3.5 py-2.5">NameOfStation</th>
                      <th className="px-3.5 py-2.5">IP / Máscara</th>
                      <th className="px-3.5 py-2.5">MAC</th>
                      <th className="px-3.5 py-2.5">Fabricante / Tipo</th>
                      <th className="px-3.5 py-2.5">Rol</th>
                      <th className="px-3.5 py-2.5">Estado</th>
                      <th className="px-3.5 py-2.5 text-right">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {pnResult.devices.map((d) => {
                      const hasErr = d.anomalies.length > 0;
                      const canAdd = Boolean(d.ip && d.ip !== '0.0.0.0' && !d.in_project);
                      return (
                        <tr
                          key={d.mac}
                          className={hasErr ? 'bg-rose-950/25' : 'hover:bg-slate-800/40'}
                        >
                          <td className="px-3.5 py-2.5 font-mono-ind font-bold text-white whitespace-nowrap">
                            {d.name_of_station || (
                              <span className="text-rose-300 italic">(sin nombre)</span>
                            )}
                          </td>
                          <td className="px-3.5 py-2.5 font-mono-ind whitespace-nowrap">
                            <div className={d.ip === '0.0.0.0' || !d.ip ? 'text-rose-300 font-bold' : 'text-sky-300 font-bold'}>
                              {d.ip || '0.0.0.0'}
                            </div>
                            {d.netmask && d.netmask !== '0.0.0.0' && (
                              <div className="text-[10px] text-slate-400">{d.netmask}</div>
                            )}
                          </td>
                          <td className="px-3.5 py-2.5 font-mono-ind text-slate-300 whitespace-nowrap">
                            {d.mac}
                          </td>
                          <td className="px-3.5 py-2.5">
                            <div className="font-semibold text-slate-200">{d.vendor || '-'}</div>
                            <div className="text-[11px] text-slate-400">{d.device_type || '-'}</div>
                          </td>
                          <td className="px-3.5 py-2.5">
                            <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-bold text-slate-200">
                              {d.role}
                            </span>
                          </td>
                          <td className="px-3.5 py-2.5">
                            {hasErr ? (
                              <div className="flex flex-wrap gap-1">
                                {d.anomalies.map((a, i) => (
                                  <span
                                    key={i}
                                    className="rounded bg-rose-600 px-1.5 py-0.5 text-[10px] font-extrabold text-white"
                                  >
                                    {a}
                                  </span>
                                ))}
                              </div>
                            ) : (
                              <span className="rounded border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
                                OK
                              </span>
                            )}
                          </td>
                          <td className="px-3.5 py-2.5 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() => openPnEditor(d)}
                                className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 bg-sky-500/15 hover:bg-sky-500/25 px-2.5 py-1 text-[11px] font-bold text-sky-300"
                                title="Asignar IP o NameOfStation mediante PROFINET DCP Set"
                              >
                                <Pencil className="h-3.5 w-3.5" /> Config. IP/Nombre
                              </button>
                              <button
                                type="button"
                                disabled={flashingMac === d.mac}
                                onClick={() => handleFlashLed(d)}
                                className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/15 hover:bg-amber-500/25 px-2.5 py-1 text-[11px] font-bold text-amber-300 disabled:opacity-50"
                                title="Hacer parpadear el LED físico del equipo (DCP Signal)"
                              >
                                <Lightbulb className="h-3.5 w-3.5" /> Parpadear LED
                              </button>
                              {d.in_project ? (
                                <span className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-2 py-1 text-[10px] font-bold text-emerald-300">
                                  OK
                                </span>
                              ) : canAdd ? (
                                <button
                                  type="button"
                                  disabled={addingKey === d.mac}
                                  onClick={() => handleAddProfinetDevice(d)}
                                  className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 bg-sky-500/15 hover:bg-sky-500/25 px-2 py-1 text-[11px] font-bold text-sky-300 disabled:opacity-50"
                                >
                                  <Plus className="h-3.5 w-3.5" /> Añadir
                                </button>
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {!pnResult && (
            <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400 space-y-1">
              <Network className="h-8 w-8 mx-auto text-slate-500 mb-2" />
              <div>Pulsa <b>Escanear PROFINET (DCP)</b> para lanzar un multicast <span className="font-mono-ind">01:0E:CF:00:00:00</span> estilo PRONETA.</div>
              <div className="text-xs text-slate-500">En planta, desactiva <b>Simular</b> y selecciona la tarjeta Ethernet conectada a la red PROFINET de máquina.</div>
            </div>
          )}

          {editingPn && (
            <div
              className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
              onClick={() => setEditingPn(null)}
            >
              <div
                className="w-full max-w-lg rounded-2xl border border-slate-700 bg-slate-900 p-5 space-y-4 shadow-2xl"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-extrabold text-white flex items-center gap-2">
                      <Pencil className="h-4 w-4 text-sky-400" />
                      PROFINET DCP Set — {editingPn.vendor || 'Equipo'}
                    </h3>
                    <div className="text-xs font-mono-ind text-slate-400 mt-0.5">
                      MAC: {editingPn.mac} · {editingPn.device_type || editingPn.role}
                      {simulate && <span className="ml-2 text-amber-300 font-bold">(Simulado)</span>}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setEditingPn(null)}
                    className="rounded-lg px-2 py-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                  >
                    ✕
                  </button>
                </div>

                <label className="flex items-center gap-2 text-xs font-semibold text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={pnPermanent}
                    onChange={(e) => setPnPermanent(e.target.checked)}
                    className="h-4 w-4 accent-sky-500"
                  />
                  Guardar de forma permanente en memoria no volátil del equipo
                </label>

                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-2.5">
                  <div className="text-xs font-extrabold uppercase tracking-wide text-slate-300">
                    1. NameOfStation (RFC 1035 / minúsculas)
                  </div>
                  <div className="flex gap-2">
                    <input
                      value={pnNameDraft}
                      onChange={(e) => setPnNameDraft(e.target.value)}
                      placeholder="ej. et200sp-armario-1"
                      className="flex-1 min-h-[40px] rounded-lg border border-slate-700 bg-slate-900 px-3 text-xs font-mono-ind text-white"
                    />
                    <button
                      type="button"
                      disabled={pnSaving || !pnNameDraft.trim()}
                      onClick={handleSavePnName}
                      className="min-h-[40px] px-3.5 rounded-lg bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-slate-950 text-xs font-extrabold"
                    >
                      Asignar Nombre
                    </button>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-2.5">
                  <div className="text-xs font-extrabold uppercase tracking-wide text-slate-300">
                    2. Parámetros IP (DCP Set IP)
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <div>
                      <label className="block text-[10px] font-bold uppercase text-slate-400 mb-1">IP</label>
                      <input
                        value={pnIpDraft}
                        onChange={(e) => setPnIpDraft(e.target.value)}
                        placeholder="192.168.0.10"
                        className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-900 px-2.5 text-xs font-mono-ind text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold uppercase text-slate-400 mb-1">Máscara</label>
                      <input
                        value={pnMaskDraft}
                        onChange={(e) => setPnMaskDraft(e.target.value)}
                        placeholder="255.255.255.0"
                        className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-900 px-2.5 text-xs font-mono-ind text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold uppercase text-slate-400 mb-1">Gateway</label>
                      <input
                        value={pnGwDraft}
                        onChange={(e) => setPnGwDraft(e.target.value)}
                        placeholder="0.0.0.0"
                        className="w-full min-h-[38px] rounded-lg border border-slate-700 bg-slate-900 px-2.5 text-xs font-mono-ind text-white"
                      />
                    </div>
                  </div>
                  <div className="flex justify-end">
                    <button
                      type="button"
                      disabled={pnSaving || !pnIpDraft.trim()}
                      onClick={handleSavePnIp}
                      className="min-h-[40px] px-4 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-xs font-extrabold"
                    >
                      Asignar IP
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ================== ETHERCAT ANALYZER ================== */}
      {mode === 'ethercat' && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <div className="text-sm font-extrabold text-white flex items-center gap-2">
                <Cpu className="h-4 w-4 text-sky-400" />
                Analizador EtherCAT (Layer-2 · 0x88A4)
              </div>
              <div className="text-xs text-slate-400">
                Lee esclavos en cadena mediante tramas BRD/APRD: estado AL (INIT/PRE-OP/SAFE-OP/OP), código de error, enlaces DL (P0–P3) y contadores RX/CRC.
              </div>
            </div>
            <button
              type="button"
              disabled={ecatBusy}
              onClick={handleScanEthercat}
              className="min-h-[42px] px-4 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-xs font-extrabold uppercase tracking-wide flex items-center gap-2"
            >
              <RefreshCw className={`h-4 w-4 ${ecatBusy ? 'animate-spin' : ''}`} />
              {ecatBusy ? 'Leyendo cadena...' : 'Escanear bus EtherCAT'}
            </button>
          </div>

          {ecatResult && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Esclavos</div>
                  <div className="text-2xl font-black font-mono-ind text-white mt-0.5">{ecatResult.slave_count}</div>
                </div>
                <div className="rounded-xl border border-emerald-500/40 bg-slate-900 p-3">
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">En OP</div>
                  <div className="text-2xl font-black font-mono-ind text-emerald-400 mt-0.5">{ecatResult.op_count}</div>
                </div>
                <div
                  className={`rounded-xl border p-3 ${
                    ecatResult.error_count > 0
                      ? 'border-rose-500 bg-rose-950/35 ring-1 ring-rose-500/40'
                      : 'border-slate-700 bg-slate-900'
                  }`}
                >
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Con error</div>
                  <div
                    className={`text-2xl font-black font-mono-ind mt-0.5 ${
                      ecatResult.error_count > 0 ? 'text-rose-400' : 'text-emerald-400'
                    }`}
                  >
                    {ecatResult.error_count}
                  </div>
                </div>
                <div
                  className={`rounded-xl border p-3 ${
                    ecatResult.total_rx_errors > 0
                      ? 'border-amber-500/50 bg-amber-950/25'
                      : 'border-slate-700 bg-slate-900'
                  }`}
                >
                  <div className="text-[11px] font-bold uppercase tracking-wide text-slate-400">Errores RX / CRC</div>
                  <div
                    className={`text-2xl font-black font-mono-ind mt-0.5 ${
                      ecatResult.total_rx_errors > 0 ? 'text-amber-300' : 'text-emerald-400'
                    }`}
                  >
                    {ecatResult.total_rx_errors}
                  </div>
                </div>
              </div>

              <DiagnosticsBanner diagnostics={ecatResult.diagnostics} label="EtherCAT" />

              {/* Visual Daisy-Chain Topology */}
              <section className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-extrabold uppercase tracking-wide text-slate-300">
                    Topología en cadena (Daisy-Chain)
                  </h3>
                  <span className="text-[11px] font-mono-ind text-slate-400">
                    {ecatResult.interface} · {Math.round(ecatResult.elapsed_ms)} ms
                  </span>
                </div>
                <div className="flex items-stretch gap-2 overflow-x-auto pb-2">
                  <div className="shrink-0 rounded-xl border border-sky-500/40 bg-slate-950 px-3 py-2.5 flex flex-col justify-center items-center min-w-[100px]">
                    <span className="text-[10px] font-extrabold uppercase text-sky-300">Master</span>
                    <span className="font-mono-ind text-[11px] text-slate-400 mt-0.5">PC / PLC</span>
                  </div>
                  {ecatResult.slaves.map((s) => {
                    const hasErr = s.al_error_flag || s.al_state !== 'OP' || s.total_rx_errors > 0;
                    const isSel = selectedSlavePos === s.position;
                    return (
                      <div key={s.position} className="flex items-center gap-2 shrink-0">
                        <ArrowRight className={`h-4 w-4 ${hasErr ? 'text-rose-400' : 'text-emerald-400'}`} />
                        <button
                          type="button"
                          onClick={() => setSelectedSlavePos(s.position)}
                          className={`rounded-xl border-2 px-3 py-2.5 text-left min-w-[165px] max-w-[190px] transition ${
                            hasErr
                              ? 'border-rose-500 bg-rose-950/35 ring-1 ring-rose-500/40'
                              : isSel
                                ? 'border-sky-400 bg-slate-950 ring-2 ring-sky-400/30'
                                : 'border-slate-700 bg-slate-950 hover:border-amber-500/60'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-mono-ind text-[10px] font-bold text-slate-400">
                              #{s.position} · {s.station_addr}
                            </span>
                            <span
                              className={`rounded px-1.5 py-0.5 text-[9px] font-black uppercase ${
                                s.al_state === 'OP' && !s.al_error_flag
                                  ? 'bg-emerald-500/20 text-emerald-300'
                                  : 'bg-rose-600 text-white'
                              }`}
                            >
                              {s.al_state}
                            </span>
                          </div>
                          <div className="text-xs font-extrabold text-white truncate mt-1" title={s.name}>
                            {s.name}
                          </div>
                          <div className="text-[10px] text-slate-400 truncate">{s.vendor}</div>
                          <div className="flex items-center justify-between gap-1 mt-2 pt-1.5 border-t border-slate-800">
                            <div className="flex items-center gap-1">
                              {s.dl_ports.slice(0, 2).map((p) => (
                                <span
                                  key={p.port}
                                  className={`rounded px-1 py-0.5 text-[9px] font-mono-ind font-bold ${
                                    p.link
                                      ? 'bg-emerald-500/20 text-emerald-300'
                                      : 'bg-slate-800 text-slate-500'
                                  }`}
                                >
                                  P{p.port}
                                </span>
                              ))}
                            </div>
                            {s.total_rx_errors > 0 ? (
                              <span className="text-[10px] font-extrabold text-rose-300 flex items-center gap-0.5">
                                <AlertTriangle className="h-3 w-3" /> {s.total_rx_errors} RX
                              </span>
                            ) : (
                              <span className="text-[10px] text-emerald-400 font-semibold">0 err</span>
                            )}
                          </div>
                        </button>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* Slave Table */}
              <div className="rounded-2xl border border-slate-800 bg-slate-900 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950 text-slate-400 uppercase text-[10px]">
                    <tr>
                      <th className="px-3.5 py-2.5">Pos</th>
                      <th className="px-3.5 py-2.5">Direcciones</th>
                      <th className="px-3.5 py-2.5">Esclavo / Fabricante</th>
                      <th className="px-3.5 py-2.5">Estado AL</th>
                      <th className="px-3.5 py-2.5">Código AL</th>
                      <th className="px-3.5 py-2.5">Enlaces DL</th>
                      <th className="px-3.5 py-2.5">Errores RX / CRC</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {ecatResult.slaves.map((s) => {
                      const hasErr = s.al_error_flag || s.al_state !== 'OP' || s.total_rx_errors > 0;
                      const isSel = selectedSlavePos === s.position;
                      return (
                        <tr
                          key={s.position}
                          onClick={() => setSelectedSlavePos(s.position)}
                          className={`cursor-pointer ${
                            hasErr
                              ? 'bg-rose-950/25'
                              : isSel
                                ? 'bg-slate-800/60'
                                : 'hover:bg-slate-800/40'
                          }`}
                        >
                          <td className="px-3.5 py-2.5 font-mono-ind font-bold text-slate-300">#{s.position}</td>
                          <td className="px-3.5 py-2.5 font-mono-ind text-[11px] whitespace-nowrap">
                            <div className="text-sky-300 font-bold">{s.station_addr}</div>
                            <div className="text-slate-400">{s.auto_inc_addr}</div>
                          </td>
                          <td className="px-3.5 py-2.5">
                            <div className="font-bold text-white">{s.name}</div>
                            <div className="text-[11px] text-slate-400">{s.vendor}</div>
                          </td>
                          <td className="px-3.5 py-2.5">
                            <span
                              className={`rounded px-2 py-0.5 text-[10px] font-black uppercase ${
                                s.al_state === 'OP' && !s.al_error_flag
                                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                                  : 'bg-rose-600 text-white'
                              }`}
                            >
                              {s.al_state}
                            </span>
                          </td>
                          <td className="px-3.5 py-2.5">
                            <div className={`font-mono-ind font-bold ${s.al_status_code !== '0x0000' ? 'text-rose-300' : 'text-slate-400'}`}>
                              {s.al_status_code}
                            </div>
                            <div className="text-[11px] text-slate-300">{s.al_status_text}</div>
                          </td>
                          <td className="px-3.5 py-2.5">
                            <div className="flex items-center gap-1">
                              {s.dl_ports.map((p) => (
                                <span
                                  key={p.port}
                                  className={`rounded px-1.5 py-0.5 font-mono-ind text-[10px] font-bold ${
                                    p.link
                                      ? 'bg-emerald-500/20 text-emerald-300'
                                      : 'bg-slate-800 text-slate-500'
                                  }`}
                                >
                                  P{p.port}
                                </span>
                              ))}
                            </div>
                          </td>
                          <td className="px-3.5 py-2.5 font-mono-ind">
                            {s.total_rx_errors === 0 ? (
                              <span className="text-emerald-400 font-semibold">0</span>
                            ) : (
                              <div className="space-y-0.5">
                                <span className="text-rose-300 font-extrabold">{s.total_rx_errors} total</span>
                                <div className="text-[10px] text-amber-300">
                                  {s.rx_errors
                                    .filter((e) => e.invalid_frames > 0 || e.rx_errors > 0)
                                    .map((e) => `P${e.port}: ${e.invalid_frames} inv / ${e.rx_errors} crc`)
                                    .join(' · ')}
                                </div>
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {!ecatResult && (
            <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400 space-y-1">
              <Cpu className="h-8 w-8 mx-auto text-slate-500 mb-2" />
              <div>Pulsa <b>Escanear bus EtherCAT</b> para interrogar la cadena con tramas EtherType <span className="font-mono-ind">0x88A4</span>.</div>
              <div className="text-xs text-slate-500">Visualiza el estado AL, enlaces P0–P3 y detecta cables degradados con errores RX/CRC en campo.</div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
