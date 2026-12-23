import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PLCConnection, Signal
from app.drivers.base import PLCDriver, SignalSpec
from app.drivers.mock_driver import MockPLCDriver
from app.drivers.omron_cip_driver import OmronCipDriver
from app.drivers.opcua_driver import OpcUaDriver
from app.drivers.rockwell_logix_driver import RockwellLogixDriver
from app.drivers.siemens_s7_driver import SiemensS7Driver
from app.services.plc_state_monitor import OpcUaPlcStateMonitor
from app.services.polling_engine import PollingEngine
from app.services.safety_watchdog import SafetyWatchdog

logger = logging.getLogger(__name__)


@dataclass
class ProjectRuntime:
    project_id: int
    driver: PLCDriver
    polling: PollingEngine
    shadow: OpcUaPlcStateMonitor | None = None


def signal_model_to_spec(sig: Signal) -> SignalSpec:
    return SignalSpec(
        id=sig.id,
        tag=sig.tag,
        address=sig.address,
        io_type=sig.io_type,
        data_type=sig.data_type,
        normal_state=sig.normal_state,
        plc_vendor=sig.plc_vendor,
        plc_ref=sig.plc_ref,
        raw_min=sig.raw_min,
        raw_max=sig.raw_max,
        eng_min=sig.eng_min,
        eng_max=sig.eng_max,
        eng_unit=sig.eng_unit,
        wire_break_ma=sig.wire_break_ma,
    )


