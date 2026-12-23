import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, GitBranch, Info, RefreshCw, Save, ShieldAlert, Wifi } from 'lucide-react';
import { api } from '../../api/client';
import { SearchableSelect } from '../common/SearchableSelect';
import { useProjectStore, useUiStore } from '../../store/stores';
import { useI18n } from '../../i18n';
import type {
  NetworkAdapter,
  NetworkDiagnosticIssue,
  TopologyLink,
  TopologyNode,
  TopologyScanResponse,
} from '../../types';

function DiagnosticsList({ diagnostics }: { diagnostics?: NetworkDiagnosticIssue[] }) {
  const list = diagnostics ?? [];
  if (list.length === 0) return null;
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-2">
      {list.map((d, i) => (
        <div
          key={`${d.code}-${i}`}
          className={`rounded-xl border p-3 text-xs ${
            d.severity === 'CRITICAL'
              ? 'border-rose-500 bg-rose-950/30'
              : d.severity === 'WARNING'
                ? 'border-amber-500/50 bg-amber-950/20'
                : 'border-sky-500/35 bg-sky-500/10'
          }`}
        >
          <div className="font-extrabold text-white flex items-center gap-1.5">
            {d.severity === 'CRITICAL' && <ShieldAlert className="h-4 w-4 text-rose-400" />}
            {d.severity === 'WARNING' && <AlertTriangle className="h-4 w-4 text-amber-400" />}
            {d.severity === 'INFO' && <Info className="h-4 w-4 text-sky-400" />}
            {d.title}
          </div>
          <div className="text-slate-200 mt-1">{d.detail}</div>
          <div className="text-[11px] text-slate-400 mt-1">{d.recommendation}</div>
        </div>
      ))}
    </div>
  );
}

function shortName(node: TopologyNode | undefined): string {
  if (!node) return '?';
  const name = node.name || node.ip || node.id;
  return name.length > 22 ? `${name.slice(0, 21)}…` : name;
}

