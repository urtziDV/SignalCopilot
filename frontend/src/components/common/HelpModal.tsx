import { useEffect } from 'react';
import { BookOpen, Cpu, HelpCircle, Network, Plug, Radar, ShieldAlert, Wifi, X } from 'lucide-react';

export function HelpModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/75 p-3 sm:p-6"
      onClick={onClose}
    >
      <div
        className="w-full max-w-4xl max-h-[90vh] rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between gap-3 border-b border-slate-800 bg-slate-950 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <HelpCircle className="h-6 w-6 text-amber-400 shrink-0" />
            <div>
              <h2 className="text-lg font-extrabold text-white">Guía rápida y Ayuda de Conexión PLC</h2>
              <p className="text-xs text-slate-400">
                Requisitos de Siemens (TIA Portal), Omron (Sysmac Studio) y Rockwell (Studio 5000) para conectar por IP.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar ayuda"
            className="min-h-[40px] min-w-[40px] rounded-lg hover:bg-slate-800 text-slate-300 flex items-center justify-center"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-6 text-sm text-slate-200">
          {/* Connection Matrix */}
          <section className="space-y-2.5">
            <h3 className="text-sm font-extrabold uppercase tracking-wider text-amber-300 flex items-center gap-2">
              <Plug className="h-4 w-4" /> Conexión directa por IP según fabricante
            </h3>
            <p className="text-xs text-slate-400">
              Mientras tu portátil esté en la misma subred Ethernet/Wi-Fi que el PLC, basta con introducir la <b>IP del PLC</b> en{' '}
              <b>Proyectos → PLC</b> (o se rellena sola al importar tu libro <code>RESUMEN.xlsm</code>).
            </p>
            <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-900 text-slate-400 uppercase text-[10px]">
                  <tr>
                    <th className="px-3.5 py-2.5">Marca</th>
                    <th className="px-3.5 py-2.5">Driver en SignalCopilot</th>
                    <th className="px-3.5 py-2.5">Qué hace falta en el PLC</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  <tr>
                    <td className="px-3.5 py-3 font-bold text-white whitespace-nowrap">
                      Siemens<br />
                      <span className="font-normal text-slate-400">S7-1200 / S7-1500</span>
                    </td>
                    <td className="px-3.5 py-3">
                      <span className="font-bold text-sky-300">Siemens S7 clásico (snap7)</span>
                      <div className="font-mono-ind text-[11px] text-slate-400">Puerto 102 · Rack 0 · Slot 1</div>
                    </td>
                    <td className="px-3.5 py-3 text-slate-200">
                      Solo la <b>IP</b> y activar en TIA Portal: <i>Propiedades CPU → Protección y seguridad → Mecanismos de conexión →</i>{' '}
                      <b className="text-amber-300">Permitir acceso vía comunicación PUT/GET</b> (para <code>%I</code>, <code>%Q</code>,{' '}
                      <code>%M</code>, <code>%IW</code> y DBs no optimizados).
                    </td>
                  </tr>
                  <tr>
                    <td className="px-3.5 py-3 font-bold text-white whitespace-nowrap">
                      Siemens<br />
                      <span className="font-normal text-slate-400">S7-1200 / S7-1500</span>
                    </td>
                    <td className="px-3.5 py-3">
                      <span className="font-bold text-sky-300">OPC UA (asyncua)</span>
                      <div className="font-mono-ind text-[11px] text-slate-400">opc.tcp://&lt;IP&gt;:4840</div>
                    </td>
                    <td className="px-3.5 py-3 text-slate-200">
                      Activar el <b>Servidor OPC UA</b> en la CPU en TIA Portal (y si tiene autenticación, introducir{' '}
                      <b>usuario y contraseña</b> en la ventana de PLC). Funciona incluso con DBs optimizados y por nombre simbólico.
                    </td>
                  </tr>
                  <tr>
                    <td className="px-3.5 py-3 font-bold text-white whitespace-nowrap">
                      Omron<br />
                      <span className="font-normal text-slate-400">NJ / NX</span>
                    </td>
                    <td className="px-3.5 py-3">
                      <span className="font-bold text-emerald-300">Omron EtherNet/IP CIP (pycomm3)</span>
                      <div className="font-mono-ind text-[11px] text-slate-400">Puerto 44818</div>
                    </td>
                    <td className="px-3.5 py-3 text-slate-200">
                      Solo la <b>IP</b> y que las variables globales a leer/escribir estén publicadas en Sysmac Studio como{' '}
                      <b className="text-amber-300">Publicación en red = Publicar solo / Entrada / Salida</b>.
                    </td>
                  </tr>
                  <tr>
                    <td className="px-3.5 py-3 font-bold text-white whitespace-nowrap">
                      Omron<br />
                      <span className="font-normal text-slate-400">NJ / NX</span>
                    </td>
                    <td className="px-3.5 py-3">
                      <span className="font-bold text-emerald-300">OPC UA (asyncua)</span>
                      <div className="font-mono-ind text-[11px] text-slate-400">opc.tcp://&lt;IP&gt;:4840</div>
                    </td>
                    <td className="px-3.5 py-3 text-slate-200">
                      Activar el servidor OPC UA del controlador NX/NJ y sus credenciales si aplica.
                    </td>
                  </tr>
                  <tr>
                    <td className="px-3.5 py-3 font-bold text-white whitespace-nowrap">
                      Rockwell<br />
                      <span className="font-normal text-slate-400">ControlLogix / CompactLogix</span>
                    </td>
                    <td className="px-3.5 py-3">
                      <span className="font-bold text-violet-300">Rockwell Logix CIP (pycomm3)</span>
                      <div className="font-mono-ind text-[11px] text-slate-400">Puerto 44818 (+ Slot en ControlLogix)</div>
                    </td>
                    <td className="px-3.5 py-3 text-slate-200">
                      Solo la <b>IP</b> (y slot del chasis si es ControlLogix; <code>0</code> en CompactLogix). Accede directamente a los tags del controlador sin configurar nada extra.
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>

          {/* Practical Plant Tips */}
          <section className="rounded-xl border border-amber-500/40 bg-amber-950/20 p-4 space-y-2.5">
            <h3 className="text-sm font-extrabold uppercase tracking-wider text-amber-300 flex items-center gap-2">
              <Wifi className="h-4 w-4" /> Consejo práctico en planta
            </h3>
            <ol className="list-decimal list-inside space-y-1.5 text-xs text-slate-200">
              <li>
                <b>Si usas varios adaptadores (ej. Ethernet + USB Wi-Fi):</b> elige tu tarjeta de red en el selector{' '}
                <b>Tarjeta de red (NIC)</b> tanto en <b>Proyectos → PLC</b> como en <b>Diagnóstico → Red / Dispositivos</b> para
                enviar los pings y pruebas por la interfaz correcta.
              </li>
              <li>
                Abre <b>Diagnóstico → Red / Dispositivos</b> y pulsa <b>Comprobar todos</b> para verificar en 1 segundo que tu
                portátil llega por <code>ICMP</code> + puerto <code>TCP</code> (<code>102</code>, <code>4840</code>,{' '}
                <code>44818</code>) al PLC y a los variadores/servos/pasarelas.
              </li>
              <li>
                En <b>Proyectos → PLC</b>, usa <b>Autodetectar protocolo</b> para escanear los puertos abiertos del PLC y que
                SignalCopilot te rellene el driver, puerto y endpoint recomendados.
              </li>
              <li>
                Después, en la barra superior pulsa el botón de estado (<b>SIN PLC / DESCONECTADO / SIMULADOR</b>) →{' '}
                <b>Conectar al PLC real</b> (o usa <b>Probar TCP / Driver</b> dentro de la ventana de PLC).
              </li>
            </ol>
          </section>

          {/* Layer-2 Real-Plant Scanner Note */}
          <section className="rounded-xl border border-sky-500/40 bg-sky-500/10 p-4 space-y-2">
            <h3 className="text-sm font-extrabold uppercase tracking-wider text-sky-300 flex items-center gap-2">
              <Network className="h-4 w-4" /> Escáner de red (IP / PROFINET DCP / EtherCAT)
            </h3>
            <p className="text-xs text-slate-200 leading-relaxed">
              <b>Uso real en planta (Layer-2):</b> para escaneos reales de <b>PROFINET DCP</b> y <b>EtherCAT</b> en{' '}
              <b>Diagnóstico → Escáner / PN / ECAT</b>, desactiva la casilla <b>Simular</b>, selecciona la{' '}
              <b>tarjeta Ethernet</b> conectada a la red de máquina y asegúrate de ejecutar <b>SignalCopilot</b> con permisos
              suficientes para abrir la interfaz en <b>Npcap</b> (normalmente como <b>Administrador</b> en Windows si Npcap está en
              modo <i>Admin-only</i>).
            </p>
          </section>

          {/* Quick Reference Cards */}
          <section className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5 space-y-1.5">
              <div className="text-xs font-extrabold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
                <Radar className="h-4 w-4" /> Signal Hunter (DI)
              </div>
              <p className="text-xs text-slate-400">
                Haz clic en cualquier fila DI (o en su botón <b>Esperar</b>) para fijarla como señal esperada. Si conmuta otra
                distinta, salta aviso de <b>posible cruce de cables</b>. Pulsa <b>× Limpiar</b> para ocultar el último flanco.
              </p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5 space-y-1.5">
              <div className="text-xs font-extrabold uppercase tracking-wider text-orange-300 flex items-center gap-1.5">
                <ShieldAlert className="h-4 w-4" /> Salidas (DO) y Safety
              </div>
              <p className="text-xs text-slate-400">
                Usa el modo <b>Pulso</b> o <b>Mantener (Deadman)</b> con watchdog automático. Las señales <b>F-DI / F-DO</b>{' '}
                están etiquetadas con escudo amarillo y el forzado de <b>F-DO</b> queda bloqueado por seguridad.
              </p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-3.5 space-y-1.5">
              <div className="text-xs font-extrabold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
                <Cpu className="h-4 w-4" /> Config. Hardware
              </div>
              <p className="text-xs text-slate-400">
                Vista de bastidores y módulos en carril DIN (tipo TIA Portal / Sysmac). Cada tarjeta resalta en{' '}
                <b className="text-rose-400">rojo (SF)</b> si hay fallo de red, ASi/IO-Link, señal NOK/rotura o drive en FAULT.
              </p>
            </div>
          </section>

          <section className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 space-y-2">
            <h3 className="text-sm font-extrabold uppercase tracking-wider text-amber-300 flex items-center gap-2">
              <BookOpen className="h-4 w-4" /> Licencia PolyForm Noncommercial 1.0.0
            </h3>
            <p className="text-xs text-slate-200 leading-relaxed">
              SignalCopilot se distribuye bajo la <b>PolyForm Noncommercial License 1.0.0</b>. Se permite usar,
              estudiar, modificar y redistribuir el proyecto para <b>fines no comerciales</b>; el uso comercial
              requiere una licencia aparte. Al distribuir copias o versiones modificadas debes conservar la licencia
              y el <b>Required Notice</b> con la referencia al repositorio original.
            </p>
            <div className="flex flex-wrap items-center gap-3 text-[11px] font-bold text-sky-300">
              <a
                href="https://github.com/urtziDV/SignalCopilot"
                target="_blank"
                rel="noreferrer"
                className="hover:text-sky-200"
              >
                Repositorio original
              </a>
              <a
                href="https://github.com/urtziDV/SignalCopilot/blob/main/LICENSE"
                target="_blank"
                rel="noreferrer"
                className="hover:text-sky-200"
              >
                Texto de licencia
              </a>
              <a
                href="https://github.com/urtziDV/SignalCopilot/blob/main/ATTRIBUTION.md"
                target="_blank"
                rel="noreferrer"
                className="hover:text-sky-200"
              >
                Atribución requerida
              </a>
              <a
                href="https://github.com/urtziDV/SignalCopilot/blob/main/THIRD-PARTY-NOTICES.md"
                target="_blank"
                rel="noreferrer"
                className="hover:text-sky-200"
              >
                Avisos de terceros
              </a>
            </div>
          </section>

          <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500 pt-1">
            <span className="flex items-center gap-1.5">
              <BookOpen className="h-3.5 w-3.5" /> Referencia rápida integrada en SignalCopilot (pulsa <code>ESC</code> para cerrar).
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