class RuntimeRegistry:
    """Manages active PLCDriver + PollingEngine instances per project and shared SafetyWatchdog."""

    def __init__(self) -> None:
        self._runtimes: dict[int, ProjectRuntime] = {}
        self._mode_overrides: dict[int, str] = {}  # project_id -> "simulator" | "plc" | "disconnected"
        self.watchdog = SafetyWatchdog(
            driver_resolver=self.get_driver,
            all_do_ids_resolver=self.get_do_ids,
            on_state_change=self._broadcast_watchdog_state,
        )

    def get_connection_mode(self, project_id: int, driver_type: str = "mock") -> str:
        override = self._mode_overrides.get(project_id)
        if override == "disconnected":
            return "disconnected"
        if override == "simulator" or driver_type == "mock":
            return "simulator"
        return "plc"

    async def broadcast_driver_status(self, project_id: int) -> None:
        rt = self._runtimes.get(project_id)
        if rt is None:
            return
        h = rt.driver.health()
        caps = rt.driver.capabilities()
        mode = self.get_connection_mode(project_id, rt.driver.driver_type)
        await rt.polling.broadcast(
            {
                "type": "driver_status",
                "project_id": project_id,
                "driver_type": rt.driver.driver_type,
                "plc_connected": False if mode == "disconnected" else h.connected,
                "plc_error": h.last_error,
                "can_simulate": False if mode == "disconnected" else caps.can_simulate,
                "connection_mode": mode,
            }
        )

    async def broadcast_signal_updated(self, project_id: int, signal_dict: dict) -> None:
        rt = self._runtimes.get(project_id)
        if rt is None:
            return
        await rt.polling.broadcast(
            {
                "type": "signal_updated",
                "project_id": project_id,
                "signal": signal_dict,
            }
        )

    async def broadcast_signals_changed(self, project_id: int, deleted_signal_id: int | None = None) -> None:
        rt = self._runtimes.get(project_id)
        if rt is None:
            return
        await rt.polling.broadcast(
            {
                "type": "signals_changed",
                "project_id": project_id,
                "deleted_signal_id": deleted_signal_id,
            }
        )

    async def set_connection_mode(self, project_id: int, mode: str, db: AsyncSession) -> dict:
        if mode == "disconnect":
            mode = "disconnected"
        if mode not in ("simulator", "plc", "disconnected"):
            raise ValueError(f"Modo inválido: {mode}")

        # Keep existing websocket subscribers so live UI updates immediately without refresh
        prev_rt = self._runtimes.get(project_id)
        prev_subs = dict(prev_rt.polling._subscribers) if prev_rt is not None else {}

        self._mode_overrides[project_id] = mode

        if mode == "disconnected":
            if prev_rt is not None:
                if prev_rt.shadow is not None:
                    await prev_rt.shadow.stop()
                await prev_rt.polling.stop()
                await prev_rt.driver.disconnect()
                prev_rt.polling._subscribers = prev_subs
                await self.broadcast_driver_status(project_id)
            return {
                "project_id": project_id,
                "mode": "disconnected",
                "driver_type": prev_rt.driver.driver_type if prev_rt else "mock",
                "plc_connected": False,
                "plc_error": None,
                "can_simulate": False,
            }

        # Stop previous runtime cleanly before building the target driver
        if prev_rt is not None:
            if prev_rt.shadow is not None:
                await prev_rt.shadow.stop()
            await prev_rt.polling.stop()
            await prev_rt.driver.disconnect()
            self._runtimes.pop(project_id, None)

        shadow: OpcUaPlcStateMonitor | None = None
        if mode == "simulator":
            driver: PLCDriver = MockPLCDriver(project_id=project_id)
        else:
            conn_result = await db.execute(
                select(PLCConnection).where(PLCConnection.project_id == project_id, PLCConnection.is_active.is_(True))
            )
            conn = conn_result.scalars().first()
            if conn is None or conn.driver_type == "mock":
                driver = MockPLCDriver(project_id=project_id)
                self._mode_overrides[project_id] = "simulator"
                mode = "simulator"
            else:
                driver = self._build_driver(project_id, conn)
                shadow = self._build_shadow(driver, conn)

        try:
            await driver.connect()
        except Exception as exc:
            logger.warning("Connect failed for project %s (%s): %s", project_id, driver.driver_type, exc)

        polling = PollingEngine(project_id=project_id, driver=driver)
        polling._subscribers = prev_subs
        polling.shadow = shadow
        rt = ProjectRuntime(project_id=project_id, driver=driver, polling=polling, shadow=shadow)
        self._runtimes[project_id] = rt

        await self.sync_project_signals(project_id, db)
        await rt.polling.start()
        await self.broadcast_driver_status(project_id)

        h = driver.health()
        caps = driver.capabilities()
        return {
            "project_id": project_id,
            "mode": mode,
            "driver_type": driver.driver_type,
            "plc_connected": h.connected,
            "plc_error": h.last_error,
            "can_simulate": caps.can_simulate,
        }

    def get_runtime(self, project_id: int) -> ProjectRuntime | None:
        return self._runtimes.get(project_id)

    def get_driver(self, project_id: int) -> PLCDriver | None:
        rt = self._runtimes.get(project_id)
        return rt.driver if rt is not None else None

    def get_do_ids(self, project_id: int) -> list[int]:
        rt = self._runtimes.get(project_id)
        if rt is None:
            return []
        if isinstance(rt.driver, MockPLCDriver):
            return rt.driver.get_do_ids()
        return [sid for sid, r in rt.polling.last_readings.items() if r.io_type == "DO"]

    async def _broadcast_watchdog_state(self, project_id: int, leases: list[dict]) -> None:
        rt = self._runtimes.get(project_id)
        if rt is not None:
            await rt.polling.broadcast(
                {
                    "type": "watchdog_state",
                    "project_id": project_id,
                    "leases": leases,
                }
            )

    def _build_driver(self, project_id: int, conn: PLCConnection | None) -> PLCDriver:
        if conn is None or conn.driver_type == "mock":
            return MockPLCDriver(project_id=project_id)
        if conn.driver_type == "opcua":
            endpoint = conn.endpoint_url or f"opc.tcp://{conn.host}:{conn.port or 4840}"
            return OpcUaDriver(
                endpoint_url=endpoint,
                vendor=conn.vendor,
                username=conn.username,
                password=conn.password,
            )
        if conn.driver_type == "siemens_s7":
            return SiemensS7Driver(
                host=conn.host,
                rack=conn.rack,
                slot=conn.slot,
                port=conn.port or 102,
            )
        if conn.driver_type == "omron_cip":
            return OmronCipDriver(host=conn.host, port=conn.port or 44818)
        if conn.driver_type == "rockwell_logix":
            return RockwellLogixDriver(host=conn.host, slot=conn.slot, port=conn.port or 44818)
        logger.warning("Unknown driver_type '%s' for project %s; using MockPLCDriver", conn.driver_type, project_id)
        return MockPLCDriver(project_id=project_id)

    def _build_shadow(self, driver: PLCDriver, conn: PLCConnection | None) -> OpcUaPlcStateMonitor | None:
        """Auxiliary OPC UA monitor for PLC.IN/OUT variables while the main driver is S7."""
        if driver.driver_type != "siemens_s7" or conn is None or not conn.host:
            return None
        endpoint = (conn.endpoint_url or "").strip()
        if not endpoint.startswith("opc.tcp://"):
            endpoint = f"opc.tcp://{conn.host}:4840"
        return OpcUaPlcStateMonitor(endpoint_url=endpoint, vendor=conn.vendor or "siemens")

    async def probe_connection(self, project_id: int, values: dict) -> "DriverHealth":
        """Connect a transient driver with the supplied form values (does not alter the runtime)."""
        from app.drivers.base import DriverHealth

        conn = PLCConnection(
            project_id=project_id,
            name="probe",
            driver_type=str(values.get("driver_type") or "mock"),
            vendor=str(values.get("vendor") or "siemens"),
            host=str(values.get("host") or ""),
            port=int(values.get("port") or 102),
            rack=int(values.get("rack") or 0),
            slot=int(values.get("slot") or 1),
            endpoint_url=str(values.get("endpoint_url") or ""),
            username=str(values.get("username") or ""),
            password=str(values.get("password") or ""),
        )
        driver = self._build_driver(project_id, conn)
        try:
            await driver.connect()
        except Exception:
            pass
        try:
            health = driver.health()
        except Exception as exc:
            health = DriverHealth(driver_type=driver.driver_type, connected=False, last_error=str(exc))
        try:
            await driver.disconnect()
        except Exception:
            pass
        return health

    async def ensure_runtime(self, project_id: int, db: AsyncSession) -> ProjectRuntime:
        override = self._mode_overrides.get(project_id)
        rt = self._runtimes.get(project_id)
        if rt is None:
            conn: PLCConnection | None = None
            if override == "simulator":
                driver: PLCDriver = MockPLCDriver(project_id=project_id)
            else:
                conn_result = await db.execute(
                    select(PLCConnection).where(PLCConnection.project_id == project_id, PLCConnection.is_active.is_(True))
                )
                conn = conn_result.scalars().first()
                driver = self._build_driver(project_id, conn)
            shadow = (
                self._build_shadow(driver, conn)
                if override != "disconnected"
                else None
            )
            if override != "disconnected":
                try:
                    await driver.connect()
                except Exception as exc:
                    # Keep runtime alive with connected=False so polling retries with backoff.
                    logger.warning("Initial connect failed for project %s (%s): %s", project_id, driver.driver_type, exc)
            polling = PollingEngine(project_id=project_id, driver=driver)
            polling.shadow = shadow
            rt = ProjectRuntime(project_id=project_id, driver=driver, polling=polling, shadow=shadow)
            self._runtimes[project_id] = rt

        await self.sync_project_signals(project_id, db)
        if override != "disconnected":
            await rt.polling.start()
            # Tell every connected UI that the active driver may have changed (e.g. after
            # saving/reconnecting a connection) so the header does not keep the old label.
            await self.broadcast_driver_status(project_id)
        return rt

    async def sync_project_signals(self, project_id: int, db: AsyncSession) -> None:
        rt = self._runtimes.get(project_id)
        if rt is None:
            return
        result = await db.execute(select(Signal).where(Signal.project_id == project_id).order_by(Signal.id))
        signals = list(result.scalars().all())
        specs = [signal_model_to_spec(s) for s in signals]
        rt.driver.sync_signals(specs)
        if rt.shadow is not None:
            shadow_specs = [s for s in specs if s.plc_ref and s.io_type in ("DI", "DO")]
            rt.shadow.sync_signals(shadow_specs)
            if shadow_specs and self.get_connection_mode(project_id, rt.driver.driver_type) != "disconnected":
                await rt.shadow.start()

    async def stop_project(self, project_id: int) -> None:
        rt = self._runtimes.pop(project_id, None)
        if rt is not None:
            if rt.shadow is not None:
                await rt.shadow.stop()
            await rt.polling.stop()
            await rt.driver.disconnect()

    async def restart_project(self, project_id: int, db: AsyncSession) -> ProjectRuntime:
        """Rebuild the runtime (new saved connection) keeping live WebSocket subscribers.

        Existing UI sockets stay attached to the new polling engine so they immediately
        receive the driver_status of the new driver and its values, without a page reload.
        """
        prev = self._runtimes.get(project_id)
        prev_subs = dict(prev.polling._subscribers) if prev is not None else {}
        await self.stop_project(project_id)
        rt = await self.ensure_runtime(project_id, db)
        if prev_subs:
            rt.polling._subscribers.update(prev_subs)
            # ensure_runtime broadcast before the subscribers were re-attached.
            await self.broadcast_driver_status(project_id)
        return rt

    async def shutdown_all(self) -> None:
        await self.watchdog.stop()
        for pid in list(self._runtimes.keys()):
            await self.stop_project(pid)


registry = RuntimeRegistry()