function TopologyGraph({ result }: { result: TopologyScanResponse }) {
  const layout = useMemo(() => {
    const nodeById = new Map(result.nodes.map((n) => [n.id, n]));
    const leftIds: string[] = [];
    const rightIds: string[] = [];
    result.links.forEach((l) => {
      if (!leftIds.includes(l.local_node)) leftIds.push(l.local_node);
      if (!rightIds.includes(l.remote_node)) rightIds.push(l.remote_node);
    });
    if (leftIds.length === 0) {
      result.nodes
        .filter((n) => n.kind !== 'local')
        .slice(0, 12)
        .forEach((n) => {
          if (!rightIds.includes(n.id)) rightIds.push(n.id);
        });
    }
    const rows = Math.max(leftIds.length, rightIds.length, 1);
    const height = Math.max(170, rows * 62 + 30);
    const yFor = (idx: number, count: number) => {
      if (count <= 1) return height / 2;
      const top = 34;
      const bottom = height - 34;
      return top + (idx * (bottom - top)) / (count - 1);
    };
    const leftY = new Map(leftIds.map((id, i) => [id, yFor(i, leftIds.length)]));
    const rightY = new Map(rightIds.map((id, i) => [id, yFor(i, rightIds.length)]));
    return { nodeById, leftIds, rightIds, height, leftY, rightY };
  }, [result]);

  if (result.links.length === 0 && result.nodes.filter((n) => n.kind !== 'local').length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-950/40 p-8 text-center text-xs text-slate-400">
        No se han descubierto vecinos. Activa LLDP en el switch, revisa la NIC seleccionada o prueba con
        «Simular».
      </div>
    );
  }

  const { nodeById, leftIds, rightIds, height, leftY, rightY } = layout;
  return (
    <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-950/50 p-2">
      <svg viewBox={`0 0 760 ${height}`} className="min-w-[720px] w-full" style={{ height }}>
        {result.links.map((l, i) => {
          const ly = leftY.get(l.local_node) ?? height / 2;
          const ry = rightY.get(l.remote_node) ?? height / 2;
          const remote = nodeById.get(l.remote_node);
          const inProject = Boolean(remote?.in_project);
          return (
            <g key={`${l.local_node}-${l.remote_node}-${i}`}>
              <path
                d={`M 160 ${ly} C 330 ${ly}, 440 ${ry}, 570 ${ry}`}
                fill="none"
                stroke={inProject ? '#34d399' : '#fbbf24'}
                strokeWidth="1.6"
                opacity="0.8"
              />
              <text x="170" y={ly - 5} fontSize="9" fill="#94a3b8" fontFamily="Segoe UI, sans-serif">
                {l.local_port}
              </text>
              <text x="452" y={ry - 5} fontSize="9" fill="#94a3b8" fontFamily="Segoe UI, sans-serif">
                {l.remote_port}
              </text>
            </g>
          );
        })}
        {leftIds.map((id) => {
          const node = nodeById.get(id);
          const y = leftY.get(id) ?? height / 2;
          return (
            <g key={id}>
              <rect x="8" y={y - 19} width="152" height="38" rx="9" fill="#0f172a" stroke="#334155" />
              <text x="18" y={y - 4} fontSize="10" fontWeight="700" fill="#e2e8f0" fontFamily="Segoe UI, sans-serif">
                {shortName(node)}
              </text>
              <text x="18" y={y + 10} fontSize="9" fill="#94a3b8" fontFamily="Consolas, monospace">
                {node?.ip || node?.kind || ''}
              </text>
              {node?.name && <title>{node.name}</title>}
            </g>
          );
        })}
        {rightIds.map((id) => {
          const node = nodeById.get(id);
          const y = rightY.get(id) ?? height / 2;
          const inProject = Boolean(node?.in_project);
          return (
            <g key={id}>
              <rect
                x="570"
                y={y - 19}
                width="184"
                height="38"
                rx="9"
                fill={inProject ? '#052e2b' : '#3b2a08'}
                stroke={inProject ? '#34d399' : '#fbbf24'}
              />
              <text x="580" y={y - 4} fontSize="10" fontWeight="700" fill="#e2e8f0" fontFamily="Segoe UI, sans-serif">
                {shortName(node)}
              </text>
              <text x="580" y={y + 10} fontSize="9" fill="#94a3b8" fontFamily="Consolas, monospace">
                {node?.ip || (node?.category ? node.category : '')}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function TopologyPanel() {
  const { t } = useI18n();
  const { activeProjectId } = useProjectStore();
  const { showToast } = useUiStore();
  const [adapters, setAdapters] = useState<NetworkAdapter[]>([]);
  const [sourceIp, setSourceIp] = useState('');
  const [community, setCommunity] = useState('public');
  const [snmpVersion, setSnmpVersion] = useState('2c');
  const [snmpUser, setSnmpUser] = useState('');
  const [authProto, setAuthProto] = useState('sha');
  const [authPass, setAuthPass] = useState('');
  const [privProto, setPrivProto] = useState('none');
  const [privPass, setPrivPass] = useState('');
  const [snmpTargets, setSnmpTargets] = useState('');
  const [simulate, setSimulate] = useState(false);
  const [busy, setBusy] = useState(false);
  const [savingBase, setSavingBase] = useState(false);
  const [result, setResult] = useState<TopologyScanResponse | null>(null);
  const [diagnostics, setDiagnostics] = useState<NetworkDiagnosticIssue[]>([]);

  useEffect(() => {
    api
      .listNetworkAdapters()
      .then((r) => setAdapters(r.adapters))
      .catch(() => setAdapters([]));
    if (!activeProjectId) return;
    setResult(null);
    api
      .getTopologyLatest(activeProjectId)
      .then((res) => {
        if (res.snapshot) setResult(res.snapshot);
      })
      .catch(() => undefined);
    api
      .listNetworkDevices(activeProjectId)
      .then((res) => {
        const switches = res.devices
          .filter((d) => d.category === 'switch' && d.ip_address)
          .map((d) => d.ip_address);
        setSnmpTargets(switches.join(', '));
      })
      .catch(() => setSnmpTargets(''));
  }, [activeProjectId]);

  const scan = async () => {
    if (!activeProjectId) return;
    setBusy(true);
    try {
      const targets = snmpTargets
        .split(/[,;\n ]+/)
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await api.scanTopology(activeProjectId, {
        source_ip: sourceIp || null,
        community: community.trim() || 'public',
        listen_sec: 2.0,
        simulate,
        snmp_targets: targets,
        snmp_version: snmpVersion,
        snmp_username: snmpUser.trim(),
        snmp_auth_protocol: authProto,
        snmp_auth_password: authPass,
        snmp_priv_protocol: privProto,
        snmp_priv_password: privPass,
      });
      setResult(res);
      showToast(
        `Topología: ${res.nodes.length} nodos, ${res.links.length} enlaces · ${res.unexpected_count} no registrados`,
        res.unexpected_count > 0 ? 'warn' : 'ok',
      );
    } catch (e) {
      showToast(`Error escaneando topología: ${(e as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const saveBaseline = async () => {
    if (!activeProjectId || !result) return;
    setSavingBase(true);
    try {
      const res = await api.saveTopologyBaseline(activeProjectId, result);
      showToast(`Referencia guardada (${res.node_count} nodos / ${res.link_count} enlaces)`, 'ok');
      setResult({
        ...result,
        changes: {
          ...result.changes,
          baseline_available: true,
          baseline_at: res.created_at,
          added_nodes: [],
          removed_nodes: [],
          added_links: [],
          removed_links: [],
        },
      });
    } catch (e) {
      showToast(`Error guardando referencia: ${(e as Error).message}`, 'error');
    } finally {
      setSavingBase(false);
    }
  };

  const loadBaseline = async () => {
    if (!activeProjectId) return;
    try {
      const res = await api.getTopologyBaseline(activeProjectId);
      if (!res.baseline) {
        showToast('No hay topología de referencia guardada', 'info');
        return;
      }
      setResult(res.baseline);
      setDiagnostics(res.baseline.diagnostics || []);
      showToast('Topología de referencia cargada', 'info');
    } catch (e) {
      showToast(`Error cargando referencia: ${(e as Error).message}`, 'error');
    }
  };

  const nodeById = useMemo(() => new Map((result?.nodes ?? []).map((n) => [n.id, n])), [result]);
  const missing = result?.missing_in_project ?? [];
  const unexpected = result?.unexpected ?? [];
  const changes = result?.changes;

  if (!activeProjectId) {
    return <div className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">Selecciona un proyecto.</div>;
  }

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-extrabold text-white flex items-center gap-2">
              <GitBranch className="h-5 w-5 text-sky-400" /> {t('topology.title')}
            </h2>
            <p className="text-[11px] text-slate-400">
              Captura LLDP pasiva en la NIC seleccionada y consulta LLDP-MIB por SNMP v2c a los switches. Compara los vecinos con el inventario del proyecto.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={loadBaseline}
              className="min-h-[40px] px-3 rounded-lg border border-slate-700 bg-slate-950 hover:bg-slate-800 text-slate-200 text-xs font-bold"
            >
              Cargar referencia
            </button>
            <button
              type="button"
              onClick={() => void saveBaseline()}
              disabled={!result || savingBase || result.simulated}
              title={result?.simulated ? 'Guarda una captura real como referencia (desactiva Simular)' : 'Guardar la topología actual como referencia'}
              className="min-h-[40px] px-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20 disabled:opacity-40 text-emerald-300 text-xs font-bold flex items-center gap-1.5"
            >
              <Save className="h-4 w-4" /> {savingBase ? 'Guardando...' : 'Guardar como referencia'}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <SearchableSelect
            value={sourceIp}
            onChange={setSourceIp}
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
            buttonClassName="min-h-[40px] px-3 text-xs font-bold"
            menuWidthClass="min-w-[260px]"
            ariaLabel="NIC para captura LLDP"
          />
          <select
            value={snmpVersion}
            onChange={(e) => setSnmpVersion(e.target.value)}
            className="min-h-[40px] rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs font-bold text-white"
            aria-label="Versión SNMP"
          >
            <option value="2c">SNMP v2c</option>
            <option value="3">SNMP v3 (USM)</option>
          </select>
          {snmpVersion === '2c' ? (
            <input
              value={community}
              onChange={(e) => setCommunity(e.target.value)}
              placeholder="Comunidad SNMP (public)"
              className="min-h-[40px] w-[170px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
            />
          ) : (
            <input
              value={snmpUser}
              onChange={(e) => setSnmpUser(e.target.value)}
              placeholder="Usuario SNMPv3"
              className="min-h-[40px] w-[160px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
            />
          )}
          <input
            value={snmpTargets}
            onChange={(e) => setSnmpTargets(e.target.value)}
            placeholder="IPs SNMP de switches (coma o espacio)"
            className="min-h-[40px] flex-1 min-w-[240px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
          />
          <label className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer">
            <input type="checkbox" checked={simulate} onChange={(e) => setSimulate(e.target.checked)} className="h-4 w-4 accent-amber-500" />
            Simular
          </label>
          <button
            type="button"
            onClick={() => void scan()}
            disabled={busy}
            className="min-h-[40px] px-4 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-xs font-extrabold flex items-center gap-2"
          >
            <RefreshCw className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} /> {busy ? 'Escaneando...' : 'Escanear topología'}
          </button>
        </div>
        {snmpVersion === '3' && (
          <div className="flex flex-wrap items-center gap-2.5 rounded-lg border border-slate-800 bg-slate-950/50 p-2.5">
            <label className="text-[10px] font-bold uppercase text-slate-500">Autenticación</label>
            <select
              value={authProto}
              onChange={(e) => setAuthProto(e.target.value)}
              className="min-h-[36px] rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs font-bold text-white"
              aria-label="Protocolo de autenticación SNMPv3"
            >
              <option value="none">Sin auth</option>
              <option value="md5">MD5</option>
              <option value="sha">SHA-1</option>
              <option value="sha224">SHA-224</option>
              <option value="sha256">SHA-256</option>
              <option value="sha384">SHA-384</option>
              <option value="sha512">SHA-512</option>
            </select>
            <input
              type="password"
              value={authPass}
              onChange={(e) => setAuthPass(e.target.value)}
              placeholder="Contraseña auth"
              className="min-h-[36px] w-[160px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
              autoComplete="off"
            />
            <label className="text-[10px] font-bold uppercase text-slate-500">Privacidad</label>
            <select
              value={privProto}
              onChange={(e) => setPrivProto(e.target.value)}
              className="min-h-[36px] rounded-lg border border-slate-700 bg-slate-950 px-2 text-xs font-bold text-white"
              aria-label="Protocolo de privacidad SNMPv3"
            >
              <option value="none">Sin priv</option>
              <option value="des">DES</option>
              <option value="aes">AES-128</option>
            </select>
            <input
              type="password"
              value={privPass}
              onChange={(e) => setPrivPass(e.target.value)}
              placeholder="Contraseña priv"
              className="min-h-[36px] w-[160px] rounded-lg border border-slate-700 bg-slate-950 px-3 text-xs font-mono-ind text-white"
              autoComplete="off"
            />
            <span className="text-[10px] text-slate-500">USM: authNoPriv o authPriv; no se guarda la contraseña.</span>
          </div>
        )}
        {!simulate && (
          <div className="text-[11px] text-slate-500">
            LLDP pasivo requiere Npcap y normalmente permisos de administrador; SNMP usa UDP/161 (v2c por comunidad o v3 con USM).
          </div>
        )}
      </div>

      {result && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
            <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
              <div className="text-[10px] font-bold uppercase text-slate-400">Nodos</div>
              <div className="text-2xl font-black font-mono-ind text-white">{result.nodes.length}</div>
            </div>
            <div className="rounded-xl border border-emerald-500/40 bg-slate-900 p-3">
              <div className="text-[10px] font-bold uppercase text-slate-400">En proyecto</div>
              <div className="text-2xl font-black font-mono-ind text-emerald-400">{result.matched_count}</div>
            </div>
            <div className="rounded-xl border border-amber-500/40 bg-slate-900 p-3">
              <div className="text-[10px] font-bold uppercase text-slate-400">No registrados</div>
              <div className="text-2xl font-black font-mono-ind text-amber-300">{result.unexpected_count}</div>
            </div>
            <div className="rounded-xl border border-rose-500/40 bg-slate-900 p-3">
              <div className="text-[10px] font-bold uppercase text-slate-400">No vistos</div>
              <div className="text-2xl font-black font-mono-ind text-rose-300">{result.missing_count}</div>
            </div>
            <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
              <div className="text-[10px] font-bold uppercase text-slate-400">Enlaces</div>
              <div className="text-2xl font-black font-mono-ind text-sky-300">{result.links.length}</div>
            </div>
          </div>

          <div className="text-[11px] text-slate-400 flex flex-wrap items-center gap-3">
            <span>
              Interfaz: <b className="text-slate-200">{result.interface || '—'}</b>
            </span>
            <span>
              Origen: <b className="text-slate-200">{result.source_ip || '—'}</b>
            </span>
            <span>
              Tiempo: <b className="text-slate-200">{Math.round(result.elapsed_ms)} ms</b>
            </span>
            {result.simulated && (
              <span className="rounded bg-amber-500/20 px-2 py-0.5 font-bold text-amber-300">SIMULADO</span>
            )}
          </div>

          {diagnostics.length > 0 && <DiagnosticsList diagnostics={diagnostics} />}
          <DiagnosticsList diagnostics={result.diagnostics} />

          <TopologyGraph result={result} />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2">
              <h3 className="text-sm font-extrabold text-white flex items-center gap-2">
                <Wifi className="h-4 w-4 text-sky-400" /> Enlaces y puertos
              </h3>
              {result.links.length === 0 ? (
                <div className="text-xs text-slate-500">Sin enlaces descubiertos.</div>
              ) : (
                <div className="max-h-80 overflow-auto rounded-xl border border-slate-800">
                  <table className="w-full text-left text-[11px]">
                    <thead className="sticky top-0 bg-slate-950 text-[10px] uppercase text-slate-400">
                      <tr>
                        <th className="px-2.5 py-2">Origen</th>
                        <th className="px-2.5 py-2">Puerto local</th>
                        <th className="px-2.5 py-2">Vecino</th>
                        <th className="px-2.5 py-2">Puerto remoto</th>
                        <th className="px-2.5 py-2">Vía</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800">
                      {result.links.map((l, i) => {
                        const local = nodeById.get(l.local_node);
                        const remote = nodeById.get(l.remote_node);
                        return (
                          <tr key={i} className="hover:bg-slate-800/30">
                            <td className="px-2.5 py-1.5 text-slate-200">{local?.name || l.local_node}</td>
                            <td className="px-2.5 py-1.5 font-mono-ind text-sky-300">
                              {l.local_port}
                              {l.local_port_desc ? ` · ${l.local_port_desc}` : ''}
                            </td>
                            <td className="px-2.5 py-1.5 text-slate-200">
                              {remote?.name || l.remote_node}
                              {remote?.ip ? <span className="text-slate-500"> · {remote.ip}</span> : null}
                            </td>
                            <td className="px-2.5 py-1.5 font-mono-ind text-slate-300">
                              {l.remote_port}
                              {l.remote_port_desc ? ` · ${l.remote_port_desc}` : ''}
                            </td>
                            <td className="px-2.5 py-1.5 uppercase text-[10px] text-slate-400">{l.discovered_by || '—'}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2">
                <h3 className="text-sm font-extrabold text-white flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-amber-400" /> Discrepancias con el proyecto
                </h3>
                {missing.length === 0 && unexpected.length === 0 ? (
                  <div className="text-xs text-emerald-300 flex items-center gap-1.5">
                    <CheckCircle2 className="h-4 w-4" /> Todos los equipos del inventario aparecen en la topología.
                  </div>
                ) : (
                  <>
                    {unexpected.length > 0 && (
                      <div className="text-xs">
                        <div className="font-bold text-amber-300 mb-1">Descubiertos no registrados:</div>
                        <div className="flex flex-wrap gap-1.5">
                          {unexpected.slice(0, 20).map((n) => (
                            <span key={n.id} className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono-ind text-[10px] text-amber-200">
                              {n.name}
                              {n.ip ? ` · ${n.ip}` : ''}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                    {missing.length > 0 && (
                      <div className="text-xs">
                        <div className="font-bold text-rose-300 mb-1">Del proyecto no vistos:</div>
                        <div className="flex flex-wrap gap-1.5">
                          {missing.slice(0, 24).map((d) => (
                            <span key={d.id} className="rounded border border-rose-500/40 bg-rose-500/10 px-1.5 py-0.5 font-mono-ind text-[10px] text-rose-200" title={d.name}>
                              {d.tag} · {d.ip}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>

              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2">
                <h3 className="text-sm font-extrabold text-white flex items-center gap-2">
                  <GitBranch className="h-4 w-4 text-emerald-400" /> Cambios desde la referencia
                </h3>
                {!changes?.baseline_available ? (
                  <div className="text-xs text-slate-500">
                    No hay referencia guardada. Realiza una captura real (sin Simular) y pulsa «Guardar como referencia».
                  </div>
                ) : (
                  <div className="space-y-1.5 text-xs">
                    <div className="text-[11px] text-slate-500">
                      Referencia: {changes.baseline_at ? new Date(changes.baseline_at).toLocaleString() : '—'}
                    </div>
                    {changes.added_nodes.length === 0 &&
                    changes.removed_nodes.length === 0 &&
                    changes.added_links.length === 0 &&
                    changes.removed_links.length === 0 ? (
                      <div className="text-emerald-300 flex items-center gap-1.5">
                        <CheckCircle2 className="h-4 w-4" /> Sin cambios respecto a la referencia.
                      </div>
                    ) : (
                      <>
                        {changes.added_nodes.length > 0 && (
                          <div className="text-emerald-300">+ Nodos nuevos: {changes.added_nodes.map((n) => n.name || n.ip).join(', ')}</div>
                        )}
                        {changes.removed_nodes.length > 0 && (
                          <div className="text-rose-300">− Nodos desaparecidos: {changes.removed_nodes.map((n) => n.name || n.ip).join(', ')}</div>
                        )}
                        {changes.added_links.length > 0 && (
                          <div className="text-emerald-300">+ Enlaces nuevos: {changes.added_links.length}</div>
                        )}
                        {changes.removed_links.length > 0 && (
                          <div className="text-rose-300">− Enlaces desaparecidos: {changes.removed_links.length}</div>
                        )}
                      </>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
